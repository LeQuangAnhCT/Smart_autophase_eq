import unittest
import numpy as np
from smart_autophase.core.dsp import Analyzer, Trace
from smart_autophase.core.errors import AppError
from smart_autophase.core.validation import acquisition, analysis_range, audio_block, trace_data


class ValidationTests(unittest.TestCase):
    def test_acquisition_rejects_nonfinite_unbounded_and_invalid_fft(self):
        for fs, n in ((0, 4096), (float('nan'), 4096), (48000, 0), (48000, 4000),
                      (48000, 2**24), (48000.5, 4096), (True, 4096)):
            with self.subTest(fs=fs, n=n), self.assertRaises(AppError):
                acquisition(fs, n)
        acquisition(12345, 4096)  # Device still decides unusual-but-bounded rates.

    def test_frequency_target_and_audio_buffer_boundaries(self):
        for lo, hi, target in ((10, 100, 0), (100, 50, 0), (20, 30000, 0),
                               (20, 1000, float('nan')), (20, 1000, 41)):
            with self.assertRaises(AppError):
                analysis_range(lo, hi, 48000, target)
        for data in (np.zeros(4), np.zeros((4, 3)), np.full((4, 2), np.nan)):
            with self.assertRaises(AppError):
                audio_block(data)

    def test_public_analyzer_validates_before_allocating_and_processing(self):
        with self.assertRaises(AppError):
            Analyzer(48000, 2**24)
        with self.assertRaises(AppError):
            Analyzer(48000, 4096).push(np.full((128, 2), np.nan))

    def test_trace_provenance_survives_clone_and_metadata_is_checked(self):
        f = np.arange(16, dtype=float)*100
        trace = Trace(f, f*0, f*0, f*0+.9, f*0-60, 48000, 0)
        trace.source_known = False
        self.assertFalse(trace.clone('copy', '#fff').source_known)
        trace_data(trace)
        trace.coh[0] = 2
        with self.assertRaises(AppError):
            trace_data(trace)
