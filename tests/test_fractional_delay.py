"""Independent Fourier-shift truth; no PortAudio or third-party analyzer."""
from pathlib import Path
import tempfile
import unittest
import numpy as np

from smart_autophase.core.dsp import Analyzer, estimate_delay
from smart_autophase.core import storage


def fractional_pair(fs, delay, snr_db=30, seed=73, seconds=2):
    rng=np.random.default_rng(seed)
    length=fs*seconds
    frequency=np.fft.rfftfreq(length)
    spectrum=np.fft.rfft(rng.normal(size=length))
    spectrum[(frequency<20/fs)|(frequency>.4)]=0
    x=np.fft.irfft(spectrum,n=length)
    x=.05*x/np.std(x)
    y=np.fft.irfft(np.fft.rfft(x)*np.exp(-2j*np.pi*frequency*delay),n=length)
    y+=rng.normal(0,.05*10**(-snr_db/20),length)
    return x,y


class FractionalDelayTests(unittest.TestCase):
    def test_half_second_limit_keeps_fraction_at_odd_sample_rate(self):
        analyzer=Analyzer(12345.,4096)
        analyzer.set_delay(6172.5)
        self.assertEqual(analyzer.delay,6172.5)
        self.assertIsInstance(analyzer.fs,int)
        with self.assertRaises(ValueError):analyzer.set_delay(6172.51)

    def test_subsample_estimate_across_rates_snr_signs_and_polarities(self):
        for fs in (44100,48000,96000):
            for truth in (-600.37,-.23,.23,600.37,600.72):
                for snr in (10,20,30):
                    with self.subTest(fs=fs,truth=truth,snr=snr):
                        x,y=fractional_pair(fs,truth,snr)
                        estimate,quality=estimate_delay(x,-y if truth<0 else y,fs)
                        self.assertLess(abs(estimate-truth),.05)
                        self.assertGreater(quality,.6)

    def test_fractional_compensation_removes_residual_phase(self):
        for truth in (-600.37,600.37):
            with self.subTest(truth=truth):
                x,y=fractional_pair(48000,truth,100)
                fractional=Analyzer(48000,8192); fractional.set_delay(truth)
                integer=Analyzer(48000,8192); integer.set_delay(round(truth))
                data=np.column_stack((x,y))
                # Keep block segmentation identical between both analyzers.
                corrected=legacy=None
                for offset in range(0,len(data),1024):
                    a=fractional.push(data[offset:offset+1024])
                    b=integer.push(data[offset:offset+1024])
                    if a is not None: corrected=a
                    if b is not None: legacy=b
                good=(corrected.f>100)&(corrected.f<16000)
                error=np.max(abs(corrected.phase[good]))
                self.assertLess(error,.1)
                self.assertLess(np.max(abs(corrected.mag[good])),.1)
                self.assertLess(error,np.max(abs(legacy.phase[good]))/20)
                self.assertAlmostEqual(corrected.delay_samples,truth,places=10)

    def test_fractional_delay_survives_npz_and_clone(self):
        x,y=fractional_pair(48000,123.375)
        analyzer=Analyzer(48000,4096);analyzer.set_delay(123.375)
        trace=analyzer.push(np.column_stack((x,y)))
        self.assertEqual(trace.clone('Copy','#fff').delay_samples,123.375)
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'fractional.npz'
            storage.save(path,[trace])
            loaded=storage.load(path)[0]
        self.assertEqual(loaded.delay_samples,123.375)
        np.testing.assert_array_equal(loaded.phase,trace.phase)
