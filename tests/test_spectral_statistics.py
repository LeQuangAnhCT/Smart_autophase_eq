"""Statistical contracts using independent Gaussian ensemble expectations."""
import unittest
import numpy as np
from smart_autophase.core.dsp import Analyzer
from smart_autophase.core.measurement_quality import analysis_bins
from smart_autophase.core.spectral_statistics import SpectralWeights, corrected_coherence


class SpectralStatisticsTests(unittest.TestCase):
    def test_effective_averages_matches_explicit_weights_with_overlap(self):
        window=np.hanning(1024)
        rho=(np.dot(window[:512],window[512:])/np.dot(window,window))**2
        stats=SpectralWeights(window,512,3)
        weights=np.array([])
        for alpha in (1.,.5,1/3,.25,.2,.2,.2):
            weights=np.r_[weights*(1-alpha),alpha]
            expected=1/(sum(weights**2)+2*rho*np.dot(weights[:-1],weights[1:]))
            actual=stats.update(np.full(3,alpha))
            np.testing.assert_allclose(actual,expected,rtol=1e-12)
        independent=1/sum(weights**2)
        self.assertLess(actual[0],independent)

    def test_constant_exponential_weights_approach_two_depth_minus_one(self):
        stats=SpectralWeights(np.ones(16),16,1)  # Non-overlapping frames.
        for _ in range(1000): result=stats.update(np.array([1/8]))
        self.assertAlmostEqual(result[0],15,places=8)

    def test_bias_reduction_across_snr_and_averaging(self):
        for depth in (4,8,32):
            for snr_db in (0,10,20,30):
                with self.subTest(depth=depth,snr_db=snr_db):
                    analyzer=Analyzer(48000,1024);analyzer.average_depth=depth
                    rng=np.random.default_rng(2026)
                    corrected=[];raw=[]
                    for frame in range(384):
                        x=rng.normal(0,.05,512)
                        y=x+rng.normal(0,.05*10**(-snr_db/20),512)
                        trace=analyzer.push(np.column_stack((x,y)))
                        if frame>=192:
                            band=(trace.f>=1000)&(trace.f<=18000)
                            corrected.append(np.mean(trace.coh[band]));raw.append(np.mean(trace.coh_raw[band]))
                    snr=10**(snr_db/10);truth=snr/(1+snr)
                    error=abs(np.mean(corrected)-truth)
                    self.assertLess(error,.025)
                    if snr_db==0:self.assertLess(error,abs(np.mean(raw)-truth)*.65)
                    self.assertTrue(np.all(trace.n_eff>1))
                    self.assertEqual(analyzer.sxx.dtype,np.float64)
                    self.assertEqual(analyzer.sxy.dtype,np.complex128)

    def test_low_level_coherent_transfer_is_scale_invariant_but_silence_is_invalid(self):
        rng=np.random.default_rng(20)
        x=rng.normal(0,.02,48000)
        traces=[]
        for scale in (1,1e-4):
            traces.append(Analyzer(48000,4096).push(np.column_stack((x,.5*x))*scale))
        good=(traces[0].f>100)&(traces[0].f<16000)
        np.testing.assert_allclose(traces[0].mag[good],traces[1].mag[good],atol=.001)
        quiet=Analyzer(48000,4096).push(np.zeros((16384,2)))
        self.assertTrue(np.isnan(quiet.mag).all())
        self.assertTrue(np.all(quiet.coh==0))

    def test_uncorrelated_channels_have_no_reliable_transfer(self):
        analyzer=Analyzer(48000,4096)
        rng=np.random.default_rng(19)
        for _ in range(80):trace=analyzer.push(rng.normal(0,.02,(2048,2)))
        band=(trace.f>=1000)&(trace.f<=18000)
        self.assertLess(np.mean(trace.coh[band]),.1)
        self.assertLess(np.mean(analysis_bins(trace,phase=True)[band]),.02)

    def test_correction_preserves_perfect_coherence_and_bounds(self):
        result=corrected_coherence(np.array([0.,.5,1.]),np.full(3,10.))
        self.assertEqual(result[0],0)
        self.assertEqual(result[2],1)
        self.assertTrue(0<result[1]<.5)
