"""Independent DSP implementation; no Smaart code or runtime required."""
from dataclasses import dataclass
import numpy as np
from scipy import signal, optimize

@dataclass
class Trace:
    f: np.ndarray
    mag: np.ndarray
    phase: np.ndarray
    coh: np.ndarray
    rta: np.ndarray
    fs: int
    delay_samples: int
    name: str = 'Live'
    color: str = '#51dfb6'
    role: str = 'Other'
    synthetic: bool = False
    def clone(self, name, color):
        return Trace(*(x.copy() for x in (self.f,self.mag,self.phase,self.coh,self.rta)),self.fs,self.delay_samples,name,color,self.role,self.synthetic)

class Analyzer:
    def __init__(self, fs=48000, n=32768):
        self.fs,self.n=fs,n
        self.capacity=max(4*n, int(3*fs))
        self.buf=np.zeros((self.capacity*2,2),np.float32)
        self.pos=self.count=self.pending=0
        self.delay=0
        self.window=np.hanning(n)
        self.f=np.fft.rfftfreq(n,1/fs)
        # Keep the existing treble response and progressively lengthen bass averaging.
        self._depth_scale = 1.0 + 1.0 / (1.0 + (self.f / 500.0) ** 2)
        self.average_depth=6
        self.hop=max(1,n//2)
        self.reset_average()
    def reset_average(self):
        self.sxx=self.syy=self.sxy=None; self.frames=0
    def clear(self):
        self.pos=self.count=self.pending=0; self.reset_average()
    def set_delay(self, samples):
        if abs(samples)>self.fs//2: raise ValueError('Delay limit +/-500 ms')
        self.delay=int(samples); self.reset_average(); self.pending=self.n
    def history(self, n):
        n=min(n,self.count); end=self.pos+self.capacity
        return self.buf[end-n:end]
    def push(self,data):
        data=np.asarray(data,dtype=np.float32)
        if data.ndim!=2 or data.shape[1]!=2: raise ValueError('Expected two synchronized input channels')
        latest=None; offset=0
        # Consume fixed sample hops independent of driver callback block sizes.
        while offset<len(data):
            needed=max(self.n+abs(self.delay)-self.count,self.hop-self.pending,1)
            take=min(needed,len(data)-offset)
            t=self._push_chunk(data[offset:offset+take]); offset+=take
            if t is not None: latest=t
        return latest

    def _push_chunk(self,data):
        n=len(data)
        if n>self.capacity: data=data[-self.capacity:]; n=len(data)
        first=min(n,self.capacity-self.pos)
        for base in (0,self.capacity):
            self.buf[base+self.pos:base+self.pos+first]=data[:first]
            self.buf[base:base+n-first]=data[first:]
        self.pos=(self.pos+n)%self.capacity; self.count=min(self.count+n,self.capacity); self.pending+=n
        need=self.n+abs(self.delay)
        if self.count<need or self.pending<self.hop: return None
        self.pending=0
        a=self.history(need)
        if self.delay>=0: x,y=a[:self.n,0],a[self.delay:self.delay+self.n,1]
        else: x,y=a[-self.delay:-self.delay+self.n,0],a[:self.n,1]
        X=np.fft.rfft(x*self.window); Y=np.fft.rfft(y*self.window)
        xx=np.abs(X)**2; yy=np.abs(Y)**2; xy=Y*np.conj(X)
        quiet=min(np.sqrt(np.mean(x*x)),np.sqrt(np.mean(y*y)))<10**(-75/20)
        if quiet:
            amp=np.sqrt(yy)*2/self.window.sum(); amp[0]/=2; amp[-1]/=2
            rta=20*np.log10(np.maximum(amp,1e-9))
            self.reset_average()
            return Trace(self.f.copy(),np.full_like(self.f,np.nan),np.full_like(self.f,np.nan),np.zeros_like(self.f),rta,self.fs,self.delay)
        depth = max(4, int(self.average_depth)) * self._depth_scale
        alpha = 1.0 / np.minimum(self.frames + 1, depth)
        if self.sxx is None: self.sxx,self.syy,self.sxy=xx,yy,xy
        else:
            self.sxx=(1-alpha)*self.sxx+alpha*xx; self.syy=(1-alpha)*self.syy+alpha*yy; self.sxy=(1-alpha)*self.sxy+alpha*xy
        self.frames+=1
        floor=max(float(np.max(self.sxx))*1e-8,1e-20)
        mic_floor=max(float(np.max(self.syy))*1e-9,1e-20)
        valid=(self.sxx>floor)&(self.syy>mic_floor)
        H=np.divide(self.sxy,self.sxx,out=np.zeros_like(self.sxy),where=valid)
        coh=np.clip(np.abs(self.sxy)**2/np.maximum(self.sxx*self.syy,1e-30),0,1)
        coh[~valid]=0
        if self.frames<4: coh[:]=0
        mag=20*np.log10(np.maximum(np.abs(H),1e-9)); mag[~valid]=np.nan
        phase=np.angle(H,deg=True); phase[~valid]=np.nan
        amp=np.sqrt(self.syy)*2/self.window.sum(); amp[0]/=2; amp[-1]/=2
        rta=20*np.log10(np.maximum(amp,1e-9))
        return Trace(self.f.copy(),mag,phase,coh,rta,self.fs,self.delay)
    def find_delay(self):
        a=self.history(min(self.count,2*self.fs)).copy()
        return estimate_delay(a[:,0],a[:,1],self.fs)

def estimate_delay(x,y,fs,max_ms=500):
    if len(x)<fs: raise ValueError('Need at least 1 second of continuous signal')
    x=np.asarray(x,dtype=float); y=np.asarray(y,dtype=float)
    x=x-x.mean(); y=y-y.mean()
    if min(np.std(x),np.std(y))<1e-5: raise ValueError('Signal too quiet')
    # Normalized linear cross-correlation; positive lag = MIC arrives later.
    c=signal.correlate(y,x,method='fft'); lags=signal.correlation_lags(len(y),len(x))
    maxlag=int(fs*max_ms/1000); mask=np.abs(lags)<=maxlag
    lags=lags[mask]; c=c[mask]; n=len(x)
    px=np.r_[0,np.cumsum(x*x)]; py=np.r_[0,np.cumsum(y*y)]
    ax=np.maximum(-lags,0); ay=np.maximum(lags,0); length=n-np.abs(lags)
    c=c/np.sqrt(np.maximum((px[ax+length]-px[ax])*(py[ay+length]-py[ay]),1e-30))
    # Keep raw correlation as a signal-quality guard, but pink noise and
    # strong low-frequency reflections can bias its maximum by milliseconds.
    raw_i=int(np.argmax(np.abs(c))); raw_quality=float(abs(c[raw_i]))
    if raw_quality<.12 or abs(lags[raw_i])==maxlag:
        raise ValueError(f'Unreliable delay (correlation {raw_quality:.2f}); use broadband noise / check routing')
    # Estimate a regularized transfer impulse using overlapping Welch blocks.
    # The reference spectrum is divided out rather than letting LF pink-noise
    # energy dominate. Coherence weights suppress noise-only frequency bins.
    size=min(16384,2**int(np.floor(np.log2(len(x)//3))))
    f,xx=signal.welch(x,fs=fs,nperseg=size,noverlap=size//2)
    _,yy=signal.welch(y,fs=fs,nperseg=size,noverlap=size//2)
    _,xy=signal.csd(x,y,fs=fs,nperseg=size,noverlap=size//2)
    coh=np.clip(abs(xy)**2/np.maximum(xx*yy,1e-30),0,1)
    usable=(f>=120)&(f<=min(12000,fs*.42))&(coh>=.6)&(xx>max(xx)*1e-7)&(yy>max(yy)*1e-7)
    # Narrow-band sub measurements and long delays cannot always be resolved
    # with this estimator. Fall back to the raw peak in those cases.
    if usable.sum()<24 or np.count_nonzero(usable&(f>=1000))<12 or abs(lags[raw_i])>=size//4:
        return int(lags[raw_i]),raw_quality
    h=np.divide(xy,xx,out=np.zeros_like(xy),where=usable)
    # Moderate whitening of the measured response preserves direct-arrival
    # timing while reducing domination by resonances.
    magnitude=abs(h); scale=np.median(magnitude[usable])
    h=np.where(usable,h/np.sqrt(np.maximum(magnitude,scale*.05))*coh**2,0)
    ir=np.fft.fftshift(np.fft.irfft(h,n=size))
    ilags=np.arange(size)-size//2
    envelope=abs(ir)
    # Search locally around the plausible raw arrival, not arbitrary noise.
    search=(abs(ilags-lags[raw_i])<=round(.020*fs))&(abs(ilags)<=maxlag)
    peak=float(np.max(envelope[search]))
    noise=float(np.median(envelope))+1e-15
    if peak<12*noise:return int(lags[raw_i]),raw_quality
    peaks=signal.find_peaks(envelope,distance=max(1,round(.0002*fs)))[0]
    strong=peaks[search[peaks]&(envelope[peaks]>=max(.45*peak,12*noise))]
    if not len(strong):return int(lags[raw_i]),raw_quality
    # An earlier substantial arrival is preferred to a later echo. This is
    # a heuristic, not a guarantee of identifying the physical direct sound.
    selected=int(strong[0]); lag=int(ilags[selected])
    quality=float(abs(c[np.argmin(abs(lags-lag))]))
    if quality<.12:return int(lags[raw_i]),raw_quality
    return lag,quality


def peq_response(f,fs,fc,gain,q):
    A=10**(gain/40); w=2*np.pi*fc/fs; alpha=np.sin(w)/(2*q); c=np.cos(w)
    b=np.array([1+alpha*A,-2*c,1-alpha*A]); a=np.array([1+alpha/A,-2*c,1-alpha/A]); z=np.exp(-2j*np.pi*f/fs)
    return (b[0]+b[1]*z+b[2]*z*z)/(a[0]+a[1]*z+a[2]*z*z)

def eq_curve(f,fs,filters):
    h=np.ones(len(f),complex)
    for p in filters: h*=peq_response(f,fs,p['frequency'],p['gain'],p['q'])
    return 20*np.log10(np.maximum(abs(h),1e-12)),np.angle(h,deg=True)

def propose_eq(t,lo=80,hi=12000,target=0,max_filters=5,min_coh=.8):
    hi=min(hi,t.fs*.45)
    if not 20<=lo<hi: raise ValueError('Invalid frequency range')
    f=np.geomspace(lo,hi,300); source=(t.f>0)&np.isfinite(t.mag)
    if source.sum()<10: raise ValueError('No valid trace')
    mag=np.interp(np.log(f),np.log(t.f[source]),t.mag[source]); coh=np.interp(f,t.f,t.coh)
    valid=(coh>=min_coh)&(f>=max(t.f[source].min(),2*t.fs/(2*(len(t.f)-1))))&(f<=t.f[source].max())
    if valid.sum()<30: raise ValueError('Not enough coherent data (>=80%)')
    residual=mag-target; filters=[]
    # Greedy cut-only fitting, bounded gains/Q; weighting in log-frequency space.
    for _ in range(max_filters):
        score=np.where(valid,residual,-np.inf); i=int(np.argmax(score))
        if score[i]<1.25: break
        def fun(p):
            h=peq_response(f,t.fs,np.exp(p[0]),p[1],np.exp(p[2])); d=20*np.log10(abs(h)); return (residual+d)[valid]
        bounds=([np.log(lo),-6,np.log(.4)],[np.log(hi),0,np.log(8)])
        fit=optimize.least_squares(fun,[np.log(f[i]),-min(6,score[i]),np.log(2)],bounds=bounds,max_nfev=70)
        fc,g,q=float(np.exp(fit.x[0])),float(fit.x[1]),float(np.exp(fit.x[2])); d=20*np.log10(abs(peq_response(f,t.fs,fc,g,q)))
        if g>-.5 or np.mean((residual+d)[valid]**2)>=np.mean(residual[valid]**2)-.03: break
        p={'frequency':round(fc,1),'gain':round(g,2),'q':round(q,2),'type':'PEQ'}; filters.append(p)
        residual+=eq_curve(f,t.fs,[p])[0]
    return filters

def align_pair(a,b,lo,hi,max_ms=30):
    if not 20<=lo<hi<=min(a.fs,b.fs)*.45: raise ValueError('Invalid crossover range')
    f=np.geomspace(lo,hi,180)
    def restore(t):
        valid=np.isfinite(t.mag)&np.isfinite(t.phase)&(t.f>0)
        if valid.sum()<10: raise ValueError('Invalid phase data')
        if f[0]<2*t.fs/(2*(len(t.f)-1)) or f[0]<t.f[valid].min() or f[-1]>t.f[valid].max(): raise ValueError('Insufficient frequency resolution')
        h=10**(t.mag[valid]/20)*np.exp(1j*np.deg2rad(t.phase[valid]))
        # Restore original reference timing before comparing independently compensated captures.
        h*=np.exp(-2j*np.pi*t.f[valid]*t.delay_samples/t.fs)
        # Interpolate compensated phase first to avoid phase-wrap interpolation at long delays.
        phase=np.unwrap(np.deg2rad(t.phase[valid])); ph=np.interp(f,t.f[valid],phase)-2*np.pi*f*t.delay_samples/t.fs
        return 10**(np.interp(f,t.f[valid],t.mag[valid])/20)*np.exp(1j*ph),np.interp(f,t.f,t.coh)
    x,cx=restore(a); y,cy=restore(b); valid=(cx>=.8)&(cy>=.8)
    if valid.sum()<50: raise ValueError('Not enough coherent crossover data')
    x,y,f=x[valid],y[valid],f[valid]
    norm=np.maximum((abs(x)+abs(y))**2,1e-20)
    baseline=float(np.mean(abs(x+y)**2/norm)); best=(baseline,0.,1)
    # positive relative delay = add to B; negative = add to A.
    for d in np.linspace(-max_ms,max_ms,int(max_ms*40)+1):
        for polarity in (1,-1):
            s=float(np.mean(abs(x+polarity*y*np.exp(-2j*np.pi*f*d/1000))**2/norm))
            if s>best[0]+1e-9: best=(s,float(d),polarity)
    return {'delay_a_ms':round(max(0,-best[1]),3),'delay_b_ms':round(max(0,best[1]),3),'invert_b':best[2]<0,'score_before':round(baseline,3),'score_after':round(best[0],3)}
