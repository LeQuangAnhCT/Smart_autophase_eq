import unittest
from unittest.mock import patch, MagicMock
import numpy as np
from audio import AudioEngine
from dsp import Analyzer

class GeneratorTests(unittest.TestCase):
    def test_wasapi_distinct_endpoints_and_muted_start(self):
        e=AudioEngine(48000,4096); stream=MagicMock()
        devices={2:dict(hostapi=0,max_input_channels=4,max_output_channels=0),5:dict(hostapi=0,max_input_channels=0,max_output_channels=2)}
        with patch('audio.sd.query_devices',side_effect=lambda i:devices[i]),patch('audio.sd.query_hostapis',return_value={'name':'Windows WASAPI'}),patch('audio.sd.check_input_settings'),patch('audio.sd.check_output_settings'),patch('audio.sd.WasapiSettings',create=True),patch('audio.sd.Stream',return_value=stream) as opened:
            e.start(2,2,3,noise_output=1,noise_pair=True,output_device=5)
            try:
                args=opened.call_args.kwargs
                self.assertEqual(args['device'],(2,5))
                self.assertEqual(args['channels'],(4,2))
                callback=args['callback']; data=np.zeros((128,4),np.float32); out=np.empty((128,2),np.float32)
                callback(data,out,128,None,False)
                self.assertTrue(np.all(out==0))
                e.noise_gain=.01; callback(data,out,128,None,False)
                self.assertGreater(float(np.max(abs(out))),0)
                self.assertTrue(np.array_equal(out[:,0],out[:,1]))
                self.assertLessEqual(float(np.max(abs(out))),.010001)
            finally: e.stop()
    def test_reject_mixed_host(self):
        e=AudioEngine(48000,4096)
        devices={2:dict(hostapi=0,max_input_channels=2,max_output_channels=0),5:dict(hostapi=1,max_output_channels=2)}
        with patch('audio.sd.query_devices',side_effect=lambda i:devices[i]),patch('audio.sd.query_hostapis',return_value={'name':'Windows WASAPI'}),patch('audio.sd.check_input_settings'),patch('audio.sd.Stream') as opened:
            with self.assertRaises(ValueError): e.start(2,0,1,noise_output=0,output_device=5)
            opened.assert_not_called()
    def test_no_phase_on_quiet_inputs(self):
        a=Analyzer(48000,4096); x=np.random.default_rng(3).normal(0,1e-5,4096)
        for _ in range(8): t=a.push(np.column_stack((x,x)))
        self.assertTrue(np.all(t.coh==0))
        self.assertTrue(np.isnan(t.phase).all())
        self.assertTrue(np.isnan(t.mag).all())
