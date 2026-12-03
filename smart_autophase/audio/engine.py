import os
from smart_autophase.version import safe_audio_requested
# Safe entrypoint leaves the non-ASIO PortAudio build selected on Windows.
if safe_audio_requested():
    os.environ.pop('SD_ENABLE_ASIO',None)
else:
    os.environ.setdefault('SD_ENABLE_ASIO','1')
from enum import StrEnum
import logging
from pathlib import Path
import queue, threading, time, traceback
from time import perf_counter
import numpy as np
from scipy import signal
import sounddevice as sd
from smart_autophase.core.dsp import Analyzer
from smart_autophase.core.display_processing import RMSMeter
from smart_autophase.core.errors import AppError
from smart_autophase.core.validation import audio_block
from smart_autophase.audio.audio_ring import AudioRing
from smart_autophase.audio.playback import PinkPlayback


DSP_ERROR_LIMIT = 50
STALL_SECONDS = 5.
FADE_WAIT_SECONDS = .300
NATIVE_STOP_WAIT_SECONDS = 1.5
log = logging.getLogger(__name__)


class StopReason(StrEnum):
    USER_STOP = 'user_stop'
    START_FAILED = 'start_failed'
    CALLBACK_ABORT = 'callback_abort'
    DEVICE_STALL = 'device_stall'
    DEVICE_ERROR = 'device_error'
    DSP_ERROR_LIMIT = 'dsp_error_limit'


def _stack_signature(frames):
    # Omit all path prefixes, source text and exception messages from audio diagnostics.
    return ' > '.join(f'{Path(frame.filename).name}:{frame.lineno}:{frame.name}'
                      for frame in frames[-12:])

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
        self.generator_available=False; self.output_gaps=0; self.input_gaps=0; self.queue_gaps=0; self._input_epoch=0; self._dsp_epoch=0; self.latest_epoch=-1; self.callback_fault=None; self.rms_meter=RMSMeter(fs); self.track_enabled=False; self._track_candidate=None
        self.dsp=Analyzer(fs,n); self.fs=fs; self.blocks=AudioRing(max(131072,2*self.dsp.fs)); self.commands=queue.Queue(maxsize=4); self.results=queue.Queue(); self.stop_event=threading.Event(); self.stream=None; self.thread=None; self.demo_thread=None; self.dropped=0; self.latest=None; self.levels=(-120.,-120.); self.clipping=False; self.frames=0
        self.dsp_errors=0; self._consecutive_dsp_errors=0; self._queue_gaps_seen=0
        self.command_errors=0; self.shutdown_errors=0; self.callback_errors=0
        self.stop_reason=None
        self._pending_fault=None
        self.shutdown_finished=threading.Event()
        self._shutdown_requested=False
        self._shutdown_timed_out=False
        self._shutdown_phase='idle'
        self._player=None
        self._rendering=False
        self._fade_done=False

    @property
    def input_epoch(self):
        return self._input_epoch+self._dsp_epoch

    def diagnostics(self):
        return dict(input_gaps=self.input_gaps, output_gaps=self.output_gaps,
                    queue_gaps=self.queue_gaps, queue_depth=self.blocks.qsize(),
                    callback_slow=self.callback_slow, callback_max_ms=round(self.callback_max_ms,3),
                    dsp_errors=self.dsp_errors, callback_errors=self.callback_errors,
                    shutdown_errors=self.shutdown_errors, command_errors=self.command_errors)

    def _put(self,data,status=False,ref=0,mic=1):
        if self._shutdown_requested: return
        self.last_audio_block=time.monotonic()
        # A duplex output underrun is not an input discontinuity. The actual
        # electrical REF input already records the emitted stimulus.
        input_gap=bool(getattr(status,'input_overflow',False) or getattr(status,'input_underflow',False))
        output_gap=bool(getattr(status,'output_overflow',False) or getattr(status,'output_underflow',False))
        if output_gap and not getattr(status,'priming_output',False):
            self.output_gaps+=1; self.output_last_gap_at=self.last_audio_block; self.output_last_gap_status=status
        if input_gap:
            self.input_gaps+=1; self.dropped+=1; self._input_epoch+=1
            return  # PortAudio may have inserted missing/zero samples in this block.
        if not self.blocks.write(data,self._input_epoch,ref,mic):
            self.queue_gaps+=1; self.dropped+=1; self._input_epoch+=1

    def _callback_failed(self,exc):
        self.callback_errors+=1
        self.callback_fault=type(exc).__name__
        self._request_fault(StopReason.CALLBACK_ABORT,exc)

    def _request_fault(self,reason,exc=None):
        # Called by the producer as well as the worker. The worker performs
        # the logging and hands the stream to a single shutdown coordinator.
        if self._pending_fault is None:
            self._pending_fault=(reason,exc.__traceback__ if exc is not None else None)

    def start(self,device=None,ref=0,mic=1,demo=False,noise_output=None,noise_pair=False,output_device=None):
        try:
            with self._state_lock:
                if self._state != 'new': raise RuntimeError('Audio engine is single-use')
                self._state = 'starting'
                self._start(device,ref,mic,demo,noise_output,noise_pair,output_device)
                self._state = 'running'
        except Exception as exc:
            if self._state=='starting':
                self._request_fault(StopReason.START_FAILED,exc)
                try:
                    self.stop()
                except AppError:
                    # The coordinator already recorded the failed stage.
                    log.warning('Audio startup cleanup incomplete')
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
                if self._shutdown_requested or self._pending_fault is not None: return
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
                player = self._player = PinkPlayback(pink_noise(self.fs),self.fs,output_count,selected,paired)

                def render(indata, outdata, frames, time_info, status):
                    if self.stop_event.is_set():
                        outdata.fill(0); return
                    fading = self._shutdown_requested or self._pending_fault is not None
                    player.render(outdata, frames, 0. if fading else self.noise_gain)
                    if fading and player.gain==0. and not player.remaining:
                        self._fade_done=True
                    if not fading:
                        try:
                            self._put(indata,status,input_ref,input_mic)
                        except Exception as exc:
                            # The output buffer is still writable. Request
                            # shutdown without aborting the remaining fade.
                            self._callback_failed(exc)

                def duplex(indata,outdata,frames,time_info,status):
                    started=time.monotonic()
                    if self.callback_last_at is not None:
                        self.callback_max_interval_ms=max(self.callback_max_interval_ms,(started-self.callback_last_at)*1000)
                    self.callback_last_at=started
                    self._rendering=True
                    try: render(indata,outdata,frames,time_info,status)
                    except Exception as exc:
                        self._callback_failed(exc)
                        try: outdata.fill(0)
                        except Exception: self.callback_errors+=1
                        raise sd.CallbackAbort
                    finally:
                        self._rendering=False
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
        seen=None
        scratch=np.empty((self.blocks.capacity,2),np.float32)
        while not self._shutdown_requested and self._pending_fault is None:
            lost=self.queue_gaps-self._queue_gaps_seen
            if lost:
                self._queue_gaps_seen+=lost
                self._measurement_error('ring_full',count=lost)
                seen=None
                if self._pending_fault is not None: return
            try:
                for _ in range(4):
                    if self._shutdown_requested or self._pending_fault is not None: return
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
                                self.command_errors+=1
                                log.info('Audio command rejected: track (%s)',type(ex).__name__)
                                self._track_candidate=None; self.results.put(('track_status',str(ex)))
                    except sd.PortAudioError as exc:
                        self._request_fault(StopReason.DEVICE_ERROR,exc)
                        return
                    except Exception as e:
                        self.command_errors+=1
                        log.warning('Audio command failed: %s',type(e).__name__)
                        self.results.put(('error',AppError(getattr(e,'code','OPERATION_FAILED'))))
            except queue.Empty: pass
            try: epoch,data=self.blocks.get_nowait(scratch)
            except queue.Empty:
                if self.stream is not None and time.monotonic() - self.last_audio_block > STALL_SECONDS:
                    self._request_fault(StopReason.DEVICE_STALL)
                    return
                else:
                    self.stop_event.wait(.002)
                continue
            if epoch!=self._input_epoch:
                # Discard only obsolete blocks, preserve the next continuous segment.
                self.latest=None; self.frames=0; continue
            try:
                if epoch!=seen:
                    self.dsp.clear(); self.rms_meter.clear(); self.latest=None; self.frames=0
                    self._track_candidate=None; seen=epoch
                audio_block(data)
                self.levels=self.rms_meter.update(data)
                # Instantaneous maximum is used only for clipping protection.
                self.clipping=bool(np.max(np.abs(data))>=.999)
                if self.clipping:
                    self.latest=None; self.frames=0; self.dsp.clear()
                    self._consecutive_dsp_errors=0
                    continue
                t=self.dsp.push(data)
                self._consecutive_dsp_errors=0
                if t is not None:
                    self.latest=t if epoch==self._input_epoch else None
                    self.frames=self.dsp.frames if epoch==self._input_epoch else 0
                    self.latest_epoch=epoch+self._dsp_epoch
            except sd.PortAudioError as exc:
                self._request_fault(StopReason.DEVICE_ERROR,exc)
            except Exception as exc:
                seen=None
                self._measurement_error('block',exc)

    def _measurement_error(self,kind,exc=None,count=1):
        self.dsp_errors+=count
        self._consecutive_dsp_errors+=count
        self._dsp_epoch+=1
        self.latest=None; self.frames=0; self.clipping=False
        self.levels=(-120.,-120.)
        stack=_stack_signature(traceback.extract_tb(exc.__traceback__)) if exc is not None else ''
        log.warning('Audio measurement dropped: %s type=%s count=%s consecutive=%s stack=%s',
                    kind,type(exc).__name__ if exc is not None else '-',count,self._consecutive_dsp_errors,stack)
        if self._consecutive_dsp_errors>=DSP_ERROR_LIMIT:
            self._request_fault(StopReason.DSP_ERROR_LIMIT,exc)

    def _worker_guard(self):
        while not self._shutdown_requested and self._pending_fault is None:
            try:
                self._work()
                break
            except sd.PortAudioError as exc:
                self._request_fault(StopReason.DEVICE_ERROR,exc)
            except Exception as exc:
                self._measurement_error('worker',exc)
                self.stop_event.wait(.002)
        if self._pending_fault is not None:
            self._begin_shutdown()

    def coherent_snapshot(self):
        # Never expose a pre-gap FFT as a current measurement.
        epoch=self.input_epoch; trace=self.latest
        if self.latest_epoch!=epoch or self.frames<4 or self.clipping or self._shutdown_requested or self._pending_fault is not None: return None
        return trace if epoch==self.input_epoch else None

    def _begin_shutdown(self):
        with self._state_lock:
            if self._state in ('closed','fault','stopping'): return
            reason,tb=self._pending_fault or (StopReason.USER_STOP,None)
            self.stop_reason=reason
            if reason in (StopReason.DEVICE_ERROR,StopReason.CALLBACK_ABORT,StopReason.DEVICE_STALL):
                self.failure_code='DEVICE_LOST'
                self.stream_error=('Audio stream stopped receiving samples'
                                   if reason==StopReason.DEVICE_STALL else 'Audio device interrupted')
            elif reason==StopReason.DSP_ERROR_LIMIT:
                self.failure_code='DSP_STOPPED'
                self.stream_error='Consecutive measurement errors'
            stack=_stack_signature(traceback.extract_tb(tb) if tb else traceback.extract_stack()[:-1])
            self._pending_fault=None
            self._state='stopping'
            self._shutdown_requested=True
            player=self._player
            audible=bool(player is not None and (self.noise_gain or player.gain or self._rendering))
            self.noise_gain=0.
            threading.Thread(target=self._shutdown,args=(audible,stack),
                             name='audio-shutdown',daemon=True).start()

    def _shutdown_error(self,stage,kind):
        self.shutdown_errors+=1
        log.error('Audio shutdown failed: phase=%s type=%s reason=%s diagnostics=%s',
                  stage,kind,self.stop_reason,self.diagnostics())

    def _native_step(self,stage,method):
        self._shutdown_phase=stage
        began=perf_counter()
        try:
            # sounddevice defaults to ignoring native shutdown errors.
            method(ignore_errors=False)
        except Exception as exc:
            self._shutdown_error(stage,type(exc).__name__)
            return False
        elapsed=perf_counter()-began
        log.info('Audio shutdown: %s finished in %.1f ms',stage,elapsed*1000)
        if stage=='stop' and elapsed>=NATIVE_STOP_WAIT_SECONDS:
            self._shutdown_error(stage,'TimeoutError')
            return False
        return True

    def _shutdown(self,audible,stack):
        self._shutdown_phase='fade'
        if audible:
            deadline=perf_counter()+FADE_WAIT_SECONDS
            while not self._fade_done and perf_counter()<deadline:
                self.stop_event.wait(.002)
        log.info('Audio shutdown: fade=%s', 'not_needed' if not audible else
                 'complete' if self._fade_done else 'callback_timeout')
        log.info('Audio stop_event: reason=%s diagnostics=%s stack=%s',
                 self.stop_reason,self.diagnostics(),stack)
        self.stop_event.set()
        stream=self.stream
        if stream is not None:
            # Never call abort or close concurrently with another native call
            # on the same stream, even when the caller has timed out waiting.
            if not self._native_step('stop',stream.stop):
                self._native_step('abort',stream.abort)
            self._native_step('close',stream.close)
            self.stream=None
        for worker in (self.demo_thread,self.thread):
            if worker and worker.ident is not None:
                worker.join(timeout=3)
                if worker.is_alive(): self._shutdown_error('join','TimeoutError')
        with self._state_lock:
            self._state='fault' if self.shutdown_errors or self._shutdown_timed_out else 'closed'
            self._shutdown_phase='done'
            self.shutdown_finished.set()

    def stop(self):
        if self.shutdown_finished.is_set(): return
        self._begin_shutdown()
        if not self.shutdown_finished.wait(FADE_WAIT_SECONDS+NATIVE_STOP_WAIT_SECONDS):
            if not self._shutdown_timed_out:
                self._shutdown_timed_out=True
                self._shutdown_error(self._shutdown_phase,'TimeoutError')
            raise AppError('AUDIO_STOP_PENDING')
        if self.shutdown_errors:
            raise AppError('AUDIO_STOP')
