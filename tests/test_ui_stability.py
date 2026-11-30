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
