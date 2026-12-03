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

    def test_octave_phase_preserves_a_delayed_trace_and_its_missing_band(self):
        f = np.fft.rfftfreq(32768, 1 / 48000)[1:]
        expected_phase = lambda hz: (-360 * hz * .007396 + 180) % 360 - 180
        phase = expected_phase(f)
        confidence = np.full_like(f, .9)
        confidence[(f >= 2400) & (f <= 3800)] = 0
        grid, values, displayed = octave_smooth(f, phase, confidence, 6, 'phase', points=1600)
        reliable = ((grid >= 1000) & (grid <= 2300)) | ((grid >= 3900) & (grid <= 8000))
        error = (values[reliable] - expected_phase(grid[reliable]) + 180) % 360 - 180
        np.testing.assert_allclose(error, 0, atol=.1)
        missing = (grid >= 2420) & (grid <= 3780)
        np.testing.assert_array_equal(displayed[missing], 0)
