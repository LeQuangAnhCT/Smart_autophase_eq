from pathlib import Path
import tempfile
from unittest.mock import patch
import numpy as np
from PySide6 import QtWidgets as Q

from smart_autophase.core.dsp import Analyzer, Trace
from smart_autophase.core.cross_import import load_captures
from smart_autophase.core import storage
from ui_test_support import OffscreenCase


class AccuracyWorkflowTests(OffscreenCase):
    def test_electrical_loopback_command_reports_without_changing_delay_or_output(self):
        from test_fractional_delay import fractional_pair
        from test_audio_faults import FakeStream
        host='Windows WASAPI'
        self.w.device.addItem('Mock input',(2,2,0,host));self.w.device.setCurrentIndex(0)
        streams=[]
        def opened(**settings):
            stream=FakeStream(**settings);stream.latency=.01;streams.append(stream);return stream
        with patch('smart_autophase.ui.window.sd.query_devices',return_value=dict(hostapi=0,max_input_channels=2,max_output_channels=0)), \
             patch('smart_autophase.ui.window.sd.query_hostapis',return_value={'name':host}), \
             patch('smart_autophase.ui.window.sd.check_input_settings'),patch('smart_autophase.ui.window.sd.InputStream',side_effect=opened):
            self.w.start(False)
            engine=self.w.engine
            self.assertIsNotNone(engine)
            x,y=fractional_pair(48000,123.375,100)
            data=np.column_stack((x,.5*y)).astype(np.float32)
            for start in range(0,len(data),1024):
                block=data[start:start+1024]
                streams[0].callback(block,len(block),None,False)
            self.wait_for(lambda:engine.dsp.count>=len(data))
            self.question.return_value=Q.QMessageBox.StandardButton.Yes
            self.w.check_loopback()
            self.wait_for(lambda:any(n.code=='LOOPBACK_RESULT' for n in self.w.notices.history))
            self.assertEqual(engine.dsp.delay,0)
            self.assertEqual(engine.noise_gain,0)
            self.assertIn('"absolute_roundtrip_measured": false',self.w.report.toPlainText())
            self.w.stop_btn.click()

    def test_manual_delay_keeps_fractional_samples(self):
        self.w.demo_btn.click()
        self.w.delay.setValue(.123456)
        self.w.set_delay()
        expected=.123456*self.w.engine.fs/1000
        self.wait_for(lambda:abs(self.w.engine.dsp.delay-expected)<1e-9)
        self.assertAlmostEqual(self.w.engine.dsp.delay,5.925888,places=7)
        self.w.stop_btn.click()

    def test_multi_position_eq_creates_magnitude_only_capture_after_confirmation(self):
        f=np.fft.rfftfreq(8192,1/48000)
        for level in (3.,5.):
            self.w.add_trace(Trace(f,np.full_like(f,level),np.zeros_like(f),np.ones_like(f),
                                   np.zeros_like(f),48000,0,role='Full / Main',synthetic=True))
        self.w.list.selectAll();self.w.multi_position_eq.setChecked(True)
        self.w.auto_eq()
        self.assertEqual(len(self.w.traces),2)  # Default No must not create a capture.
        self.question.return_value=Q.QMessageBox.StandardButton.Yes
        self.w.auto_eq()
        self.assertEqual(len(self.w.traces),3)
        average=self.w.traces[-1]
        self.assertEqual(average.positions,2)
        self.assertTrue(np.isnan(average.phase).all())
        self.assertIn('no phase',self.w.impulse_note.text())
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'positions.npz';storage.save(path,[average])
            restored=storage.load(path)[0]
            self.assertEqual(restored.positions,2)
            self.assertTrue(np.isnan(restored.phase).all())

    def test_mic_calibration_ui_load_and_clear_keep_existing_captures_unchanged(self):
        f=np.fft.rfftfreq(8192,1/48000)
        trace=Trace(f,np.full_like(f,5.),np.zeros_like(f),np.ones_like(f),np.zeros_like(f),48000,0)
        self.w.add_trace(trace)
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'mic.csv';path.write_text('20 2\n20000 2\n')
            with patch.object(Q.QFileDialog,'getOpenFileName',return_value=(str(path),'')), \
                 patch.object(Q.QInputDialog,'getItem',return_value=('Measured microphone response (subtract)',True)):
                self.w.load_mic_calibration()
        self.assertIsNotNone(self.w.mic_calibration)
        result=self.w.calibrated(trace)
        good=(f>=20)&(f<=20000)
        np.testing.assert_allclose(result.mag[good],3)
        np.testing.assert_allclose(trace.mag,5)
        self.w.clear_mic_calibration()
        self.assertIsNone(self.w.mic_calibration)
        self.assertTrue(result.calibration)

    def test_statistics_and_fractional_metadata_roundtrip_through_npz_and_csv(self):
        from test_fractional_delay import fractional_pair
        x,y=fractional_pair(48000,123.375)
        analyzer=Analyzer(48000,4096);analyzer.set_delay(123.375)
        trace=analyzer.push(np.column_stack((x,y)))
        trace.calibration='mic:known-hash'
        self.w.add_trace(trace);self.w.list.setCurrentRow(0)
        with tempfile.TemporaryDirectory() as directory:
            npz=Path(directory)/'statistics.npz';csv=Path(directory)/'statistics.csv'
            storage.save(npz,[trace])
            with patch.object(Q.QFileDialog,'getSaveFileName',return_value=(str(csv),'')):
                self.w.export()
            for loaded in (storage.load(npz)[0],load_captures(csv)[0]):
                self.assertEqual(loaded.delay_samples,123.375)
                self.assertEqual(loaded.calibration,trace.calibration)
                for key in ('coh_raw','n_eff','snr_db'):
                    np.testing.assert_allclose(getattr(loaded,key),getattr(trace,key),rtol=1e-12)
