import unittest
import json
from smart_autophase.advisor.analysis import synthetic_case, SCENARIOS, pair_report, system_report

ENV='Outdoor / open air'
class AdvisorTests(unittest.TestCase):
    def test_synthetic_library(self):
        for name in SCENARIOS:
            with self.subTest(name=name):
                ts=synthetic_case(name)
                self.assertTrue(all(t.synthetic for t in ts))
                json.dumps(system_report(ts,20,16000,0,ENV,True),allow_nan=False)
    def test_aligned(self):
        a,b=synthetic_case('Full + Sub / aligned')
        r=pair_report(a,b,45,180,ENV,True)
        self.assertGreater(r['score_before'],.95)
        self.assertEqual(r['delay_a_ms']+r['delay_b_ms'],0)
    def test_delay(self):
        a,b=synthetic_case('Full + Sub / late sub')
        r=pair_report(a,b,45,180,ENV,True)
        self.assertGreater(r['score_after'],r['score_before'])
        self.assertAlmostEqual(r['delay_a_ms'],4,delta=.6)
    def test_polarity(self):
        a,b=synthetic_case('Full + Sub / polarity reversed')
        r=pair_report(a,b,45,180,ENV,True)
        self.assertTrue(r['invert_b'])
        self.assertGreater(r['score_after'],.95)
    def test_reject(self):
        a,b=synthetic_case('Full + Sub / low coherence')
        self.assertNotIn('delay_a_ms',pair_report(a,b,45,180,ENV,True))
        self.assertNotIn('delay_a_ms',pair_report(a,b,45,180,ENV,False))
        b.synthetic=False
        self.assertNotIn('delay_a_ms',pair_report(a,b,45,180,ENV,True))
    def test_cut_limits(self):
        t=synthetic_case('Monitor / reflected response')[0]
        r=system_report([t],20,12000,-3,'Indoor / reflective')['traces'][0]
        self.assertTrue(all(-3<=p['gain']<=0 and p['q']<=3 for p in r['filters']))
