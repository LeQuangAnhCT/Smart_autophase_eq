"""Independent DSP implementation; no Smaart code or runtime required."""
from dataclasses import dataclass
import numpy as np
from scipy import fft, signal, optimize
from scipy.ndimage import median_filter
from smart_autophase.core.errors import AppError
from smart_autophase.core.validation import acquisition, analysis_range, audio_block, sample_rate
from smart_autophase.core.spectral_statistics import SpectralWeights, corrected_coherence

@dataclass
class Trace:
    f: np.ndarray
    mag: np.ndarray
    phase: np.ndarray
    coh: np.ndarray
    rta: np.ndarray
    fs: int
    delay_samples: float
    name: str = 'Live'
    color: str = '#51dfb6'
    role: str = 'Other'
    synthetic: bool = False
    source_known: bool = True
    coh_raw: np.ndarray | None = None
    n_eff: np.ndarray | None = None
    snr_db: np.ndarray | None = None
    calibration: str = ''
    positions: int = 1
    def clone(self, name, color):
        return Trace(self.f.copy(),self.mag.copy(),self.phase.copy(),self.coh.copy(),
                     self.rta.copy(),self.fs,self.delay_samples,name,color,self.role,
                     self.synthetic,self.source_known,
                     None if self.coh_raw is None else self.coh_raw.copy(),
                     None if self.n_eff is None else self.n_eff.copy(),
                     None if self.snr_db is None else self.snr_db.copy(),
                     self.calibration,self.positions)

class Analyzer:
    sxx: np.ndarray | None
    syy: np.ndarray | None
    sxy: np.ndarray | None

    def __init__(self, fs=48000, n=32768):
        acquisition(fs, n)
        self.fs,self.n=int(fs),int(n)
        self.capacity=max(4*n, int(3*fs))
        self.buf=np.zeros((self.capacity*2,2),np.float32)
        self.pos=self.count=self.pending=0
        self.delay: float=0
        self._delay_integer=0
        self._delay_ramp=np.ones(len(np.fft.rfftfreq(n)),dtype=np.complex128)
        self.window=np.hanning(self.n)
        self._window_sum=self.window.sum()
        self._fft_input=np.empty((2,self.n),dtype=np.float64)
        self.f=np.fft.rfftfreq(n,1/fs)
        self._power_x=np.empty_like(self.f)
        self._power_y=np.empty_like(self.f)
        self._cross=np.empty(len(self.f),dtype=np.complex128)
        # Keep the existing treble response and progressively lengthen bass averaging.
        self._depth_scale = 1.0 + 1.0 / (1.0 + (self.f / 500.0) ** 2)
        self._depth_setting=None
        self.average_depth=6
        self.hop=max(1,n//2)
        self.input_silent=True
        self.reset_average()
    def reset_average(self):
        self.sxx=self.syy=self.sxy=None; self.frames=0
        self.statistics=SpectralWeights(self.window,self.hop,len(self.f))
    def clear(self):
        self.pos=self.count=self.pending=0; self.reset_average()
    def set_delay(self, samples):
        if not np.isfinite(samples): raise AppError('INVALID_INPUT', 'Delay must be finite')
        if abs(samples)>self.fs/2: raise ValueError('Delay limit +/-500 ms')
        self.delay=float(samples); self._delay_integer=int(samples)
        self._delay_ramp=np.exp(2j*np.pi*self.f*(self.delay-self._delay_integer)/self.fs)
        self.reset_average(); self.pending=self.n
    def history(self, n):
        n=min(n,self.count); end=self.pos+self.capacity
        return self.buf[end-n:end]
    def push(self,data):
        data=np.asarray(data,dtype=np.float32)
        audio_block(data)
        if data.ndim!=2 or data.shape[1]!=2: raise ValueError('Expected two synchronized input channels')
        latest=None; offset=0
        # Consume fixed sample hops independent of driver callback block sizes.
        while offset<len(data):
            needed=max(self.n+abs(self._delay_integer)-self.count,self.hop-self.pending,1)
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
        need=self.n+abs(self._delay_integer)
        if self.count<need or self.pending<self.hop: return None
        self.pending=0
        a=self.history(need)
        delay=self._delay_integer
        if delay>=0: x,y=a[:self.n,0],a[delay:delay+self.n,1]
        else: x,y=a[-delay:-delay+self.n,0],a[:self.n,1]
        np.multiply(x,self.window,out=self._fft_input[0])
        np.multiply(y,self.window,out=self._fft_input[1])
        X,Y=fft.rfft(self._fft_input,axis=-1,overwrite_x=True,workers=1)
        if self.delay!=delay: Y*=self._delay_ramp
        xx,yy,xy=self._power_x,self._power_y,self._cross
        np.abs(X,out=xx); np.square(xx,out=xx)
        np.abs(Y,out=yy); np.square(yy,out=yy)
        np.conjugate(X,out=xy); np.multiply(Y,xy,out=xy)
        quiet=not np.any(xx>0) or not np.any(yy>0)
        self.input_silent=quiet
        if quiet:
            amp=np.sqrt(yy)*2/self._window_sum; amp[0]/=2; amp[-1]/=2
            rta=20*np.log10(np.maximum(amp,1e-9))
            self.reset_average()
            return Trace(self.f.copy(),np.full_like(self.f,np.nan),np.full_like(self.f,np.nan),np.zeros_like(self.f),rta,self.fs,self.delay)
        depth_setting = max(4, int(self.average_depth))
        if depth_setting != self._depth_setting:
            self._depth_setting = depth_setting
            self._depth = depth_setting * self._depth_scale
            self._steady_alpha = 1.0 / self._depth
        alpha = (self._steady_alpha if self.frames+1 >= 2*depth_setting
                 else 1.0 / np.minimum(self.frames + 1, self._depth))
        n_eff=self.statistics.update(alpha)
        sxx,syy,sxy=self.sxx,self.syy,self.sxy
        if sxx is None or syy is None or sxy is None:
            self.sxx=sxx=xx.copy()
            self.syy=syy=yy.copy()
            self.sxy=sxy=xy.copy()
        else:
            retain=1-alpha
            for average,frame in ((sxx,xx),(syy,yy),(sxy,xy)):
                average*=retain
                frame*=alpha
                average+=frame
        self.frames+=1
        floor=max(float(np.max(sxx))*1e-8,1e-300)
        mic_floor=max(float(np.max(syy))*1e-9,1e-300)
        valid=(sxx>floor)&(syy>mic_floor)
        H=np.divide(sxy,sxx,out=np.zeros_like(sxy),where=valid)
        raw=np.clip(np.abs(sxy)**2/np.maximum(sxx*syy,1e-300),0,1)
        raw[~valid]=0
        coh=corrected_coherence(raw,n_eff)
        coh[~valid]=0
        snr=coh/np.maximum(1-coh,1e-12)
        valid=valid&(snr>=2)  # >=3.01 dB coherent-to-incoherent power per bin.
        if self.frames<4: coh[:]=0
        mag=20*np.log10(np.maximum(np.abs(H),1e-9)); mag[~valid]=np.nan
        phase=np.angle(H,deg=True); phase[~valid]=np.nan
        amp=np.sqrt(syy)*2/self._window_sum; amp[0]/=2; amp[-1]/=2
        rta=20*np.log10(np.maximum(amp,1e-9))
        return Trace(self.f.copy(),mag,phase,coh,rta,self.fs,self.delay,
                     coh_raw=raw,n_eff=n_eff,snr_db=10*np.log10(np.maximum(snr,1e-12)))
    def find_delay(self):
        a=self.history(min(self.count,2*self.fs)).copy()
        return estimate_delay(a[:,0],a[:,1],self.fs)

def _fractional_peak(values,index):
    """Locally reconstruct a band-limited peak, then parabolic interpolation.

    A parabola on three native samples biases broad-band correlation peaks.
    Windowed-sinc reconstruction makes the final three points 1/128 sample
    apart, without allocating a globally oversampled two-second correlation.
    """
    radius=32
    positions=np.arange(max(0,index-radius),min(len(values),index+radius+1))
    offsets=np.linspace(-.5,.5,129)
    delta=index+offsets[:,None]-positions[None,:]
    kernel=np.sinc(delta)*np.sinc(delta/radius)
    kernel[abs(delta)>=radius]=0
    curve=kernel@np.asarray(values[positions],dtype=np.float64)
    curve*=1 if values[index]>=0 else -1
    best=int(np.argmax(curve)); offset=offsets[best]
    if 0<best<len(curve)-1:
        left,center,right=curve[best-1:best+2]
        denominator=left-2*center+right
        if denominator<0: offset+=float(np.clip(.5*(left-right)/denominator,-1,1))/128
    return 0. if abs(offset)<.001 else float(np.clip(offset,-.5,.5))


def estimate_delay(x,y,fs,max_ms=500):
    sample_rate(fs)
    if not np.isfinite(max_ms) or not 0 < max_ms <= 500: raise AppError('INVALID_INPUT', 'Invalid delay search range')
    if np.ndim(x)!=1 or np.ndim(y)!=1 or len(x)!=len(y) or len(x)>fs*10 or not np.isfinite(x).all() or not np.isfinite(y).all(): raise AppError('INVALID_INPUT', 'Invalid delay input buffers')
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
    raw_lag=float(lags[raw_i])+_fractional_peak(c,raw_i)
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
        return raw_lag,raw_quality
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
    if peak<12*noise:return raw_lag,raw_quality
    peaks=signal.find_peaks(envelope,distance=max(1,round(.0002*fs)))[0]
    strong=peaks[search[peaks]&(envelope[peaks]>=max(.45*peak,12*noise))]
    if not len(strong):return raw_lag,raw_quality
    # An earlier substantial arrival is preferred to a later echo. This is
    # a heuristic, not a guarantee of identifying the physical direct sound.
    selected=int(strong[0]); lag=int(ilags[selected])
    quality=float(abs(c[np.argmin(abs(lags-lag))]))
    if quality<.12:return raw_lag,raw_quality
    refined=raw_lag if lag==int(lags[raw_i]) else float(lag)+_fractional_peak(ir,selected)
    return refined,quality


def peq_response(f,fs,fc,gain,q):
    sample_rate(fs)
    if not np.isfinite([fc,gain,q]).all() or not 0 < fc < fs/2 or not .05 <= q <= 100 or not -60 <= gain <= 60: raise AppError('INVALID_INPUT', 'Invalid PEQ parameters')
    A=10**(gain/40); w=2*np.pi*fc/fs; alpha=np.sin(w)/(2*q); c=np.cos(w)
    b=np.array([1+alpha*A,-2*c,1-alpha*A]); a=np.array([1+alpha/A,-2*c,1-alpha/A]); z=np.exp(-2j*np.pi*f/fs)
    return (b[0]+b[1]*z+b[2]*z*z)/(a[0]+a[1]*z+a[2]*z*z)

def eq_curve(f,fs,filters):
    h=np.ones(len(f),complex)
    for p in filters: h*=peq_response(f,fs,p['frequency'],p['gain'],p['q'])
    return 20*np.log10(np.maximum(abs(h),1e-12)),np.angle(h,deg=True)

def narrow_dips(f,mag):
    step=float(np.log2(f[1]/f[0]));width=max(3,2*round((1/6)/step/2)+1)
    local=median_filter(mag,size=width,mode='nearest')
    dips=(local-mag)>6
    excluded=np.zeros(len(f),dtype=bool)
    edges=np.flatnonzero(np.diff(np.r_[False,dips,False].astype(int)))
    for left,right in zip(edges[::2],edges[1::2]):
        if (right-left)*step<=1/12:excluded[left:right]=True
    return excluded


def propose_eq(t,lo=80,hi=12000,target=0,max_filters=5,min_coh=.8):
    hi=min(hi,t.fs*.45)
    analysis_range(lo,hi,t.fs,target)
    if not isinstance(max_filters,int) or not 0<=max_filters<=32 or not np.isfinite(min_coh) or not 0<=min_coh<=1: raise AppError('INVALID_INPUT', 'Invalid EQ bounds')
    if not t.source_known: raise AppError('CSV_PROVENANCE')
    if not 20<=lo<hi: raise ValueError('Invalid frequency range')
    f=np.geomspace(lo,hi,300); source=(t.f>0)&np.isfinite(t.mag)
    if source.sum()<10: raise ValueError('No valid trace')
    mag=np.interp(np.log(f),np.log(t.f[source]),t.mag[source]); coh=np.interp(f,t.f,t.coh)
    valid=(coh>=min_coh)&(f>=max(t.f[source].min(),2*t.fs/(2*(len(t.f)-1))))&(f<=t.f[source].max())
    valid&=np.interp(f,t.f,np.isfinite(t.mag).astype(float))>=.999
    # Remove narrow cancellations from the fitting objective, not from raw data.
    valid&=~narrow_dips(f,mag)
    if valid.sum()<30: raise ValueError('Not enough coherent data (>=80%)')
    residual=mag-target; filters=[];weights=np.clip(coh,0,1)**2
    weights=weights/np.mean(weights[valid])
    if np.ptp(coh[valid])<1e-12:weights[valid]=1.
    mse=lambda values:float(np.average(values[valid]**2,weights=weights[valid]))
    # Greedy cut-only fitting, bounded gains/Q; weighting in log-frequency space.
    for _ in range(max_filters):
        score=np.where(valid,residual*weights,-np.inf); i=int(np.argmax(score))
        if residual[i]<1.25: break
        def fun(p):
            h=peq_response(f,t.fs,np.exp(p[0]),p[1],np.exp(p[2])); d=20*np.log10(abs(h)); return ((residual+d)*np.sqrt(weights))[valid]
        bounds=([np.log(lo),-6,np.log(.4)],[np.log(hi),0,np.log(8)])
        fit=optimize.least_squares(fun,[np.log(f[i]),-min(6,residual[i]),np.log(2)],bounds=bounds,max_nfev=70)
        fc,g,q=float(np.exp(fit.x[0])),float(fit.x[1]),float(np.exp(fit.x[2])); d=20*np.log10(abs(peq_response(f,t.fs,fc,g,q)))
        if g>-.5 or mse(residual+d)>=mse(residual)-.03: break
        p={'frequency':round(fc,1),'gain':round(g,2),'q':round(q,2),'type':'PEQ'}; filters.append(p)
        residual+=eq_curve(f,t.fs,[p])[0]
    return filters


def average_positions(traces,name='Position average',min_coh=.8):
    """A magnitude-only spatial mean; every position must support each bin."""
    if not 2<=len(traces)<=8: raise AppError('INVALID_INPUT','Select 2..8 positions')
    first=traces[0]
    for trace in traces:
        if not trace.source_known: raise AppError('CSV_PROVENANCE')
        if trace.positions!=1 or (trace.fs,trace.role,trace.synthetic,trace.calibration)!=(first.fs,first.role,first.synthetic,first.calibration) or not np.array_equal(trace.f,first.f):
            raise AppError('INVALID_INPUT','Positions must share speaker role, FFT grid, calibration and source type')
    magnitudes=np.stack([trace.mag for trace in traces])
    coherence=np.stack([trace.coh for trace in traces])
    reliable=np.all(np.isfinite(magnitudes)&(coherence>=min_coh),axis=0)
    weights=np.where(np.isfinite(magnitudes),coherence**2,0)
    power=10**(np.clip(np.nan_to_num(magnitudes,nan=-300),-300,300)/10)
    mean=np.sum(weights*power,axis=0)/np.maximum(np.sum(weights,axis=0),1e-30)
    out=first.clone(name,first.color)
    out.mag=np.where(reliable,10*np.log10(np.maximum(mean,1e-30)),np.nan)
    out.coh=np.where(reliable,np.min(coherence,axis=0),0)
    out.phase=np.full_like(out.f,np.nan);out.rta=np.full_like(out.f,np.nan)
    out.delay_samples=0.;out.positions=len(traces)
    out.coh_raw=out.n_eff=out.snr_db=None
    return out

def align_pair(a,b,lo,hi,max_ms=30):
    analysis_range(lo,hi,min(a.fs,b.fs))
    if not np.isfinite(max_ms) or not 0<max_ms<=500: raise AppError('INVALID_INPUT', 'Invalid alignment search range')
    if not a.source_known or not b.source_known: raise AppError('CSV_PROVENANCE')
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
