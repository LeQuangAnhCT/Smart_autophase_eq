"""Spectrum display from the Hann-windowed one-sided FFT amplitude in Trace.rta.
Physical traces use coherent-amplitude dBFS/bin; convert to bin energy with
window ENBW before integration. No SPL calibration is implied.
"""
import numpy as np

def rms_bin_power(f,rta,fs):
    f=np.asarray(f); rta=np.asarray(rta)
    n=2*(len(f)-1)
    if n<4 or not np.allclose(f,np.fft.rfftfreq(n,1/fs),rtol=1e-5,atol=1e-5):
        raise ValueError('Spectrum requires a uniform FFT frequency grid')
    # Symmetric Hann: sum(w)=(n-1)/2; sum(w^2)=3(n-1)/8.
    factor=(n-1)/(3*n)
    power=10**(np.clip(rta,-180,60)/10)*factor
    power[[0,-1]]*=2
    return power

def spectrum_values(f,rta,fs,bands=0):
    f=np.asarray(f)
    power=rms_bin_power(f,rta,fs)
    if not bands:
        valid=(f>=20)&(f<=min(20000,fs/2))
        return f[valid],10*np.log10(np.maximum(power[valid],1e-18))
    # Base-2 fractional octave centers referenced to 1 kHz.
    centers=1000*2.**(np.arange(-8*bands,5*bands+1)/bands)
    centers=centers[(centers>=20)&(centers<=min(20000,fs/2))]
    ratio=2**(.5/bands)
    lo=np.searchsorted(f,centers/ratio,side='left')
    hi=np.searchsorted(f,centers*ratio,side='left')
    # Adjacent bands partition FFT bins; power (not dB) is summed.
    cs=np.r_[0.,np.cumsum(power)]
    sums=np.maximum(cs[hi]-cs[lo],1e-18)
    values=np.where(hi>lo,10*np.log10(sums),np.nan)
    return centers,values

def spectrum_history_row(f,rta,fs,grid):
    frequencies,levels=spectrum_values(f,rta,fs)
    if len(frequencies)<2:return np.full(len(grid),np.nan)
    return np.interp(grid,np.log10(frequencies),levels,left=np.nan,right=np.nan)
