import numpy as np
from PySide6 import QtGui

from smart_autophase.core.dsp import Analyzer, Trace
from ui_test_support import OffscreenCase


class DisplayPerformanceTests(OffscreenCase):
    def test_zoom_preserves_masked_gap_and_original_frequency_grid(self):
        f = np.geomspace(20, 20000, 4096)
        mag = np.full(len(f), -6.)
        mag[(f >= 950) & (f <= 1050)] = np.nan
        trace = Trace(f, mag, np.zeros_like(f), np.ones_like(f), mag.copy(), 48000, 0)
        window = self.w
        window.smoothing['mag'].setCurrentIndex(0)
        window.add_trace(trace)
        plot = window.plots['mag']
        plot.setXRange(np.log10(400), np.log10(2500), padding=0)
        window.render(QtGui.QImage(window.size(), QtGui.QImage.Format.Format_RGB32))
        curve = window.curves['t0', 'mag']
        x, displayed = curve.getData()
        self.assertLess(len(x), len(f))
        np.testing.assert_array_equal(np.isnan(displayed), (x >= np.log10(950)) & (x <= np.log10(1050)))
        original_f, original_mag = curve.getOriginalDataset()
        np.testing.assert_array_equal(original_f, f)
        np.testing.assert_array_equal(original_mag, mag)

    def test_new_fft_frames_do_not_modify_previously_published_arrays(self):
        analyzer = Analyzer(48000, 4096)
        analyzer.set_delay(.375)
        rng = np.random.default_rng(30)
        trace = analyzer.push(rng.normal(0, .04, (16384, 2)))
        snapshot = trace.clone('Snapshot', '#777777')
        analyzer.push(rng.normal(0, .06, (16384, 2)))
        for key in ('mag', 'phase', 'coh', 'rta', 'n_eff', 'coh_raw', 'snr_db'):
            np.testing.assert_array_equal(getattr(trace, key), getattr(snapshot, key))
