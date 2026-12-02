import unittest
import numpy as np
from smart_autophase.core.display_processing import DisplayAverage, octave_smooth


class PowerSmoothingTests(unittest.TestCase):
    def test_time_average_uses_power_and_keeps_input_unchanged(self):
        average=DisplayAverage(tau=1)
        f=np.array([100.]);first=np.array([0]);second=np.array([10])
        average.apply('mag',f,first,1,power=True)
        result=average.apply('mag',f,second,1+np.log(2),power=True)
        self.assertAlmostEqual(result[0],10*np.log10(5.5),places=10)
        self.assertEqual(second[0],10)

    def test_octave_magnitude_is_power_not_db_average(self):
        f=np.geomspace(100,400,3073)
        y=np.where(f<200,0.,10.)
        _,out,_=octave_smooth(f,y,np.ones(len(f)),3,'mag',points=3073)
        self.assertAlmostEqual(out[len(out)//2],10*np.log10(5.5),delta=.05)
        self.assertEqual(y[0],0)

    def test_edges_are_normalized_and_missing_regions_are_not_filled(self):
        f=np.geomspace(20,20000,1000)
        mag=np.full(len(f),6.)
        mag[400:500]=np.nan
        frequencies,out,confidence=octave_smooth(f,mag,np.full(len(f),.9),3,'mag')
        self.assertAlmostEqual(out[0],6,places=10)
        self.assertAlmostEqual(out[-1],6,places=10)
        self.assertAlmostEqual(confidence[0],.9,places=10)
        missing=(frequencies>=f[401])&(frequencies<=f[498])
        self.assertTrue(np.isnan(out[missing]).all())

    def test_phase_wrap_and_antipodal_cancellation(self):
        f=np.geomspace(100,400,3073)
        phase=np.where(f<200,179.,-179.)
        _,out,_=octave_smooth(f,phase,np.ones(len(f)),3,'phase',points=3073)
        self.assertGreater(abs(out[len(out)//2]),179)
        phase=np.where(f<200,0.,180.)
        _,out,_=octave_smooth(f,phase,np.ones(len(f)),3,'phase',points=3073)
        self.assertTrue(np.isnan(out[len(out)//2]))
