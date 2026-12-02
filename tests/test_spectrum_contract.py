"""Energy and frequency-grid contracts; no sound card required."""
import unittest

import numpy as np

from smart_autophase.core.spectrum_processing import rms_bin_power, spectrum_history_row, spectrum_values


def fft_levels(x, fs):
    window = np.hanning(len(x))
    amplitude = 2*abs(np.fft.rfft(x*window))/window.sum()
    amplitude[[0, -1]] /= 2
    return np.fft.rfftfreq(len(x), 1/fs), 20*np.log10(np.maximum(amplitude, 1e-9))


class SpectrumContractTests(unittest.TestCase):
    def test_multitone_rms_matches_known_energy_at_supported_rates(self):
        for fs in (44100, 48000, 96000):
            with self.subTest(fs=fs):
                time = np.arange(fs)/fs
                x = .2*np.sin(2*np.pi*1000*time)+.1*np.sin(2*np.pi*4000*time)
                f, levels = fft_levels(x, fs)
                measured = float(rms_bin_power(f, levels, fs).sum())
                self.assertLess(abs(10*np.log10(measured/.025)), .1)
                for bands in (1, 3, 6, 12, 24):
                    centers, values = spectrum_values(f, levels, fs, bands)
                    self.assertTrue(np.all(np.diff(centers)>0))
                    power = np.nansum(10**(values/10))
                    self.assertLess(abs(10*np.log10(power/.025)), .1)

    def test_nyquist_energy_is_not_halved(self):
        n, fs = 4096, 48000
        f, levels = fft_levels(.2*(-1.)**np.arange(n), fs)
        self.assertAlmostEqual(float(rms_bin_power(f, levels, fs).sum()), .04, places=7)

    def test_nonuniform_grid_is_rejected_and_empty_bands_stay_missing(self):
        f, levels = fft_levels(np.zeros(4096), 48000)
        invalid = f.copy()
        invalid[10] += .5
        with self.assertRaisesRegex(ValueError, 'uniform FFT'):
            rms_bin_power(invalid, levels, 48000)
        _, values = spectrum_values(f, levels, 48000, 24)
        self.assertTrue(np.isnan(values).any())

    def test_history_interpolates_log_frequency_with_missing_outside_range(self):
        f, levels = fft_levels(np.zeros(4096), 48000)
        ff, db = spectrum_values(f, levels, 48000)
        grid = np.log10([1, ff[10], 100000])
        row = spectrum_history_row(f, levels, 48000, grid)
        self.assertTrue(np.isnan(row[[0, 2]]).all())
        self.assertAlmostEqual(row[1], db[10], places=10)


if __name__ == '__main__':
    unittest.main()
