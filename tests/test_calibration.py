from pathlib import Path
import tempfile
import unittest
import numpy as np
from smart_autophase.core.dsp import Trace
from smart_autophase.core.calibration import load_microphone_calibration
from smart_autophase.core.diagnostics import loopback_report


class CalibrationTests(unittest.TestCase):
    def test_continuous_file_phase_keeps_full_rotations(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'phase.csv';path.write_text('20,0,0\n20000,0,540\n')
            calibration=load_microphone_calibration(path)
        f=np.array([20.,np.sqrt(20*20000),20000.])
        trace=Trace(f,f*0,f*0,np.ones(3),f*0,48000,0)
        result=calibration.apply(trace)
        self.assertAlmostEqual(result.phase[1],90,places=9)

    def test_mic_response_is_subtracted_once_without_modifying_raw_trace_or_rta(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'mic.csv'
            path.write_text('frequency_hz,response_db,phase_deg\n20,2,10\n1000,2,10\n20000,2,10\n',encoding='utf-8')
            calibration=load_microphone_calibration(path)
        f=np.array([0.,20,100,1000,20000,24000])
        trace=Trace(f,np.full(6,5.),np.full(6,30.),np.ones(6),np.full(6,-40.),48000,0)
        corrected=calibration.apply(trace)
        np.testing.assert_allclose(corrected.mag[1:5],3)
        np.testing.assert_allclose(corrected.phase[1:5],20)
        self.assertTrue(np.isnan(corrected.mag[[0,-1]]).all())
        np.testing.assert_array_equal(trace.mag,np.full(6,5.))
        np.testing.assert_array_equal(corrected.rta,trace.rta)
        self.assertTrue(corrected.calibration)
        with self.assertRaises(ValueError):calibration.apply(corrected)

    def test_correction_gain_file_has_explicit_opposite_sign(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'mic.txt'
            path.write_text('# correction values\n20 -2\n20000 -2\n',encoding='utf-8')
            calibration=load_microphone_calibration(path,values_are_correction=True)
        self.assertTrue(np.all(calibration.response_db==2))

    def test_bad_mic_files_are_rejected(self):
        for content in ('20 0\n20 1\n','20 nan\n20000 0\n','-1 0\n20000 0\n','20 0 1\n20000 0\n'):
            with self.subTest(content=content),tempfile.TemporaryDirectory() as directory:
                path=Path(directory)/'bad.txt';path.write_text(content)
                with self.assertRaises(ValueError):load_microphone_calibration(path)

    def test_loopback_reports_relative_input_delay_not_measured_roundtrip(self):
        from test_fractional_delay import fractional_pair
        x,y=fractional_pair(48000,123.375,100)
        report=loopback_report(x,.5*y,48000,driver_latency=(.1,.2))
        self.assertAlmostEqual(report['relative_input_delay_samples'],123.375,delta=.05)
        self.assertAlmostEqual(report['gain_db'],-6.0206,delta=.1)
        self.assertAlmostEqual(report['driver_reported_io_latency_ms'],300)
        self.assertFalse(report['absolute_roundtrip_measured'])
        input_only=loopback_report(x,.5*y,48000,driver_latency=.1)
        self.assertIsNone(input_only['driver_reported_io_latency_ms'])
        self.assertIsNone(input_only['driver_reported_output_latency_ms'])
        self.assertAlmostEqual(input_only['driver_reported_input_latency_ms'],100)
