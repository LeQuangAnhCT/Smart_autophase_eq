import unittest
from unittest.mock import patch, MagicMock
import numpy as np
from smart_autophase.audio import AudioEngine
from smart_autophase.core.dsp import Analyzer

class GeneratorTests(unittest.TestCase):
    def test_wasapi_distinct_endpoints_and_muted_start(self):
        e=AudioEngine(48000,4096); stream=MagicMock(samplerate=48000)
        devices={2:dict(hostapi=0,max_input_channels=4,max_output_channels=0),5:dict(hostapi=0,max_input_channels=0,max_output_channels=2)}
        with patch('smart_autophase.audio.engine.sd.query_devices',side_effect=lambda i:devices[i]),patch('smart_autophase.audio.engine.sd.query_hostapis',return_value={'name':'Windows WASAPI'}),patch('smart_autophase.audio.engine.sd.check_input_settings'),patch('smart_autophase.audio.engine.sd.check_output_settings'),patch('smart_autophase.audio.engine.sd.WasapiSettings',create=True),patch('smart_autophase.audio.engine.sd.Stream',return_value=stream) as opened:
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
    def test_continuous_generator_variable_blocks_wrap_and_pair(self):
        fs=48000
        e=AudioEngine(fs,4096); stream=MagicMock(samplerate=48000)
        devices={2:dict(hostapi=0,max_input_channels=2,max_output_channels=0),5:dict(hostapi=0,max_input_channels=0,max_output_channels=2)}
        wave=np.random.default_rng(11).uniform(-1,1,fs*8).astype(np.float32)
        with patch('smart_autophase.audio.engine.pink_noise',return_value=wave),patch('smart_autophase.audio.engine.sd.query_devices',side_effect=lambda i:devices[i]),patch('smart_autophase.audio.engine.sd.query_hostapis',return_value={'name':'Windows WASAPI'}),patch('smart_autophase.audio.engine.sd.check_input_settings'),patch('smart_autophase.audio.engine.sd.check_output_settings'),patch('smart_autophase.audio.engine.sd.WasapiSettings',create=True),patch('smart_autophase.audio.engine.sd.Stream',return_value=stream) as opened,patch.object(e,'_put'):
            e.start(2,0,1,noise_output=1,noise_pair=True,output_device=5)
            try:
                cb=opened.call_args.kwargs['callback']
                e.noise_gain=10**(-10/20)
                # Warm up the gain ramp, then verify > 12 seconds of output
                # across varying callback sizes and the 8-second wrap boundary.
                n=8192
                cb(np.zeros((n,2),np.float32),np.empty((n,2),np.float32),n,None,False)
                offset=n
                while offset<fs*13:
                    n=(128,257,1024,511,2048)[offset%5]
                    out=np.full((n,2),np.nan,np.float32)
                    cb(np.zeros((n,2),np.float32),out,n,None,False)
                    expected=wave[np.arange(offset,offset+n)%len(wave)]*e.noise_gain
                    np.testing.assert_allclose(out[:,1],expected,rtol=1e-6,atol=1e-7)
                    np.testing.assert_array_equal(out[:,0],out[:,1])
                    offset+=n
                self.assertEqual(e.output_gaps,0)
            finally: e.stop()
    def test_reject_mixed_host(self):
        e=AudioEngine(48000,4096)
        devices={2:dict(hostapi=0,max_input_channels=2,max_output_channels=0),5:dict(hostapi=1,max_output_channels=2)}
        with patch('smart_autophase.audio.engine.sd.query_devices',side_effect=lambda i:devices[i]),patch('smart_autophase.audio.engine.sd.query_hostapis',return_value={'name':'Windows WASAPI'}),patch('smart_autophase.audio.engine.sd.check_input_settings'),patch('smart_autophase.audio.engine.sd.Stream') as opened:
            with self.assertRaises(ValueError): e.start(2,0,1,noise_output=0,output_device=5)
            opened.assert_not_called()
    def test_low_level_coherent_input_is_not_masked_by_absolute_level(self):
        a=Analyzer(48000,4096); x=np.random.default_rng(3).normal(0,1e-5,4096)
        for _ in range(8): t=a.push(np.column_stack((x,x)))
        self.assertGreater(np.median(t.coh),.999)
        self.assertGreater(np.mean(np.isfinite(t.phase)),.99)
        self.assertGreater(np.mean(np.isfinite(t.mag)),.99)
