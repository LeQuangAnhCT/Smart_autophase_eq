import unittest
import numpy as np
from scipy import signal
from smart_autophase.core.dsp import Trace, eq_curve, peq_response, propose_eq, average_positions


class EQReliabilityTests(unittest.TestCase):
    def make_trace(self,mag,coh=None):
        f=np.fft.rfftfreq(65536,1/48000)
        return Trace(f,np.asarray(mag),np.zeros(len(f)),np.ones(len(f)) if coh is None else coh,
                     np.zeros(len(f)),48000,0,role='Full / Main')

    def test_narrow_interference_notch_does_not_derail_broad_peak_cut(self):
        f=np.fft.rfftfreq(65536,1/48000)
        clean=eq_curve(f,48000,[{'frequency':1000,'gain':5,'q':1}])[0]
        notch=30*np.exp(-.5*(np.log(np.maximum(f,1)/1000)/.004)**2)
        trace=self.make_trace(clean-notch)
        filters=propose_eq(trace,80,12000,max_filters=1)
        self.assertEqual(len(filters),1)
        self.assertAlmostEqual(filters[0]['frequency'],1000,delta=50)
        self.assertAlmostEqual(filters[0]['gain'],-5,delta=.4)
        self.assertTrue(all(p['gain']<0 for p in filters))
        good=(f>100)&(f<10000)&(notch<1)
        corrected=clean+eq_curve(f,48000,filters)[0]
        self.assertLess(np.mean(corrected[good]**2),np.mean(clean[good]**2)*.03)

    def test_confidence_weights_prioritize_the_reliable_peak(self):
        f=np.fft.rfftfreq(65536,1/48000)
        mag=eq_curve(f,48000,[{'frequency':500,'gain':5,'q':3},
                            {'frequency':5000,'gain':4.5,'q':3}])[0]
        coh=np.where(f<1500,.801,.999)
        filters=propose_eq(self.make_trace(mag,coh),80,12000,max_filters=1)
        self.assertGreater(filters[0]['frequency'],3000)

    def test_position_average_is_power_weighted_and_has_no_invented_phase(self):
        f=np.fft.rfftfreq(65536,1/48000)
        a=self.make_trace(np.zeros(len(f)))
        b=self.make_trace(np.full(len(f),10.))
        before=a.mag.copy()
        result=average_positions([a,b])
        np.testing.assert_allclose(result.mag,10*np.log10(5.5))
        self.assertTrue(np.isnan(result.phase).all())
        self.assertEqual(result.positions,2)
        from smart_autophase.advisor import analysis as advisor
        payload=advisor.api_points(result,100,10000)
        self.assertFalse(payload['phase_available'])
        self.assertTrue(payload['points'])
        self.assertTrue(all(point[2] is None for point in payload['points']))
        np.testing.assert_array_equal(a.mag,before)
        b.coh[20]=.2
        result=average_positions([a,b])
        self.assertTrue(np.isnan(result.mag[20]))
        self.assertEqual(result.coh[20],0)

    def test_average_rejects_mixed_sources_and_calibrations(self):
        f=np.fft.rfftfreq(65536,1/48000)
        a=self.make_trace(np.zeros(len(f)));b=a.clone('B','#fff')
        b.synthetic=True
        with self.assertRaises(ValueError):average_positions([a,b])
        b.synthetic=False;b.calibration='different'
        with self.assertRaises(ValueError):average_positions([a,b])

    def test_peq_predicted_phase_matches_independent_impulse_response(self):
        fs=48000;fc=12000;q=2;gain=-6
        # At fs/4, cos(w)=0 and sin(w)=1: explicit RBJ coefficients.
        amplitude=10**(gain/40)
        b=[1+.25*amplitude,0,1-.25*amplitude]
        a=[1+.25/amplitude,0,1-.25/amplitude]
        impulse=np.zeros(4096);impulse[0]=1
        expected=np.fft.rfft(signal.lfilter(b,a,impulse))
        f=np.fft.rfftfreq(4096,1/fs)
        actual=peq_response(f,fs,fc,gain,q)
        np.testing.assert_allclose(actual,expected,atol=1e-12)
