import unittest, tempfile, pathlib, sys
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import numpy as np
from smart_autophase.core.dsp import Analyzer, Trace, estimate_delay, propose_eq, eq_curve, align_pair
from smart_autophase.core import storage
class DSPTests(unittest.TestCase):
    def test_delay_both_signs(self):
        fs=48000; x=np.random.default_rng(4).normal(size=fs*2); lag=600; y=np.r_[np.zeros(lag),x[:-lag]]
        self.assertEqual(estimate_delay(x,y,fs)[0],lag); self.assertEqual(estimate_delay(y,x,fs)[0],-lag)
    def test_find_delay_pink_noise_with_later_reflection(self):
        fs=48000; n=fs*2
        rng=np.random.default_rng(19)
        f=np.fft.rfftfreq(n,1/fs); spectrum=np.fft.rfft(rng.normal(size=n))/np.sqrt(np.maximum(f,20))
        spectrum[(f<20)|(f>18000)]=0
        x=np.fft.irfft(spectrum,n=n); x=x/np.std(x)
        direct=486; echo=663
        y=np.r_[np.zeros(direct),x[:-direct]]+.0
        y+=1.25*np.r_[np.zeros(echo),x[:-echo]]
        lag,q=estimate_delay(x,y,fs)
        self.assertLessEqual(abs(lag-direct),3)
        self.assertGreater(q,.12)
    def test_transfer_and_ring_wrap(self):
        fs=48000; lag=600; n=8192; rng=np.random.default_rng(12); x=rng.normal(size=fs*5); y=np.r_[np.zeros(lag),x[:-lag]]*2; a=Analyzer(fs,n); a.set_delay(lag); t=None
        for i in range(0,len(x),1024):
            r=a.push(np.c_[x[i:i+1024],y[i:i+1024]]); t=r if r is not None else t
        mask=(t.f>100)&(t.f<10000); self.assertAlmostEqual(float(np.median(t.mag[mask])),20*np.log10(2),places=4); self.assertLess(float(np.max(abs(t.phase[mask]))),.001); self.assertGreater(float(np.min(t.coh[mask])),.999)
    def test_eq(self):
        f=np.fft.rfftfreq(32768,1/48000); p=[{'frequency':1000,'gain':5,'q':2}]; mag,ph=eq_curve(f,48000,p); t=Trace(f,mag,ph,np.ones(len(f)),mag,48000,0); filters=propose_eq(t,80,12000,0); self.assertTrue(filters); self.assertTrue(all(-6<=x['gain']<=0 for x in filters)); mask=(f>80)&(f<12000); after=mag+eq_curve(f,48000,filters)[0]; self.assertLess(np.mean(after[mask]**2),np.mean(mag[mask]**2)/4)
    def test_alignment_and_storage(self):
        f=np.fft.rfftfreq(32768,1/48000); z=np.zeros(len(f)); a=Trace(f,z,z,np.ones(len(f)),z,48000,480,'Main'); b=Trace(f,z,z,np.ones(len(f)),z,48000,240,'Sub'); r=align_pair(a,b,70,140); self.assertAlmostEqual(r['delay_b_ms'],5,places=2); self.assertFalse(r['invert_b']); self.assertGreater(r['score_after'],.999)
        with tempfile.TemporaryDirectory() as tmp:
            p=pathlib.Path(tmp)/'project.npz'; storage.save(p,[a,b]); ts=storage.load(p); self.assertEqual(ts[1].name,'Sub'); np.testing.assert_array_equal(ts[0].f,f)
if __name__=='__main__': unittest.main()
