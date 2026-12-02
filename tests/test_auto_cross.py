import unittest
import numpy as np
from smart_autophase.core.dsp import Trace
from smart_autophase.advisor.auto_cross import crossover, analyze

def trace(role,phase=0,coh=.98,level=0,delay=0):
    fs=48000; f=np.fft.rfftfreq(32768,1/fs)
    return Trace(f,np.full_like(f,level),np.full_like(f,phase),np.full_like(f,coh),np.zeros_like(f),fs,delay,role,'#fff',role,True)

class AutoCrossTests(unittest.TestCase):
    def test_aligned(self):
        result=crossover(trace('SUB'),trace('FULL',10),40,180)
        self.assertEqual(result['status'],'candidate')
        self.assertLess(result['best']['phase_deg'],11)
    def test_inverted_not_automatically_recommended(self):
        self.assertEqual(crossover(trace('SUB'),trace('FULL',180),40,180)['status'],'no_aligned_overlap')
    def test_low_coherence(self):
        self.assertEqual(crossover(trace('SUB',coh=.3),trace('FULL'),40,180)['status'],'low_coherence')
    def test_excessive_imbalance(self):
        self.assertEqual(crossover(trace('SUB',level=-30),trace('FULL'),40,180)['status'],'no_aligned_overlap')
    def test_mixed_delay_rejected(self):
        with self.assertRaises(ValueError):analyze({'FULL':trace('FULL'), 'SUB':trace('SUB',delay=10)},2)
    def test_three_way(self):
        result=analyze({r:trace(r) for r in ('LOW','MID','HIGH')},3)
        self.assertEqual(len(result['pairs']),2)
        self.assertEqual(set(result['eq']),{'LOW','MID','HIGH'})
        for r in result['eq'].values():
            self.assertTrue(all(p['gain']<0 for p in r['filters']))
    def test_missing_channel(self):
        with self.assertRaises(ValueError):analyze({'FULL':trace('FULL')},2)
