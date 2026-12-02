"""Bounded input contracts; these checks do not change valid DSP math."""
import math
import numbers
from typing import cast
import numpy as np
from smart_autophase.core.errors import AppError


def sample_rate(fs):
    if isinstance(fs, bool) or not isinstance(fs, numbers.Real):
        raise AppError('INVALID_INPUT', 'sample_rate must be an integer in 8000..384000 Hz')
    value=cast(float,fs)
    if not math.isfinite(value) or int(value) != value or not 8000 <= value <= 384000:
        raise AppError('INVALID_INPUT', 'sample_rate must be an integer in 8000..384000 Hz')
    return int(value)


def acquisition(fs, n):
    sample_rate(fs)
    if isinstance(n, bool) or not isinstance(n, numbers.Integral):
        raise AppError('INVALID_INPUT', 'FFT must be a power of two in 64..262144')
    size=cast(int,n)
    if not 64 <= size <= 262144 or size & (size-1):
        raise AppError('INVALID_INPUT', 'FFT must be a power of two in 64..262144')


def analysis_range(lo, hi, fs, target=0):
    sample_rate(fs)
    if not all(isinstance(v, numbers.Real) and math.isfinite(v) for v in (lo, hi, target)) or not 20 <= lo < hi <= fs*.5 or not -40 <= target <= 40:
        raise AppError('INVALID_INPUT', 'Invalid frequency range or target (-40..40 dB)')


def audio_block(data):
    if data.ndim != 2 or data.shape[1] != 2 or len(data) > 1048576 or not np.isfinite(data).all():
        raise AppError('INVALID_INPUT', 'Expected two synchronized input channels with finite bounded samples')


def trace_data(trace):
    fs = sample_rate(trace.fs)
    if not isinstance(trace.delay_samples, numbers.Real) or not math.isfinite(trace.delay_samples) or abs(trace.delay_samples) > fs/2:
        raise AppError('FILE_INVALID', 'Invalid delay metadata')
    arrays = [np.asarray(getattr(trace, key)) for key in ('f', 'mag', 'phase', 'coh', 'rta')]
    f, mag, phase, coh, rta = arrays
    if f.ndim != 1 or not 2 <= len(f) <= 100000 or any(a.shape != f.shape for a in arrays) or not np.isfinite(f).all() or f[0] < 0 or f[-1] > fs/2 or not np.all(np.diff(f)>0):
        raise AppError('FILE_INVALID', 'Invalid trace arrays')
    if not np.all(np.isfinite(coh)&(coh>=0)&(coh<=1)) or any(np.isinf(a).any() for a in (mag, phase, rta)):
        raise AppError('FILE_INVALID', 'Invalid trace arrays: coherence or infinite values')
    if not isinstance(trace.synthetic, (bool, np.bool_)) or not isinstance(trace.source_known, (bool, np.bool_)):
        raise AppError('FILE_INVALID', 'Invalid source metadata')
    if any(not isinstance(value,str) or len(value)>256 for value in (trace.name,trace.color,trace.role)):
        raise AppError('FILE_INVALID','Invalid trace text metadata')
    for key in ('coh_raw','n_eff','snr_db'):
        value=getattr(trace,key)
        if value is not None and (value.shape!=f.shape or not np.isfinite(value).all()): raise AppError('FILE_INVALID','Invalid spectral statistics')
    if trace.coh_raw is not None and np.any((trace.coh_raw<0)|(trace.coh_raw>1)): raise AppError('FILE_INVALID','Invalid raw coherence')
    if trace.n_eff is not None and np.any(trace.n_eff<.999999): raise AppError('FILE_INVALID','Invalid effective averages')
    if not isinstance(trace.calibration,str) or len(trace.calibration)>256 or type(trace.positions) is not int or not 1<=trace.positions<=32: raise AppError('FILE_INVALID','Invalid calibration or position metadata')
