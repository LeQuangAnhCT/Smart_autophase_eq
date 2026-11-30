import unittest
import numpy as np
from display_processing import RMSMeter, DisplayAverage
class DisplayTests(unittest.TestCase):
    def test_rms_sine(self):
        fs=48000;t=np.arange(fs)/fs
        x=.5*np.sin(2*np.pi*1000*t)
        r=RMSMeter(fs); a,b=r.update(np.column_stack((x,x/2)))
        self.assertAlmostEqual(a,20*np.log10(.5/np.sqrt(2)),places=6)
        self.assertAlmostEqual(b,a-20*np.log10(2),places=6)
    def test_rms_decay_time(self):
        r=RMSMeter(48000); r.update(np.ones((4800,2))*.1)
        a,b=r.update(np.zeros((19200,2)))
        self.assertAlmostEqual(a,-20-10/np.log(10),places=6)
    def test_circular_phase_and_invalid(self):
        a=DisplayAverage(); f=np.array([100.,200.])
        y=np.array([179.,20.]); a.apply('phase',f,y,1.,True)
        z=np.array([-179.,np.nan]); v=a.apply('phase',f,z,1.2,True)
        self.assertGreater(abs(v[0]),175); self.assertTrue(np.isnan(v[1]))
        self.assertEqual(z[0],-179)
