import unittest
from types import SimpleNamespace
import numpy as np
from scipy import signal
from smart_autophase.core.dsp import Analyzer
from smart_autophase.audio import AudioEngine

class MeasurementAccuracyTests(unittest.TestCase):
    def run_transfer(self,fs,block_sizes,delay=0,polarity=1):
        n=8192
        rng=np.random.default_rng(42)
        x=rng.normal(0,.08,fs*5)
        sos=signal.butter(2,1800,fs=fs,output='sos')
        y=signal.sosfilt(sos,x)*.65*polarity
        if delay: y=np.r_[np.zeros(delay),y[:-delay]]
        a=Analyzer(fs,n); a.set_delay(delay); a.average_depth=12
        idx=0; j=0; t=None
        while idx<len(x):
            size=block_sizes[j%len(block_sizes)]; end=min(idx+size,len(x))
            r=a.push(np.column_stack((x[idx:end],y[idx:end])))
            if r is not None:t=r
            idx=end;j+=1
        f=t.f; expected=.65*polarity*signal.sosfreqz(sos,worN=f,fs=fs)[1]
        good=(f>100)&(f<6500)&(t.coh>.95)
        self.assertGreater(np.count_nonzero(good),500)
        self.assertLess(np.percentile(abs(t.mag[good]-20*np.log10(abs(expected[good]))),95),.25)
        self.assertLess(np.percentile(abs(np.angle(np.exp(1j*(np.deg2rad(t.phase[good])-np.angle(expected[good]))),deg=True)),95),2)
        return t
    def test_48k_fixed_and_variable_callbacks(self):
        a=self.run_transfer(48000,[512],600)
        b=self.run_transfer(48000,[128,441,2048,3000],600)
        np.testing.assert_allclose(a.mag,b.mag,atol=1e-9,equal_nan=True)
        np.testing.assert_allclose(a.phase,b.phase,atol=1e-9,equal_nan=True)
    def test_441k_reversed(self):
        self.run_transfer(44100,[257,1024,4096],220,-1)
    def test_uncorrelated_depth_one_not_perfect_coherence(self):
        a=Analyzer(48000,4096); a.average_depth=1
        rng=np.random.default_rng(5)
        for _ in range(60):t=a.push(rng.normal(0,.04,(2048,2)))
        self.assertLess(np.median(t.coh),.6)
    def test_gain_change_settles_slower_in_bass(self):
        fs, n = 48000, 4096
        analyzer = Analyzer(fs, n)
        t = np.arange(n // 2) / fs
        low, high = 93.75, 6000
        reference = .08 * (np.sin(2 * np.pi * low * t) + np.sin(2 * np.pi * high * t))
        for _ in range(32):
            trace = analyzer.push(np.column_stack((reference, reference)))
        bins = np.searchsorted(trace.f, [low, high])
        np.testing.assert_allclose(trace.mag[bins], 0, atol=.01)
        for _ in range(4):
            trace = analyzer.push(np.column_stack((reference, .5 * reference)))
        bass_db, treble_db = trace.mag[bins]
        self.assertLess(treble_db, bass_db - 1)
        for _ in range(120):
            trace = analyzer.push(np.column_stack((reference, .5 * reference)))
        np.testing.assert_allclose(trace.mag[bins], 20 * np.log10(.5), atol=.01)
    def test_output_gap_not_input_gap(self):
        e=AudioEngine(48000,4096); data=np.zeros((128,2),np.float32)
        e._put(data,SimpleNamespace(output_underflow=True))
        self.assertEqual(e.output_gaps,1); self.assertEqual(e.dropped,0)
        epoch,_=e.blocks.get_nowait(); self.assertEqual(epoch,0)
        e._put(data,SimpleNamespace(input_overflow=True))
        self.assertTrue(e.blocks.empty()); self.assertEqual(e.input_epoch,1)
        e._put(data); self.assertEqual(e.blocks.get_nowait()[0],1)
