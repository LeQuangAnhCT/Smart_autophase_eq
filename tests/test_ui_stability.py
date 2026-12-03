"""Offscreen UI test; never open physical audio devices."""
import os, unittest
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
os.environ.pop('SD_ENABLE_ASIO',None)
from unittest.mock import patch
from PySide6.QtWidgets import QApplication, QMessageBox
from smart_autophase.ui.window import Window

class WindowStabilityTests(unittest.TestCase):
    def close_window(self,w):
        # Explicitly accept the stage-2 unsaved/running exit confirmation.
        with patch.object(QMessageBox,'question',return_value=QMessageBox.StandardButton.Yes):
            w.close()
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])
    def test_repeated_run_stop_cooldown(self):
        with patch.object(Window,'refresh'):
            w=Window()
        try:
            w.auto_review.setChecked(False)
            for _ in range(3):
                w.start(True)
                e=w.engine
                self.assertIsNotNone(e)
                w.start(True)
                self.assertIs(w.engine,e)
                w.stop()
                self.assertIsNone(w.engine)
                self.assertFalse(w.run_btn.isEnabled())
                w.start(True)
                self.assertIsNone(w.engine)
                w.stop()
                w.restart_after=0
                w.sync_audio_buttons()
                self.assertTrue(w.run_btn.isEnabled())
            w.set_view('all'); w.set_view('rta'); w.set_view('tf')
        finally:
            self.close_window(w)

    def test_control_strip(self):
        with patch.object(Window,'refresh'):
            w=Window()
        try:
            self.assertTrue(w.settings.isHidden())
            self.assertEqual(w.average.currentText(),'6')
            w.set_view('impulse')
            self.assertEqual(w.visible_plots,())
            self.assertTrue(w.impulse_mode.isChecked())
            w.set_view('tf')
            self.assertTrue(w.real_mode.isChecked())
            w.start(True)
            self.assertEqual(w.engine.dsp.average_depth,6)
            w.hold_btn.setChecked(True)
            self.assertTrue(w.held)
            self.assertFalse(w.track_btn.isEnabled())
            self.assertEqual(w.engine.noise_gain,0)
            w.hold_btn.setChecked(False)
            self.assertFalse(w.held)
            w.update_meters((-20,-10))
            self.assertEqual(w.rms_value.text(),'-10.0')
            w.meter_source.setCurrentText('REF')
            w.update_meters((-20,-10))
            self.assertEqual(w.rms_value.text(),'-20.0')
        finally:
            self.close_window(w)

    def test_depth_five_animates_live_fft_and_auxiliary_curves(self):
        from types import SimpleNamespace
        import numpy as np
        from smart_autophase.core.dsp import Trace
        with patch.object(Window,'refresh'):
            w = Window()
        try:
            w.average.setCurrentText('5')
            self.assertEqual(w.average.currentText(), '5')
            w.start(True)
            self.assertEqual(w.engine.dsp.average_depth, 5)
            fs, n = w.engine.fs, w.engine.dsp.n
            f = np.fft.rfftfreq(n, 1 / fs)
            zeros = np.zeros_like(f)
            traces = [
                Trace(f, zeros, zeros, np.full_like(f, .8), zeros, fs, 0),
                Trace(f, zeros + 6, zeros + 30, np.full_like(f, .9), zeros, fs, 0),
            ]
            for now, trace in zip((1., 2.), traces):
                w.live = trace
                with patch('smart_autophase.ui.window.time', SimpleNamespace(monotonic=lambda: now)):
                    w.redraw(live_only=True)
            transition = w.render_transition
            for key in (('live','mag'), ('live','phase'), 'coherence-overlay', 'impulse-preview'):
                entry = transition.entries[key]
                duration = entry[-1]
                self.assertGreater(duration, w.engine.dsp.hop / fs)
                start = transition.value(entry, 2.)
                end = transition.value(entry, 2. + duration)
                mid = transition.value(entry, 2. + duration / 2)
                changed = np.isfinite(start) & np.isfinite(end) & (abs(start - end) > 1e-5)
                self.assertTrue(changed.any(), key)
                np.testing.assert_allclose(mid[changed], (start[changed] + end[changed]) / 2)
        finally:
            self.close_window(w)

    def test_spectrograph_and_rms_mode(self):
        from unittest.mock import patch
        with patch.object(Window,'refresh'):
            w=Window()
        try:
            self.assertEqual((w.ref.value(),w.mic.value()),(2,1))
            self.assertEqual(w.rta_bands.currentData(),3)
            w.set_view('rta')
            w.open_spectrograph()
            self.assertEqual(w.spectro_data.shape,(120,384))
            w.update_spectrograph(100.)
            w.update_spectrograph(100.5)
            w.clear_spectrograph()
            self.assertIsNone(w.spectro_last_slot)
            w.spectro.hide()
        finally:self.close_window(w)

    def test_coherence_overlay_scale_stays_separate_from_magnitude_zoom(self):
        with patch.object(Window, 'refresh'):
            w = Window()
        try:
            w.show()
            self.app.processEvents()
            view = w.coh_view
            region = view.sceneBoundingRect()
            mapped_zero = view.mapViewToScene(view.viewRect().center())
            self.assertAlmostEqual(mapped_zero.y(), region.center().y(), delta=1)
            self.assertEqual(view.viewRange()[1], [-100, 100])
            w.zoom_db(.8)
            self.assertEqual(view.viewRange()[1], [-100, 100])
        finally:
            self.close_window(w)

    def test_live_display_uses_raw_coherence_after_warmup(self):
        from types import SimpleNamespace
        import numpy as np
        from smart_autophase.core.dsp import Trace
        from smart_autophase.core.measurement_quality import analysis_bins
        with patch.object(Window, 'refresh'):
            w = Window()
        try:
            f = np.fft.rfftfreq(32768, 1 / 48000)
            zeros = np.zeros_like(f)
            missing = (f >= 2100) & (f <= 2900)
            raw = np.where(missing, 0., .08)
            t = Trace(f, zeros, zeros, zeros, zeros, 48000, 0, coh_raw=raw, snr_db=zeros-60)
            w.live = t
            engine = SimpleNamespace(frames=3, input_epoch=0)
            with patch.object(w, 'engine', engine):
                w.redraw()
                _, mag = w.curves['live', 'mag'].getOriginalDataset()
                self.assertTrue(np.isnan(mag).all())
                engine.frames = 12
                w.redraw()
            for kind in ('mag', 'phase'):
                plotted_f, values = w.curves['live', kind].getOriginalDataset()
                weak = (plotted_f >= 1000) & (plotted_f <= 1800)
                gap = (plotted_f >= 2200) & (plotted_f <= 2800)
                self.assertTrue(np.isfinite(values[weak]).all())
                self.assertTrue(np.isnan(values[gap]).all())
            grid, displayed = w.coh_overlay.getOriginalDataset()
            self.assertAlmostEqual(np.interp(np.log10(1500), grid, displayed), 8.)
            self.assertFalse(analysis_bins(t).any())
        finally:
            self.close_window(w)

    def test_generator_animates_at_old_cadence_with_underrun_backoff(self):
        from types import SimpleNamespace
        with patch.object(Window, 'refresh'):
            w = Window()
        try:
            engine = SimpleNamespace(noise_gain=.2, output_gaps=0, input_epoch=0, latest_epoch=0, latest=None)
            w.audio_state = 'starting'
            w.audio_state = 'running'
            with patch.object(w, 'engine', engine):
                intervals = []
                for now, gaps in ((1., 0), (2., 1), (6.99, 1), (7.01, 1)):
                    engine.output_gaps = gaps
                    with patch('smart_autophase.ui.window.time', SimpleNamespace(monotonic=lambda: now)):
                        w.render_live_frame()
                    intervals.append(w.render_timer.interval())
                self.assertEqual(intervals, [16, 34, 34, 16])
        finally:
            w.audio_state = 'stopping'
            w.audio_state = 'idle'
            self.close_window(w)

    def test_frequency_view_only_zooms_in_and_keeps_layout_locked(self):
        from PySide6.QtCore import QPoint, QPointF, Qt
        from PySide6.QtGui import QWheelEvent
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QSplitter
        from smart_autophase.ui.window import FREQUENCY_VIEW, TF_PLOTS
        with patch.object(Window, 'refresh'):
            w = Window()
        try:
            w.show()
            self.app.processEvents()
            for splitter in w.findChildren(QSplitter):
                for i in range(1, splitter.count()):
                    self.assertFalse(splitter.handle(i).isEnabled())
            sizes = w.graph_split.sizes()
            views = [w.plots[k].getViewBox() for k in TF_PLOTS] + [w.coh_view]

            def scroll(plot, delta):
                viewport = plot.viewport()
                point = plot.mapFromScene(plot.getViewBox().sceneBoundingRect().center())
                event = QWheelEvent(QPointF(point), QPointF(viewport.mapToGlobal(point)),
                                    QPoint(), QPoint(0, delta), Qt.MouseButton.NoButton,
                                    Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False)
                self.app.sendEvent(viewport, event)

            for view in views:
                self.assertEqual(view.viewRange()[0], list(FREQUENCY_VIEW))
            for kind in ('phase', 'mag'):
                before = views[0].viewRange()[0]
                scroll(w.plots[kind], 120)
                zoomed = views[0].viewRange()[0]
                self.assertGreater(zoomed[0], before[0])
                self.assertLess(zoomed[1], before[1])
                scroll(w.plots[kind], -120)
                for view in views:
                    self.assertEqual(view.viewRange()[0], zoomed)

            phase = w.plots['phase']
            viewport = phase.viewport()
            point = phase.mapFromScene(phase.getViewBox().sceneBoundingRect().center())
            QTest.mousePress(viewport, Qt.MouseButton.LeftButton, pos=point)
            QTest.mouseMove(viewport, point + QPoint(80, 10))
            QTest.mouseRelease(viewport, Qt.MouseButton.LeftButton, pos=point + QPoint(80, 10))
            self.assertEqual(views[0].viewRange()[0], zoomed)
            self.assertEqual(w.graph_split.sizes(), sizes)
            phase.setXRange(-10, 10, padding=0)
            for view in views:
                low, high = view.viewRange()[0]
                self.assertAlmostEqual(low, FREQUENCY_VIEW[0])
                self.assertAlmostEqual(high, FREQUENCY_VIEW[1])
            scroll(phase, 120)
            w.reset_zoom()
            for view in views:
                self.assertEqual(view.viewRange()[0], list(FREQUENCY_VIEW))
        finally:
            self.close_window(w)

    def test_live_coherence_jitter_keeps_trusted_line_without_filling_missing_bins(self):
        from types import SimpleNamespace
        import numpy as np
        from smart_autophase.core.dsp import Trace
        with patch.object(Window, 'refresh'):
            w = Window()
        try:
            w.start(True)
            w.smoothing['mag'].setCurrentIndex(w.smoothing['mag'].findData(0))
            w.plot_coherence.setValue(60)
            w.clarity.setValue(100)
            fs, n = w.engine.fs, w.engine.dsp.n
            f = np.fft.rfftfreq(n, 1 / fs)
            zeros = np.zeros_like(f)
            band = (f >= 2000) & (f <= 3000)
            for now, coherence in ((1., .64), (1.25, .58), (1.5, 0.)):
                confidence = np.where(band, coherence, .8)
                w.live = Trace(f, zeros, zeros, confidence, zeros, fs, 0)
                with patch('smart_autophase.ui.window.time', SimpleNamespace(monotonic=lambda: now)):
                    w.redraw(live_only=True)
                key = ('live', 'mag')
                entry = w.render_transition.entries[key]
                values = w.render_transition.value(entry, now + 2.)
                in_band = (entry[1] >= 2000) & (entry[1] <= 3000)
                self.assertTrue(in_band.any())
                self.assertEqual(np.isfinite(values[in_band]).all(), coherence > 0)
                if coherence == 0:
                    dim = w.render_transition.entries[('live', 'mag', 'dim')]
                    self.assertTrue(np.isnan(w.render_transition.value(dim, now + 2.)[in_band]).all())
        finally:
            self.close_window(w)

    def test_coherence_overlay_keeps_narrow_dip_and_cursor_reads_drawn_value(self):
        import numpy as np
        from PySide6.QtCore import QPointF
        from smart_autophase.core.dsp import Trace
        with patch.object(Window, 'refresh'):
            w = Window()
        try:
            w.show()
            self.app.processEvents()
            f = np.fft.rfftfreq(32768, 1 / 48000)
            coherence = np.where(abs(f - 8000) < 85, .45, .9)
            zeros = np.zeros_like(f)
            w.live = Trace(f, zeros, zeros, coherence, zeros, 48000, 0)
            w.redraw()
            x = np.log10(8000)
            grid, plotted = w.coh_overlay.getOriginalDataset()
            self.assertAlmostEqual(np.interp(x, grid, plotted), 45)
            # During a display transition the curve can differ from its latest source frame.
            w.coh_overlay.setData(grid, plotted + 10)
            view = w.plots['mag'].getViewBox()
            w.read_cursor('mag', view.mapViewToScene(QPointF(x, 0)))
            self.assertTrue(w.cursor.text().endswith('55 %'), w.cursor.text())
        finally:
            self.close_window(w)

    def test_trace_color_persists_and_cursor_guides_follow_selected_measurement(self):
        import numpy as np
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from PySide6.QtCore import QPointF
        from PySide6.QtGui import QColor
        from PySide6.QtWidgets import QColorDialog
        from smart_autophase.core.dsp import Trace
        from smart_autophase.ui.window import LIVE_TRACE_COLOR
        from smart_autophase.core import storage
        with patch.object(Window, 'refresh'):
            w = Window()
        try:
            w.show()
            self.app.processEvents()
            f = np.fft.rfftfreq(8192, 1 / 48000)
            zeros = np.zeros_like(f)
            w.live = Trace(f, zeros, zeros, zeros + .9, zeros, 48000, 0)
            w.add_trace(Trace(f, zeros - 3, zeros + 20, zeros + .8, zeros, 48000, 0, name='Saved'))
            w.list.setCurrentRow(0)

            live_pen = w.curves[('live', 'mag')].opts['pen']
            self.assertEqual(live_pen.color().name(), LIVE_TRACE_COLOR)
            self.assertEqual(live_pen.widthF(), 2)
            with patch.object(QColorDialog, 'getColor', return_value=QColor('#c586f7')):
                w.choose_trace_color()
            self.assertEqual(w.curves[('t0', 'mag')].opts['pen'].color().name(), '#c586f7')
            self.assertEqual(w.list.item(0).foreground().color().name(), '#c586f7')
            with TemporaryDirectory() as tmp:
                path = Path(tmp) / 'session.npz'
                storage.save(path, w.traces)
                self.assertEqual(storage.load(path)[0].color, '#c586f7')

            view = w.plots['mag'].getViewBox()
            w.read_cursor('mag', view.mapViewToScene(QPointF(3, -3)))
            self.assertIn('1,000.0 Hz', w.cursor.text())
            self.assertIn('-3.00 dB', w.cursor.text())
            self.assertIn('+20.0 °', w.cursor.text())
            self.assertIn('80 %', w.cursor.text())
            vx, hy = w.cursor_guides['mag']
            self.assertTrue(vx.isVisible() and hy.isVisible())
            self.assertAlmostEqual(vx.value(), 3)
            self.assertAlmostEqual(hy.value(), -3)
            self.assertTrue(w.cursor_guides['phase'][0].isVisible())
            self.assertFalse(w.cursor_guides['phase'][1].isVisible())
            w.hide_plot_cursor()
            self.assertFalse(vx.isVisible() or hy.isVisible())
        finally:
            self.close_window(w)


    def test_clarity_slider(self):
        import numpy as np
        from smart_autophase.core.dsp import Trace
        with patch.object(Window,'refresh'):
            w=Window()
        try:
            self.assertEqual(w.plot_coherence.value(), 0)
            self.assertEqual(w.clarity.value(), 0)
            self.assertEqual(w.clarity_label.text(), '0%')
            self.assertEqual(w.smoothing['phase'].currentData(), 6)
            f=np.array([50.,100.,200.,400.,800.])
            y=np.array([1.,2.,3.,4.,5.]); c=np.array([.9,.3,.3,.9,0.])
            t=Trace(f,y.copy(),y.copy(),c,np.zeros(5),48000,0)
            w.add_trace(t)
            for k in ('phase','mag'): w.smoothing[k].setCurrentIndex(0)
            w.clarity.setValue(0)
            self.assertNotIn(('t0','phase','dim'),w.curves)
            _, bright = w.curves[('t0', 'mag')].getOriginalDataset()
            self.assertEqual(bright[1], 2.)
            self.assertTrue(np.isnan(bright[-1]))
            w.plot_coherence.setValue(60)
            w.clarity.setValue(100)
            self.assertEqual(w.clarity_label.text(),'100%')
            for k in ('phase','mag'):
                _,dim=w.curves[('t0',k,'dim')].getOriginalDataset()
                self.assertEqual(dim[1],2.)
                self.assertTrue(np.isnan(dim[-1]))
            np.testing.assert_array_equal(t.phase,y)
        finally:self.close_window(w)
