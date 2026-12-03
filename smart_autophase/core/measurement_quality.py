"""Analysis support, independent from the operator's display settings."""

from typing import TYPE_CHECKING

import numpy as np

if TYPE_CHECKING:
    from smart_autophase.core.dsp import Trace

MIN_ANALYSIS_SNR_DB = float(10 * np.log10(2))


def analysis_bins(trace: 'Trace', *, phase: bool = False, min_coherence: float = 0.) -> np.ndarray:
    """Retain the original SNR floor when the estimator supplied statistics.

    Older files and synthetic traces can lack SNR metadata. Their stored
    gaps and each caller's existing coherence thresholds still apply.
    """
    valid = np.isfinite(trace.mag) & np.isfinite(trace.coh) & (trace.coh >= min_coherence)
    if phase:
        valid &= np.isfinite(trace.phase)
    if trace.snr_db is not None:
        valid &= (trace.coh > 0) & (trace.snr_db >= MIN_ANALYSIS_SNR_DB)
    return valid
