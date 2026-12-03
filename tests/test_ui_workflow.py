"""UI actions and Demo integration; dialogs are mocked, DSP and IO are real."""
from pathlib import Path
import tempfile
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import numpy as np
from PySide6 import QtWidgets as Q

from ui_test_support import OffscreenCase
from smart_autophase.advisor import analysis as advisor
from smart_autophase.core import storage


class UIWorkflowTests(OffscreenCase):
    def test_asio_requires_confirmation_once_per_window_session(self):
        # All native driver calls remain mocked, even after answering Yes.
        self.w.device.addItem('Mock ASIO', (2, 2, 2, 'ASIO'))
        self.w.device.setCurrentIndex(0)
        self.w.start(False)
        self.assertIsNone(self.w.engine)
        self.assertFalse(self.w.asio_confirmed)
        self.assertEqual(self.question.call_count, 1)
        self.question.reset_mock()
        self.question.return_value = Q.QMessageBox.StandardButton.Yes
        clock = SimpleNamespace(now=100.)
        devices = {'hostapi': 0, 'max_input_channels': 2, 'max_output_channels': 2}
        with patch('smart_autophase.ui.window.sd.query_devices', return_value=devices), \
             patch('smart_autophase.ui.window.sd.query_hostapis', return_value={'name': 'ASIO'}), \
             patch('smart_autophase.ui.window.sd.AsioSettings', create=True), \
             patch('smart_autophase.ui.window.sd.check_input_settings'), \
             patch('smart_autophase.ui.window.sd.InputStream', side_effect=lambda **kw: MagicMock(samplerate=kw['samplerate'], latency=.1)), \
             patch('smart_autophase.ui.window.time', SimpleNamespace(monotonic=lambda: clock.now)):
            for _ in range(2):
                self.w.start(False)
                self.assertIsNotNone(self.w.engine)
                self.assertEqual(self.w.engine.noise_gain, 0)
                self.w.stop()
                self.wait_for(lambda: self.w.audio_state=='idle')
                clock.now += 4  # Advance test clock past the actual 3 s cooldown.
        self.assertEqual(self.question.call_count, 1)
        self.assertTrue(self.w.asio_confirmed)
        self.assertFalse(self.warning.called)

    def test_tabs_views_and_main_actions_without_audio(self):
        for index in range(self.w.settings_tabs.count()):
            self.w.open_settings(index)
            self.app.processEvents()
            self.assertEqual(self.w.settings_tabs.currentIndex(), index)
        for mode in ('tf', 'rta', 'all', 'impulse'):
            self.w.set_view(mode)
            self.app.processEvents()
        self.click(self.w.reset_zoom)
        self.click(self.w.clear_eq)
        self.click(self.w.clear_analysis)
        self.w.open_spectrograph()
        self.click(self.w.clear_spectrograph)
        self.w.open_auto_cross()
        wizard = self.w.cross_wizard
        for mode in (0, 1):
            wizard.mode.setCurrentIndex(mode)
            for source in (0, 1):
                wizard.source.setCurrentIndex(source)
                self.app.processEvents()
        # Cancel every file dialog; no filesystem or hardware effect.
        with patch.object(Q.QFileDialog, 'getOpenFileName', return_value=('', '')):
            self.click(self.w.load)
        with patch.object(Q.QFileDialog, 'getSaveFileName', return_value=('', '')):
            self.click(self.w.save)
        self.assertFalse(self.warning.called)

    def test_capture_when_held_is_rejected_and_generator_stays_muted(self):
        self.w.demo_btn.click()
        self.assertIsNotNone(self.w.engine)
        self.w.hold_btn.click()
        self.assertTrue(self.w.held)
        self.click(self.w.capture)
        self.assertEqual(len(self.w.traces), 0)
        self.assertEqual(self.w.engine.noise_gain, 0)
        self.assertFalse(self.w.track_btn.isEnabled())
        self.warning.assert_called_once()

    def test_qt_exception_harness_observes_a_failing_slot(self):
        def broken_slot():
            raise RuntimeError('intentional harness self-test')
        button = Q.QPushButton()
        button.clicked.connect(broken_slot)
        button.click()
        self.assertEqual(len(self.exceptions), 1)
        self.assertIn('intentional harness self-test', self.exceptions.pop())

    def test_demo_run_find_capture_eq_save_open(self):
        self.w.n.setCurrentText('8192')
        self.w.demo_btn.click()
        engine = self.w.engine
        self.assertIsNotNone(engine)
        self.assertFalse(engine.generator_available)
        self.wait_for(lambda: engine.dsp.count >= 60000 and engine.coherent_snapshot() is not None)
        self.w.find_btn.click()
        self.wait_for(lambda: self.w.delay.value() > 10 and engine.coherent_snapshot() is not None)
        self.assertAlmostEqual(self.w.delay.value(), 12.5, delta=.25)
        with patch.object(Q.QInputDialog, 'getText', return_value=('Demo – Đường đo', True)):
            self.click(self.w.capture)
        self.assertEqual(len(self.w.traces), 1)
        trace = self.w.traces[0]
        self.assertTrue(trace.synthetic)
        self.assertEqual(trace.name, 'Demo – Đường đo')
        self.w.stop_btn.click()
        self.assertIsNone(self.w.engine)
        self.assertFalse(engine.thread.is_alive())
        self.assertFalse(engine.demo_thread.is_alive())
        # Restrict to a reliable passband; the demo LPF rolloff is not an EQ target.
        self.w.lo.setValue(100)
        self.w.hi.setValue(3000)
        self.w.environment.setCurrentText('Indoor / reflective')
        self.click(self.w.auto_eq)
        self.assertTrue(self.w.filters, self.w.report.toPlainText())
        self.assertTrue(all(-3 <= p['gain'] < 0 for p in self.w.filters))
        before = trace.clone(trace.name, trace.color)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'Phiên đo.npz'
            with patch.object(Q.QFileDialog, 'getSaveFileName', return_value=(str(path), '')):
                self.click(self.w.save)
            self.assertEqual(len(storage.load(path)), 1)
            self.w.list.selectAll()
            self.click(self.w.delete)
            self.assertEqual(self.w.traces, [])
            with patch.object(Q.QFileDialog, 'getOpenFileName', return_value=(str(path), '')), \
                 patch.object(Q.QMessageBox,'question',return_value=Q.QMessageBox.StandardButton.Yes):
                self.click(self.w.load)
            loaded = self.w.traces[0]
            self.assertTrue(loaded.synthetic)
            self.assertEqual(loaded.name, before.name)
            for key in ('f', 'mag', 'phase', 'coh', 'rta'):
                np.testing.assert_array_equal(getattr(loaded, key), getattr(before, key))
        self.assertFalse(self.warning.called)

    def test_saved_auto_cross_analysis_and_two_trace_alignment(self):
        a, b = advisor.synthetic_case('Full + Sub / aligned')
        self.w.add_trace(a)
        self.w.add_trace(b)
        self.w.list.selectAll()
        self.w.confirm_pair.setChecked(True)
        self.w.lo.setValue(45)
        self.w.hi.setValue(180)
        self.click(self.w.align)
        self.assertIn('polarity', self.w.report.toPlainText())
        self.w.open_auto_cross()
        wizard = self.w.cross_wizard
        wizard.assign_capture('SUB', a)
        wizard.assign_capture('FULL', b)
        wizard.confirm.setChecked(True)
        wizard.action.click()
        self.app.processEvents()
        self.assertIsNotNone(wizard.result, wizard.status.text())
        self.assertEqual(wizard.result['pairs'][0]['status'], 'candidate')
        self.assertTrue(wizard.report.toPlainText())
        self.assertFalse(self.warning.called)
