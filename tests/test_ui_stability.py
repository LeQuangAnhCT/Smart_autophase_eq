"""Offscreen UI test; never open physical audio devices."""
import os, unittest
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
os.environ.pop('SD_ENABLE_ASIO',None)
from unittest.mock import patch
from PySide6.QtWidgets import QApplication
from main import Window

class WindowStabilityTests(unittest.TestCase):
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
            w.close()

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
            w.update_meters((-20,-10),(-12,-4))
            self.assertEqual(w.peak_value.text(),'-4.0')
            w.meter_source.setCurrentText('REF')
            w.update_meters((-20,-10),(-12,-4))
            self.assertEqual(w.peak_value.text(),'-12.0')
        finally:
            w.close()
