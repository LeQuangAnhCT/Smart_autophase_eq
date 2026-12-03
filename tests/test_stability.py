import unittest
from unittest.mock import patch, MagicMock
import numpy as np
from smart_autophase.audio import AudioEngine, pink_noise
from smart_autophase.core.diagnostics import impulse_preview
from smart_autophase.core.dsp import Trace

class StabilityTests(unittest.TestCase):
    def test_single_use_and_idempotent_stop(self):
        e=AudioEngine(48000,4096)
        e.start(demo=True)
        with self.assertRaises(RuntimeError): e.start(demo=True)
        e.stop(); e.stop()
        self.assertEqual(e._state,'closed')
        self.assertFalse(e.thread.is_alive())
        self.assertFalse(e.demo_thread.is_alive())

    def test_shutdown_failure_no_double_close(self):
        e=AudioEngine(48000,4096)
        stream=MagicMock()
        stream.stop.side_effect=RuntimeError('driver stop error')
        stream.abort.side_effect=RuntimeError('driver abort error')
        e.stream=stream
        with self.assertRaisesRegex(ValueError,'AUDIO_STOP'): e.stop()
        self.assertEqual(e._state,'fault')
        e.stop()
        stream.close.assert_called_once()
        stream.stop.assert_called_once()
        stream.abort.assert_called_once()

    def test_start_failure_cleanup(self):
        e=AudioEngine(48000,4096)
        stream=MagicMock()
        stream.start.side_effect=RuntimeError('open failed')
        with patch.object(e,'_start',side_effect=lambda *a: self.fail_start(e,stream)):
            with self.assertRaises(RuntimeError): e.start()
        stream.close.assert_called_once()
        self.assertEqual(e._state,'closed')

    @staticmethod
    def fail_start(e,stream):
        e.stream=stream
        stream.start()

    def test_noise_is_finite_and_normalized(self):
        y=pink_noise(48000)
        self.assertTrue(np.isfinite(y).all())
        self.assertAlmostEqual(float(np.max(abs(y))),1,places=5)

    def test_impulse_and_invalid_coherence(self):
        fs=48000; f=np.fft.rfftfreq(8192,1/fs)
        t=Trace(f,np.zeros(len(f)),np.zeros(len(f)),np.ones(len(f)),np.zeros(len(f)),fs,0)
        x,y=impulse_preview(t)
        self.assertAlmostEqual(x[np.argmax(abs(y))],0)
        t.coh[:]=0
        self.assertEqual(len(impulse_preview(t)[0]),0)
