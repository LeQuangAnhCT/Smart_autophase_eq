import unittest
import numpy as np
from smart_autophase.core.display_processing import RMSMeter, DisplayAverage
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


    def test_clarity_only_changes_dim_line(self):
        from smart_autophase.core.display_processing import split_confidence
        y=np.array([1.,2.,3.,4.,np.nan,6.])
        c=np.array([.9,.4,.1,0.,.8,.7])
        a,b=split_confidence(y,c,.6,0)
        u,v=split_confidence(y,c,.6,100)
        np.testing.assert_array_equal(a,u)
        self.assertTrue(np.isnan(b).all())
        self.assertEqual(v[1],2.)
        self.assertEqual(v[2],3.)
        self.assertTrue(np.isnan(v[3:5]).all())
        self.assertEqual(y[1],2.)
    def test_phase_wrap(self):
        from smart_autophase.core.display_processing import break_phase_wrap
        y=np.array([170.,-170.,-160.,np.nan,45.])
        z=break_phase_wrap(y)
        self.assertTrue(np.isnan(z[1]))
        self.assertEqual(z[2],-160)
        self.assertEqual(y[1],-170)
