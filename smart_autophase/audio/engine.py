import os
from smart_autophase.version import safe_audio_requested
# Safe entrypoint leaves the non-ASIO PortAudio build selected on Windows.
if safe_audio_requested():
    os.environ.pop('SD_ENABLE_ASIO',None)
else:
    os.environ.setdefault('SD_ENABLE_ASIO','1')
import queue, threading, time
import numpy as np
from scipy import signal
import sounddevice as sd
from smart_autophase.core.dsp import Analyzer
from smart_autophase.core.display_processing import RMSMeter
from smart_autophase.core.errors import AppError
from smart_autophase.audio.audio_ring import AudioRing

def pink_noise(fs):
    """Periodic, band limited pink noise normalized to unit peak."""
    samples = 8 * fs
    frequencies = np.fft.rfftfreq(samples, 1 / fs)
    band = (frequencies >= 20) & (frequencies <= min(20000, fs * .45))
    spectrum = np.zeros(frequencies.size, dtype=complex)
    phase = np.random.default_rng().uniform(0, 2 * np.pi, band.sum())
    spectrum[band] = np.exp(1j * phase) / np.sqrt(frequencies[band])
    noise = np.fft.irfft(spectrum, n=samples)
    return (noise / np.max(np.abs(noise))).astype(np.float32)

class AudioEngine:
    def __init__(self,fs,n):
        self.stream_error = None
        self.failure_code = None
        self._state_lock = threading.RLock()
        self._state = 'new'
        self.noise_gain = 0.
        self.callback_max_ms=0.; self.callback_slow=0; self.callback_count=0; self.output_last_gap_at=0.; self.output_last_gap_status=''; self.callback_last_at=None; self.callback_max_interval_ms=0.
        self.generator_available=False; self.output_gaps=0; self.input_gaps=0; self.queue_gaps=0; self.input_epoch=0; self.latest_epoch=-1; self.callback_fault=None; self.rms_meter=RMSMeter(fs); self.track_enabled=False; self._track_candidate=None
        self.dsp=Analyzer(fs,n); self.fs=fs; self.blocks=AudioRing(max(131072,2*self.dsp.fs)); self.commands=queue.Queue(maxsize=4); self.results=queue.Queue(); self.stop_event=threading.Event(); self.stream=None; self.thread=None; self.demo_thread=None; self.dropped=0; self.latest=None; self.levels=(-120.,-120.); self.clipping=False; self.frames=0
    def _put(self,data,status=False,ref=0,mic=1):
        if self.stop_event.is_set(): return
        self.last_audio_block=time.monotonic()
        # A duplex output underrun is not an input discontinuity. The actual
        # electrical REF input already records the emitted stimulus.
        input_gap=bool(getattr(status,'input_overflow',False) or getattr(status,'input_underflow',False))
        output_gap=bool(getattr(status,'output_overflow',False) or getattr(status,'output_underflow',False))
        if output_gap and not getattr(status,'priming_output',False):
            self.output_gaps+=1; self.output_last_gap_at=self.last_audio_block; self.output_last_gap_status=status
        if input_gap:
            self.input_gaps+=1; self.dropped+=1; self.input_epoch+=1
            return  # PortAudio may have inserted missing/zero samples in this block.
        if not self.blocks.write(data,self.input_epoch,ref,mic):
            self.queue_gaps+=1; self.dropped+=1; self.input_epoch+=1

    def _callback_failed(self,exc):
        self.callback_fault=f'{type(exc).__name__}: {exc}'
        self.noise_gain=0.
        self.stop_event.set()

    def start(self,device=None,ref=0,mic=1,demo=False,noise_output=None,noise_pair=False,output_device=None):
        with self._state_lock:
            if self._state != 'new': raise RuntimeError('Audio engine is single-use')
            self._state = 'starting'
            try:
                self._start(device,ref,mic,demo,noise_output,noise_pair,output_device)
                self._state = 'running'
            except Exception:
                self.stop()
                raise

    def _start(self,device,ref,mic,demo,noise_output,noise_pair,output_device=None):
        if not demo:
            dev=sd.query_devices(device); host=sd.query_hostapis(dev['hostapi'])['name']; extra=None; channels=max(ref,mic)+1
            if 'ASIO' in host.upper(): extra=sd.AsioSettings(channel_selectors=[ref,mic]); channels=2
            if ref==mic or min(ref,mic)<0 or max(ref,mic)>=dev['max_input_channels']: raise ValueError('Choose valid, different reference and microphone channels')
            sd.check_input_settings(device=device,channels=channels,samplerate=self.fs,dtype='float32',extra_settings=extra)
            asio='ASIO' in host.upper()
            input_ref,input_mic=(0,1) if asio else (ref,mic)
            def callback(indata,frames,time_info,status):
                if self.stop_event.is_set(): return
                try:
                    self._put(indata,status,input_ref,input_mic)
                except Exception as exc:
                    self._callback_failed(exc)
                    raise sd.CallbackAbort
            settings = dict(device=device, samplerate=self.fs, dtype='float32',
                            blocksize=0, latency='high')
            if noise_output is None:
                self.stream = sd.InputStream(channels=channels, callback=callback,
                                             extra_settings=extra, **settings)
            else:
                output_device=device if output_device is None else output_device
                outdev=sd.query_devices(output_device)
                if outdev['hostapi']!=dev['hostapi'] or not 0<=noise_output<outdev['max_output_channels']:
                    raise ValueError('Select a valid output on the same host API as the input.')
                if extra is not None and output_device!=device: raise ValueError('ASIO requires input and output on the same device')
                if extra is None and 'WASAPI' not in host.upper(): raise ValueError('Generator supports WASAPI and ASIO only')
                waveform = pink_noise(self.fs)
                ramp_indices = np.arange(4096, dtype=np.float64)
                ramp_work = np.empty_like(ramp_indices)
                ramp_gain = np.empty(len(ramp_indices), dtype=np.float32)
                offset = 0
                gain = 0.
                self.noise_gain = 0.
                max_outputs=int(outdev['max_output_channels'])
                if extra is not None:
                    output_count=min(2,max_outputs)
                    first_output=min(noise_output//2*2,max_outputs-output_count)
                    output_settings=sd.AsioSettings(channel_selectors=list(range(first_output,first_output+output_count)))
                    selected=noise_output-first_output
                    paired=1-selected if output_count==2 and noise_pair else None
                else:
                    # WASAPI shared mode exposes output endpoints separately.
                    first_output=0; selected=noise_output
                    partner=noise_output^1
                    paired=partner if noise_pair and partner<max_outputs else None
                    output_count=max(2 if max_outputs>=2 else 1,selected+1,(paired+1) if paired is not None else 1)
                    output_settings=sd.WasapiSettings(exclusive=False)
                    extra=sd.WasapiSettings(exclusive=False)
                sd.check_output_settings(device=output_device,channels=output_count,samplerate=self.fs,dtype='float32',extra_settings=output_settings)

                def render(indata, outdata, frames, time_info, status):
                    nonlocal offset, gain
                    if self.stop_event.is_set():
                        outdata.fill(0); return
                    target = max(0., min(self.noise_gain, 0.31622776601683794))
                    # Only clear unused channels; active channels are overwritten below.
                    if output_count>1 and paired is None:
                        outdata.fill(0)
                    elif output_count>2:
                        outdata.fill(0)
                    output = outdata[:, selected]
                    if gain or target:
                        written = 0
                        while written < frames:
                            count = min(frames - written, len(waveform) - offset)
                            if gain==target:
                                np.multiply(waveform[offset:offset + count], gain, out=output[written:written + count])
                            else:
                                output[written:written + count] = waveform[offset:offset + count]
                            offset = (offset + count) % len(waveform)
                            written += count
                        if gain != target:
                            step=.1*frames/(.03*self.fs)
                            end=gain+max(-step,min(step,target-gain))
                            slope=(end-gain)/max(1,frames-1)
                            for start in range(0,frames,len(ramp_indices)):
                                count=min(frames-start,len(ramp_indices))
                                work=ramp_work[:count]
                                envelope=ramp_gain[:count]
                                np.add(ramp_indices[:count],start,out=work)
                                np.multiply(work,slope,out=work)
                                np.add(work,gain,out=envelope)
                                if start+count==frames and frames>1: envelope[-1]=end
                                output[start:start+count]*=envelope
                        else:
                            end=target
                    else:
                        output.fill(0); end=0.
                    if paired is not None: outdata[:,paired]=output
                    gain=end
                    callback(indata, frames, time_info, status)

                def duplex(indata,outdata,frames,time_info,status):
                    started=time.monotonic()
                    if self.callback_last_at is not None:
                        self.callback_max_interval_ms=max(self.callback_max_interval_ms,(started-self.callback_last_at)*1000)
                    self.callback_last_at=started
                    try: render(indata,outdata,frames,time_info,status)
                    except sd.CallbackAbort:
                        outdata.fill(0); raise
                    except Exception as exc:
                        outdata.fill(0); self._callback_failed(exc); raise sd.CallbackAbort
                    finally:
                        elapsed=time.monotonic()-started; self.callback_count+=1
                        self.callback_max_ms=max(self.callback_max_ms,elapsed*1000)
                        if elapsed>frames/self.fs*.8: self.callback_slow+=1

                self.generator_available=True
                settings['device']=(device,output_device)
                if not asio:
                    # Shared-mode playback: favor a larger buffer over low latency.
                    settings['latency']=(.15,.25)
                self.stream = sd.Stream(channels=(channels, output_count), callback=duplex,
                                        extra_settings=(extra, output_settings), **settings)
            self.last_audio_block = time.monotonic()
            self.stream.start()
            if self.stream.samplerate != self.fs: raise AppError('SAMPLE_RATE_MISMATCH','Actual stream rate differs from requested rate')
        self.thread=threading.Thread(target=self._worker_guard,daemon=True); self.thread.start()
        if demo:
            self.demo_thread=threading.Thread(target=self._demo,daemon=True); self.demo_thread.start()
    def _demo(self):
        rng=np.random.default_rng(83); n=1024; lag=round(self.fs*.0125); tail=np.zeros(lag); sos=signal.butter(2,7000,fs=self.fs,output='sos'); zi=np.zeros((len(sos),2)); deadline=time.monotonic()
        while not self.stop_event.is_set():
            x=rng.normal(0,.09,n); y,zi=signal.sosfilt(sos,x,zi=zi); data=np.r_[tail,y]; tail=data[-lag:]; y=data[:n]*1.7+rng.normal(0,.001,n)
            self._put(np.column_stack((x,y)).astype(np.float32)); deadline+=n/self.fs; self.stop_event.wait(max(0,deadline-time.monotonic()))
    def _work(self):
        seen=0
        scratch=np.empty((self.blocks.capacity,2),np.float32)
        while not self.stop_event.is_set():
            try:
                for _ in range(4):
                    if self.stop_event.is_set(): return
                    cmd,arg=self.commands.get_nowait()
                    try:
                        if cmd=='loopback':
                            from smart_autophase.core.diagnostics import loopback_report
                            if self.clipping or self.latest_epoch!=self.input_epoch or self.frames<4:raise AppError('LOOPBACK_UNRELIABLE')
                            epoch=self.input_epoch
                            history=self.dsp.history(min(self.dsp.count,2*self.fs)).copy()
                            report=loopback_report(history[:,0],history[:,1],self.fs,getattr(self.stream,'latency',None))
                            if epoch!=self.input_epoch:raise AppError('INPUT_GAP')
                            self.results.put(('loopback',report))
                        elif cmd in ('find','route'):
                            if self.clipping or self.latest_epoch!=self.input_epoch or self.frames<4: raise ValueError('Wait for continuous, unclipped REF/MIC signal')
                            epoch=self.input_epoch; lag,q=self.dsp.find_delay()
                            if epoch!=self.input_epoch: raise ValueError('Input gap during delay check; retry after stable signal')
                            if cmd=='route': self.results.put(('route',(lag,q)))
                            elif lag < -round(self.fs*.0002): self.results.put(('negative_delay',(lag,q)))
                            else: self.dsp.set_delay(lag); self.latest=None; self.frames=0; self.results.put(('delay',(lag,q)))
                        elif cmd=='delay': self.dsp.set_delay(arg); self.latest=None; self.frames=0; self.results.put(('delay',(arg,None)))
                        elif cmd=='cross_reset':
                            # Discard pre-switch samples and FFT history, preserve reference delay.
                            self.blocks.discard_pending()
                            self.dsp.clear(); self.latest=None; self.frames=0; self.results.put(('cross_reset',None))
                        elif cmd=='reset': self.dsp.reset_average(); self.latest=None; self.frames=0
                        elif cmd=='average':
                            self.dsp.average_depth=max(4,min(32,int(arg))); self.dsp.reset_average(); self.latest=None; self.frames=0; self.results.put(('average',None))
                        elif cmd=='track' and self.track_enabled and not self.clipping:
                            try:
                                lag,q=self.dsp.find_delay()
                                if q<.65 or abs(lag-self.dsp.delay)>self.fs*.005 or (lag< -round(self.fs*.0002) and self.dsp.delay>=0):
                                    self._track_candidate=None
                                    self.results.put(('track_status','Track: low confidence or change >5 ms; use Find manually'))
                                elif self._track_candidate is not None and abs(lag-self._track_candidate)<=2:
                                    self._track_candidate=lag
                                    if self.track_enabled and abs(lag-self.dsp.delay)>=3:
                                        self.dsp.set_delay(lag); self.latest=None; self.frames=0; self.results.put(('delay',(lag,q)))
                                else: self._track_candidate=lag
                            except ValueError as ex:
                                self._track_candidate=None; self.results.put(('track_status',str(ex)))
                    except Exception as e: self.results.put(('error',e if isinstance(e,AppError) else AppError('OPERATION_FAILED',str(e))))
            except queue.Empty: pass
            try: epoch,data=self.blocks.get_nowait(scratch)
            except queue.Empty:
                if self.stream is not None and time.monotonic() - self.last_audio_block > 5:
                    self.latest = None
                    self.frames = 0
                    self.stream_error = ('Audio stream stopped receiving samples. '
                                         'Check the interface, refresh devices, then press Run again.')
                    self.stop_event.set()
                else:
                    self.stop_event.wait(.002)
                continue
            if epoch!=seen:
                seen=epoch; self.dsp.clear(); self.latest=None; self.frames=0; self.rms_meter.clear()
                self._track_candidate=None
            if epoch!=self.input_epoch:
                # Discard only obsolete blocks, preserve the next continuous segment.
                self.latest=None; self.frames=0; continue
            self.levels=self.rms_meter.update(data)
            # Instantaneous maximum is used only for clipping protection.
            self.clipping=bool(np.max(np.abs(data))>=.999)
            if self.clipping:
                self.latest=None; self.frames=0; self.dsp.clear(); continue
            try:
                t=self.dsp.push(data)
                if t is not None:
                    self.latest=t if epoch==self.input_epoch else None
                    self.frames=self.dsp.frames if epoch==self.input_epoch else 0
                    self.latest_epoch=epoch
            except Exception as e: self.stream_error=f'DSP processing error: {e}'; self.results.put(('error',str(e))); self.stop_event.set()
    def _worker_guard(self):
        try: self._work()
        except Exception:
            self.failure_code='THREAD_FAILURE'; self.stream_error='Audio worker failed'; self.noise_gain=0.
            self.latest=None; self.frames=0; self.stop_event.set()
            raise  # threading.excepthook writes the redacted diagnostic.
    def coherent_snapshot(self):
        # Never expose a pre-gap FFT as a current measurement.
        epoch=self.input_epoch; trace=self.latest
        if self.latest_epoch!=epoch or self.frames<4 or self.clipping or self.stop_event.is_set(): return None
        return trace if epoch==self.input_epoch else None

    def stop(self):
        with self._state_lock:
            if self._state=='closed': return
            if self._state=='fault': raise RuntimeError('Previous audio shutdown failed; restart app after checking driver')
            self._state='stopping'; self.noise_gain=0.; self.stop_event.set()
            error=None
            if self.stream is not None:
                stream=self.stream; self.stream=None
                try: stream.abort()
                except Exception as e: error=e
                try: stream.close()
                except Exception as e: error=error or e
            for th in (self.demo_thread,self.thread):
                if th and th.ident is not None:
                    th.join(timeout=3)
                    if th.is_alive(): error=error or RuntimeError('Audio worker did not stop')
            self._state='fault' if error else 'closed'
            if error: raise RuntimeError(f'Audio shutdown failed: {error}')
