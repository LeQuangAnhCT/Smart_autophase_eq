"""Display-only band-limited impulse estimate from the measured transfer function."""
import numpy as np
from smart_autophase.core.dsp import Analyzer, estimate_delay
from smart_autophase.core.errors import AppError
from smart_autophase.core.measurement_quality import analysis_bins


def loopback_report(reference,microphone,fs,driver_latency=None):
    """Electrical loopback input-path diagnostic; no emitted digital reference.

    Relative ADC-path delay can be estimated, but absolute DAC-to-ADC roundtrip
    cannot be identified from two physical input channels alone.
    """
    lag,quality=estimate_delay(reference,microphone,fs)
    if quality<.8:raise AppError('LOOPBACK_UNRELIABLE','Insufficient electrical-loopback correlation')
    n=min(8192,2**int(np.floor(np.log2(fs/8))))
    analyzer=Analyzer(fs,n);analyzer.set_delay(lag)
    trace=analyzer.push(np.column_stack((reference,microphone)))
    valid=(trace.f>=100)&(trace.f<=min(5000,fs*.4))&analysis_bins(trace,min_coherence=.9)
    if np.count_nonzero(valid)<16:raise AppError('LOOPBACK_UNRELIABLE','Insufficient reliable loopback bins')
    latency=input_latency=output_latency=None
    if driver_latency is not None:
        values=np.asarray(driver_latency,dtype=float)
        if values.size not in (1,2) or not np.isfinite(values).all() or np.any(values<0):raise AppError('INVALID_INPUT','Invalid driver latency')
        values=values.ravel();input_latency=float(values[0])*1000
        if values.size==2:
            output_latency=float(values[1])*1000;latency=input_latency+output_latency
    return {'relative_input_delay_samples':float(lag),'relative_input_delay_ms':float(lag)*1000/fs,
            'correlation':quality,'gain_db':float(np.median(trace.mag[valid])),
            'driver_reported_input_latency_ms':input_latency,'driver_reported_output_latency_ms':output_latency,
            'driver_reported_io_latency_ms':latency,'absolute_roundtrip_measured':False}

def impulse_preview(trace):
    f=trace.f
    if len(f)<16 or not np.isfinite(trace.fs) or trace.fs<=0:
        return np.array([]),np.array([])
    n=2*(len(f)-1)
    if not np.allclose(f,np.fft.rfftfreq(n,1/trace.fs),rtol=1e-5,atol=1e-5):
        return np.array([]),np.array([])
    valid=(f>=20)&(f<=min(20000,trace.fs*.45))&analysis_bins(trace,phase=True,min_coherence=.6)
    if valid.sum()<max(16,.10*np.count_nonzero((f>=20)&(f<=min(20000,trace.fs*.45)))):
        return np.array([]),np.array([])
    h=np.zeros(len(f),complex)
    h[valid]=10**(np.clip(trace.mag[valid],-120,60)/20)*np.exp(1j*np.deg2rad(trace.phase[valid]))
    y=np.fft.fftshift(np.fft.irfft(h,n=n)); t=(np.arange(n)-n//2)*1000/trace.fs
    peak=np.max(abs(y))
    if not np.isfinite(peak) or peak<=1e-12: return np.array([]),np.array([])
    keep=abs(t)<=50
    return t[keep],100*y[keep]/peak
