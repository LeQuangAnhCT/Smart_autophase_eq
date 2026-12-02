"""Characterization of public DSP behavior before accuracy changes (stage 1)."""
import unittest

import numpy as np
from scipy import signal

from smart_autophase.core.dsp import Analyzer, Trace, eq_curve, estimate_delay, peq_response, propose_eq


class DSPContractTests(unittest.TestCase):
    def test_known_one_pole_response_below_point_one_db(self):
        # Closed-form one-pole response is independent of Analyzer's H1 code.
        for fs in (44100, 48000, 96000):
            with self.subTest(fs=fs):
                x = np.random.default_rng(44).normal(0, .05, fs*3)
                pole = .8
                y = signal.lfilter([1-pole], [1, -pole], x)
                trace = Analyzer(fs, 8192).push(np.column_stack((x, y)))
                expected = (1-pole)/(1-pole*np.exp(-2j*np.pi*trace.f/fs))
                good = (trace.f>=100)&(trace.f<=min(16000, fs*.4))
                self.assertLess(np.max(abs(trace.mag[good]-20*np.log10(abs(expected[good])))), .1)
                error = np.angle(np.exp(1j*(np.deg2rad(trace.phase[good])-np.angle(expected[good]))), deg=True)
                self.assertLess(np.max(abs(error)), .25)

    def test_gain_phase_and_signed_compensation(self):
        for fs in (44100, 48000, 96000):
            for lag, gain in ((137, .65), (-137, -.65), (0, 2.0)):
                with self.subTest(fs=fs, lag=lag, gain=gain):
                    x = np.random.default_rng(123).normal(0, .05, fs * 2)
                    y = gain * np.roll(x, lag)
                    analyzer = Analyzer(fs, 4096)
                    analyzer.set_delay(lag)
                    trace = analyzer.push(np.column_stack((x, y)))
                    good = (trace.f >= 100) & (trace.f <= 16000)
                    self.assertLess(np.max(abs(trace.mag[good] - 20*np.log10(abs(gain)))), .1)
                    expected_phase = 180 if gain < 0 else 0
                    phase_error = np.angle(np.exp(1j*np.deg2rad(trace.phase[good]-expected_phase)), deg=True)
                    self.assertLess(np.max(abs(phase_error)), .01)
                    self.assertGreater(np.min(trace.coh[good]), .999)

    def test_coherence_is_hidden_until_four_frames(self):
        analyzer = Analyzer(48000, 4096)
        x = np.random.default_rng(10).normal(0, .05, (4096, 1))
        block = np.repeat(x, 2, axis=1)
        trace = analyzer.push(block)
        for _ in range(2):
            self.assertTrue(np.all(trace.coh == 0))
            trace = analyzer.push(block[:2048])
        self.assertTrue(np.all(trace.coh == 0))
        trace = analyzer.push(block[:2048])
        self.assertGreater(np.median(trace.coh), .999)

    def test_silent_either_channel_invalidates_tf_but_keeps_mic_spectrum(self):
        x = np.random.default_rng(5).normal(0, .05, 16384)
        for quiet_channel in (0, 1):
            with self.subTest(quiet_channel=quiet_channel):
                data = np.column_stack((x, x))
                data[:, quiet_channel] = 0
                trace = Analyzer(48000, 4096).push(data)
                self.assertTrue(np.isnan(trace.mag).all())
                self.assertTrue(np.isnan(trace.phase).all())
                self.assertTrue(np.all(trace.coh == 0))
                self.assertTrue(np.isfinite(trace.rta).all())

    def test_clone_is_independent_and_preserves_provenance(self):
        f = np.arange(16, dtype=float)
        original = Trace(f, f+1, f+2, f/16, f-80, 48000, -17,
                         'Original', '#ffffff', 'Sub', True)
        clone = original.clone('Copy', '#123456')
        self.assertEqual((clone.fs, clone.delay_samples, clone.role, clone.synthetic),
                         (48000, -17, 'Sub', True))
        for field in ('f', 'mag', 'phase', 'coh', 'rta'):
            expected = getattr(original, field).copy()
            getattr(clone, field)[:] = -999
            np.testing.assert_array_equal(getattr(original, field), expected)

    def test_reset_average_retains_history_and_clear_discards_it(self):
        analyzer = Analyzer(48000, 4096)
        block = np.random.default_rng(9).normal(0, .05, (16384, 2))
        analyzer.push(block)
        analyzer.set_delay(17)
        history = analyzer.history(100).copy()
        analyzer.reset_average()
        np.testing.assert_array_equal(analyzer.history(100), history)
        analyzer.clear()
        self.assertEqual(len(analyzer.history(100)), 0)
        self.assertEqual(analyzer.delay, 17)
        self.assertIsNone(analyzer.push(block[:4096]))

    def test_fractional_delay_limits_without_truncation(self):
        analyzer = Analyzer(48000, 4096)
        for value in (-24000, 24000, 12.75, -12.75):
            analyzer.set_delay(value)
            self.assertEqual(analyzer.delay, float(value))
        for value in (-24001, 24001):
            with self.assertRaisesRegex(ValueError, '500 ms'):
                analyzer.set_delay(value)

    def test_delay_estimator_rejects_short_quiet_and_unrelated_signals(self):
        with self.assertRaisesRegex(ValueError, '1 second'):
            estimate_delay(np.ones(100), np.ones(100), 48000)
        with self.assertRaisesRegex(ValueError, 'quiet'):
            estimate_delay(np.zeros(48000), np.zeros(48000), 48000)
        rng = np.random.default_rng(11)
        with self.assertRaisesRegex(ValueError, 'Unreliable delay'):
            estimate_delay(rng.normal(size=96000), rng.normal(size=96000), 48000)

    def test_integer_delay_accuracy_across_snr_and_sample_rates(self):
        for fs in (44100, 48000, 96000):
            for snr_db in (0, 10, 20, 30):
                for truth in (-137, 137):
                    with self.subTest(fs=fs, snr_db=snr_db, truth=truth):
                        rng = np.random.default_rng(82)
                        x = rng.normal(size=2*fs)
                        y = np.roll(x, truth)+rng.normal(0, 10**(-snr_db/20), len(x))
                        lag, quality = estimate_delay(x, y, fs)
                        self.assertAlmostEqual(lag, truth, delta=.05)
                        self.assertGreater(quality, .6)

    def test_fractional_input_has_subsample_accuracy(self):
        # Independent Fourier shift supplies fractional truth, not production DSP.
        fs, length = 48000, 96000
        rng = np.random.default_rng(321)
        x = rng.normal(size=length)
        bins = np.fft.rfftfreq(length)
        spectrum = np.fft.rfft(x)
        spectrum[bins > .4] = 0
        x = np.fft.irfft(spectrum, n=length)
        for truth in (-127.2, 127.2, 127.7):
            with self.subTest(truth=truth):
                y = np.fft.irfft(spectrum*np.exp(-2j*np.pi*bins*truth), n=length)
                lag, quality = estimate_delay(x, y, fs)
                self.assertIsInstance(lag, float)
                self.assertLess(abs(lag-truth), .05)
                self.assertGreater(quality, .8)

    def test_peq_center_gain_phase_and_empty_chain(self):
        for gain in (-6, 0, 6):
            response = peq_response(np.array([1000.]), 48000, 1000, gain, 2)
            self.assertAlmostEqual(float(20*np.log10(abs(response[0]))), gain, places=9)
            self.assertLess(abs(np.angle(response[0], deg=True)), 1e-8)
        f = np.geomspace(20, 20000, 100)
        mag, phase = eq_curve(f, 48000, [])
        np.testing.assert_array_equal(mag, np.zeros(100))
        np.testing.assert_array_equal(phase, np.zeros(100))

    def test_cut_only_does_not_boost_a_dip_or_flat_trace(self):
        f = np.fft.rfftfreq(8192, 1/48000)
        for level in (-12, 0):
            mag = np.full_like(f, level)
            trace = Trace(f, mag, np.zeros_like(f), np.ones_like(f), mag, 48000, 0)
            self.assertEqual(propose_eq(trace, 80, 12000, 0), [])
        trace.coh[:] = .3
        with self.assertRaisesRegex(ValueError, 'coherent'):
            propose_eq(trace, 80, 12000, 0)

    def test_coherence_matches_snr_with_corrected_bias_and_reduced_variance(self):
        # Population MSC for MIC=REF+independent noise: SNR/(1+SNR).
        # Bounds characterize the existing positive finite-average bias;
        # they are not an assertion that this estimator is unbiased.
        variances = {}
        for depth in (4, 8, 32):
            for snr_db in (0, 10, 20, 30):
                rng = np.random.default_rng(2026)
                analyzer = Analyzer(48000, 1024)
                analyzer.average_depth = depth
                samples = []
                for frame in range(256):
                    x = rng.normal(0, .05, 512)
                    noise = rng.normal(0, .05*10**(-snr_db/20), 512)
                    trace = analyzer.push(np.column_stack((x, x+noise)))
                    if frame >= 128:
                        samples.append(np.mean(trace.coh[(trace.f>=1000)&(trace.f<=18000)]))
                measured = float(np.mean(samples))
                snr = 10**(snr_db/10)
                bias = measured-snr/(1+snr)
                with self.subTest(depth=depth, snr_db=snr_db):
                    self.assertLess(abs(bias), .025)
                    self.assertTrue(0 <= measured <= 1)
                variances[depth, snr_db] = np.var(samples)
        self.assertGreater(variances[4, 0], variances[32, 0])


if __name__ == '__main__':
    unittest.main()
