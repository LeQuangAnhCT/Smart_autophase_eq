"""Low coherence stays visible without becoming reliable analysis input."""

import unittest

import numpy as np

from smart_autophase.advisor import analysis as advisor
from smart_autophase.advisor import auto_cross
from smart_autophase.core.diagnostics import impulse_preview
from smart_autophase.core.display_processing import split_confidence
from smart_autophase.core.dsp import Analyzer, Trace, align_pair, eq_curve, propose_eq


def pink_room_measurement():
    fs = 48000
    length = fs * 12
    rng = np.random.default_rng(304)
    bins = np.fft.rfftfreq(length, 1 / fs)
    spectrum = np.fft.rfft(rng.standard_normal(length))
    band = (bins >= 20) & (bins <= 20000)
    spectrum[~band] = 0
    spectrum[band] /= np.sqrt(bins[band])
    reference = np.fft.irfft(spectrum, n=length)
    reference *= .03 / np.std(reference)
    microphone = np.zeros_like(reference)
    for delay, gain in ((480, 1.), (790, .61), (1280, -.48), (2230, .3)):
        microphone[delay:] += gain * reference[:-delay]
    noise = rng.standard_normal(length)
    noise *= np.std(microphone) / (10**(.3) * np.std(noise))
    microphone += noise
    analyzer = Analyzer(fs, 32768)
    analyzer.average_depth = 6
    analyzer.set_delay(480)
    trace = analyzer.push(np.column_stack((reference, microphone)))
    return analyzer, trace


class PinkRoomDisplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.analyzer, cls.trace = pink_room_measurement()

    def test_positive_coherence_preserves_numeric_magnitude_and_phase(self):
        trace = self.trace
        positive = trace.coh > 0
        low = positive & (trace.coh < 2/3) & (trace.f >= 100) & (trace.f <= 16000)
        self.assertGreater(np.count_nonzero(low), 100)
        self.assertTrue(np.isfinite(trace.mag[positive]).all())
        self.assertTrue(np.isfinite(trace.phase[positive]).all())
        for statistics in (trace.coh_raw, trace.n_eff, trace.snr_db):
            self.assertEqual(statistics.shape, trace.f.shape)
            self.assertTrue(np.isfinite(statistics).all())

    def test_lower_threshold_and_clarity_reveal_more_bins(self):
        trace = self.trace
        band = (trace.f >= 100) & (trace.f <= 16000)
        confidence = trace.coh[band]
        for curve in (trace.mag[band], trace.phase[band]):
            strong, _ = split_confidence(curve, confidence, .6, 0)
            low_threshold, _ = split_confidence(curve, confidence, .01, 0)
            self.assertGreater(np.isfinite(low_threshold).sum(), np.isfinite(strong).sum())
            counts = []
            for clarity in (0, 25, 50, 75, 100):
                same_strong, dim = split_confidence(curve, confidence, .6, clarity)
                np.testing.assert_array_equal(same_strong, strong)
                counts.append(int(np.count_nonzero(np.isfinite(dim) & (confidence < .6))))
            self.assertEqual(counts, sorted(counts))
            self.assertEqual(counts[0], 0)
            self.assertGreater(counts[-1], 100)

    def test_room_delay_still_uses_raw_input_history(self):
        lag, quality = self.analyzer.find_delay()
        self.assertAlmostEqual(lag, 480, delta=2)
        self.assertGreater(quality, .4)


class AnalysisIsolationTests(unittest.TestCase):
    def pair(self, delay=0):
        fs = 48000
        f = np.fft.rfftfreq(32768, 1/fs)
        magnitude, phase = eq_curve(f, fs, [
            {'frequency': 900, 'gain': 5, 'q': 1, 'type': 'PEQ'}])
        coherence = np.full_like(f, .96)
        weak = ((f >= 430) & (f <= 440)) | ((f >= 850) & (f <= 885)) | ((f >= 2150) & (f <= 2200))
        coherence[weak] = .64
        trace = Trace(f, magnitude, phase, coherence, magnitude-35, fs, delay,
                      snr_db=10*np.log10(coherence/(1-coherence)))
        masked = trace.clone('Legacy missing bins', '#ffffff')
        masked.mag[weak] = np.nan
        masked.phase[weak] = np.nan
        trace.mag[weak] = 24
        trace.phase[weak] = -173
        return trace, masked

    def test_eq_fit_and_advisor_ignore_new_finite_weak_bins(self):
        measured, masked = self.pair()
        kwargs = dict(lo=100, hi=6000, max_filters=2)
        expected = propose_eq(masked, **kwargs)
        self.assertTrue(expected)
        self.assertEqual(propose_eq(measured, **kwargs), expected)
        args = (100, 6000, 0, 'Outdoor / open air')
        actual_report = advisor.trace_report(measured, *args)
        old_report = advisor.trace_report(masked, *args)
        for key in ('filters', 'regions', 'status', 'usable_bands_hz'):
            self.assertEqual(actual_report[key], old_report[key])

    def test_alignment_and_crossover_ignore_new_finite_weak_bins(self):
        a, masked_a = self.pair()
        b, masked_b = self.pair(48)
        b.phase[np.isfinite(masked_b.phase)] += 12
        masked_b.phase[np.isfinite(masked_b.phase)] += 12
        args = (350, 2600)
        self.assertEqual(align_pair(a, b, *args), align_pair(masked_a, masked_b, *args))
        report1 = advisor.pair_report(a, b, *args, 'Outdoor / open air', True)
        report2 = advisor.pair_report(masked_a, masked_b, *args, 'Outdoor / open air', True)
        for key in ('status', 'regions', 'focus_hz', 'delay_a_ms', 'delay_b_ms', 'invert_b'):
            self.assertEqual(report1.get(key), report2.get(key))
        self.assertEqual(auto_cross.crossover(a, a, *args),
                         auto_cross.crossover(masked_a, masked_a, *args))

    def test_impulse_and_ai_points_keep_old_analysis_support(self):
        measured, masked = self.pair()
        t, impulse = impulse_preview(measured)
        old_t, old_impulse = impulse_preview(masked)
        self.assertGreater(len(t), 0)
        np.testing.assert_array_equal(t, old_t)
        np.testing.assert_allclose(impulse, old_impulse, atol=1e-12)
        self.assertEqual(advisor.api_points(measured, 100, 6000)['points'],
                         advisor.api_points(masked, 100, 6000)['points'])
