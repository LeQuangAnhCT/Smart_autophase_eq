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
            w.update_meters((-20,-10))
            self.assertEqual(w.rms_value.text(),'-10.0')
            w.meter_source.setCurrentText('REF')
            w.update_meters((-20,-10))
            self.assertEqual(w.rms_value.text(),'-20.0')
        finally:
            w.close()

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
        finally:w.close()


    def test_clarity_slider(self):
        import numpy as np
        from dsp import Trace
        with patch.object(Window,'refresh'):
            w=Window()
        try:
            f=np.array([50.,100.,200.,400.,800.])
            y=np.array([1.,2.,3.,4.,5.]); c=np.array([.9,.3,.3,.9,0.])
            t=Trace(f,y.copy(),y.copy(),c,np.zeros(5),48000,0)
            w.add_trace(t)
            for k in ('phase','mag'): w.smoothing[k].setCurrentIndex(0)
            w.clarity.setValue(0)
            self.assertNotIn(('t0','phase','dim'),w.curves)
            w.clarity.setValue(100)
            self.assertEqual(w.clarity_label.text(),'100%')
            for k in ('phase','mag'):
                _,dim=w.curves[('t0',k,'dim')].getOriginalDataset()
                self.assertEqual(dim[1],2.)
                self.assertTrue(np.isnan(dim[-1]))
            np.testing.assert_array_equal(t.phase,y)
            self.assertEqual(w.plot_coherence.value(),60)
        finally:w.close()
