import os
os.environ.setdefault('SD_ENABLE_ASIO','1')
import queue, threading, time
import numpy as np
from scipy import signal
import sounddevice as sd
from dsp import Analyzer

class AudioEngine:
    def __init__(self,fs,n):
        self.dsp=Analyzer(fs,n); self.fs=fs; self.blocks=queue.Queue(maxsize=32); self.commands=queue.Queue(); self.results=queue.Queue(); self.stop_event=threading.Event(); self.stream=None; self.thread=None; self.demo_thread=None; self.dropped=0; self.latest=None; self.levels=(-120.,-120.); self.clipping=False; self.frames=0
    def _put(self,data,status=False):
        if status: self.dropped+=1
        try: self.blocks.put_nowait(data)
        except queue.Full: self.dropped+=1
    def start(self,device=None,ref=0,mic=1,demo=False):
        if not demo:
            dev=sd.query_devices(device); host=sd.query_hostapis(dev['hostapi'])['name']; extra=None; channels=max(ref,mic)+1
            if 'ASIO' in host.upper(): extra=sd.AsioSettings(channel_selectors=[ref,mic]); channels=2
            if ref==mic: raise ValueError('Choose different reference and microphone channels')
            sd.check_input_settings(device=device,channels=channels,samplerate=self.fs,dtype='float32',extra_settings=extra)
            def callback(indata,frames,time_info,status):
                data=indata.copy() if extra is not None else indata[:,[ref,mic]].copy()
                self._put(data,bool(status))
            self.stream=sd.InputStream(device=device,channels=channels,samplerate=self.fs,dtype='float32',blocksize=0,latency='high',callback=callback,extra_settings=extra)
            try: self.stream.start()
            except Exception: self.stream.close(); self.stream=None; raise
        self.thread=threading.Thread(target=self._work,daemon=True); self.thread.start()
        if demo:
            self.demo_thread=threading.Thread(target=self._demo,daemon=True); self.demo_thread.start()
    def _demo(self):
        rng=np.random.default_rng(83); n=1024; lag=round(self.fs*.0125); tail=np.zeros(lag); sos=signal.butter(2,7000,fs=self.fs,output='sos'); zi=np.zeros((len(sos),2)); deadline=time.monotonic()
        while not self.stop_event.is_set():
            x=rng.normal(0,.09,n); y,zi=signal.sosfilt(sos,x,zi=zi); data=np.r_[tail,y]; tail=data[-lag:]; y=data[:n]*1.7+rng.normal(0,.001,n)
            self._put(np.column_stack((x,y)).astype(np.float32)); deadline+=n/self.fs; self.stop_event.wait(max(0,deadline-time.monotonic()))
    def _work(self):
        seen=0
        while not self.stop_event.is_set():
            try:
                while True:
                    cmd,arg=self.commands.get_nowait()
                    try:
                        if cmd=='find':
                            lag,q=self.dsp.find_delay(); self.dsp.set_delay(lag); self.latest=None; self.frames=0; self.results.put(('delay',(lag,q)))
                        elif cmd=='delay': self.dsp.set_delay(arg); self.latest=None; self.frames=0; self.results.put(('delay',(arg,None)))
                    except Exception as e: self.results.put(('error',str(e)))
            except queue.Empty: pass
            try: data=self.blocks.get(timeout=.05)
            except queue.Empty: continue
            if seen!=self.dropped:
                seen=self.dropped; self.dsp.clear(); self.latest=None; self.frames=0
                # Discard queued pre-gap data rather than joining discontinuous blocks.
                while True:
                    try: self.blocks.get_nowait()
                    except queue.Empty: break
                continue
            self.levels=tuple(20*np.log10(np.maximum(np.sqrt(np.mean(data**2,axis=0)),1e-9)))
            self.clipping=bool(np.max(abs(data))>=.999)
            try:
                t=self.dsp.push(data)
                if t is not None: self.latest=t; self.frames=self.dsp.frames
            except Exception as e: self.results.put(('error',str(e))); self.stop_event.set()
    def stop(self):
        self.stop_event.set()
        if self.stream is not None:
            try: self.stream.abort()
            finally: self.stream.close()
        for th in (self.thread,self.demo_thread):
            if th: th.join(timeout=2)
