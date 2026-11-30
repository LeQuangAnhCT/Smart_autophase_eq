"""Display-only band-limited impulse estimate from the measured transfer function."""
import numpy as np

def impulse_preview(trace):
    f=trace.f
    if len(f)<16 or not np.isfinite(trace.fs) or trace.fs<=0:
        return np.array([]),np.array([])
    n=2*(len(f)-1)
    if not np.allclose(f,np.fft.rfftfreq(n,1/trace.fs),rtol=1e-5,atol=1e-5):
        return np.array([]),np.array([])
    valid=(f>=20)&(f<=min(20000,trace.fs*.45))&np.isfinite(trace.mag)&np.isfinite(trace.phase)&(trace.coh>=.6)
    if valid.sum()<max(16,.10*np.count_nonzero((f>=20)&(f<=min(20000,trace.fs*.45)))):
        return np.array([]),np.array([])
    h=np.zeros(len(f),complex)
    h[valid]=10**(np.clip(trace.mag[valid],-120,60)/20)*np.exp(1j*np.deg2rad(trace.phase[valid]))
    y=np.fft.fftshift(np.fft.irfft(h,n=n)); t=(np.arange(n)-n//2)*1000/trace.fs
    peak=np.max(abs(y))
    if not np.isfinite(peak) or peak<=1e-12: return np.array([]),np.array([])
    keep=abs(t)<=50
    return t[keep],100*y[keep]/peak
