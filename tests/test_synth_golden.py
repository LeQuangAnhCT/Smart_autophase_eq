"""Reviewed baseline outputs, not independent proof of acoustic correctness.

Generate explicitly: python tests/test_synth_golden.py --write-golden
Tests never regenerate their expected results. Review fixture changes before
accepting an intentional DSP change. Float tolerances allow printed-unit fitting
variation, while structure, statuses, polarity and metadata remain exact.
"""
import importlib.metadata
import itertools
import json
from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from smart_autophase.advisor import analysis as advisor
from smart_autophase.advisor import auto_cross
from smart_autophase.core import storage

GOLDEN = Path(__file__).with_name('fixtures') / 'synth_stage3.json'
ENVIRONMENTS = ('Outdoor / open air', 'Indoor / reflective')


def scenario_output(name):
    traces = advisor.synthetic_case(name)
    indices = np.array([1, 27, 55, 109, 218, 478, 956, 1365,
                        3004, 5461, 10923, 16384, 21845, 27306])
    captures = []
    for trace in traces:
        captures.append({
            'name': trace.name, 'role': trace.role, 'synthetic': trace.synthetic,
            'color': trace.color, 'fs': trace.fs, 'delay_samples': trace.delay_samples,
            'length': len(trace.f),
            'samples': {key: getattr(trace, key)[indices].tolist()
                        for key in ('f', 'mag', 'phase', 'coh', 'rta')},
        })
    crosses = []
    for a, b in itertools.combinations(traces, 2):
        try:
            result = auto_cross.crossover(a, b, 40, 10000)
        except ValueError as error:
            result = {'error': str(error)}
        crosses.append({'a': a.name, 'b': b.name, 'result': result})
    return {
        'captures': captures,
        'system': {env: advisor.system_report(traces, 20, 16000, 0, env, True)
                   for env in ENVIRONMENTS},
        'crossovers': crosses,
        'eq_advice': [auto_cross.eq_advice(t, 30, 16000) for t in traces],
    }


def assert_tree(test, actual, expected, path='root'):
    if isinstance(expected, dict):
        test.assertIsInstance(actual, dict, path)
        test.assertEqual(set(actual), set(expected), path)
        for key in expected:
            assert_tree(test, actual[key], expected[key], path+'.'+key)
    elif isinstance(expected, list):
        test.assertIsInstance(actual, (list, tuple), path)
        test.assertEqual(len(actual), len(expected), path)
        for index, (value, reference) in enumerate(zip(actual, expected)):
            assert_tree(test, value, reference, f'{path}[{index}]')
    elif isinstance(expected, bool) or isinstance(expected, (str, int)):
        test.assertEqual(type(actual), type(expected), path)
        test.assertEqual(actual, expected, path)
    elif isinstance(expected, float):
        # Raw curve checkpoints are tight; rounded optimizer outputs get
        # an explicit tolerance in their physical units.
        key = path.rsplit('.', 1)[-1]
        tolerance = {'frequency': .2, 'gain': .03, 'q': .03,
                     'score': .11, 'score_before': .002,
                     'score_after': .002}.get(key, 1e-7)
        test.assertAlmostEqual(actual, expected, delta=tolerance, msg=path)
    else:
        test.assertEqual(actual, expected, path)


class SyntheticGoldenTests(unittest.TestCase):
    def test_stage3_preserves_original_curves_and_pair_advice(self):
        historical=json.loads(GOLDEN.with_name('synth_v075.json').read_text(encoding='utf-8'))
        for name in advisor.SCENARIOS:
            with self.subTest(scenario=name):
                actual=scenario_output(name);old=historical['scenarios'][name]
                assert_tree(self,actual['captures'],old['captures'],name+'.captures')
                assert_tree(self,actual['crossovers'],old['crossovers'],name+'.crossovers')
                for environment in ENVIRONMENTS:
                    assert_tree(self,actual['system'][environment]['pairs'],old['system'][environment]['pairs'],name+'.pairs')
    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(GOLDEN.read_text(encoding='utf-8'))

    def test_all_thirteen_scenarios_match_frozen_baseline(self):
        self.assertEqual(len(advisor.SCENARIOS), 13)
        self.assertEqual(set(self.baseline['scenarios']), set(advisor.SCENARIOS))
        for name in advisor.SCENARIOS:
            with self.subTest(scenario=name):
                assert_tree(self, scenario_output(name), self.baseline['scenarios'][name], name)

    def test_all_synthetic_captures_survive_npz_roundtrip(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'synthetic.npz'
            for name in advisor.SCENARIOS:
                with self.subTest(scenario=name):
                    original = advisor.synthetic_case(name)
                    storage.save(path, original)
                    loaded = storage.load(path)
                    self.assertEqual(len(loaded), len(original))
                    for a, b in zip(original, loaded):
                        for field in ('f', 'mag', 'phase', 'coh', 'rta'):
                            np.testing.assert_array_equal(getattr(a, field), getattr(b, field))
                        for field in ('fs', 'delay_samples', 'name', 'color', 'role', 'synthetic'):
                            self.assertEqual(getattr(a, field), getattr(b, field))

    def test_snapshot_comparator_detects_numeric_structural_and_polarity_changes(self):
        reference = {'gain': -3., 'invert_b': False, 'filters': [100.]}
        for changed in ({'gain': -2., 'invert_b': False, 'filters': [100.]},
                        {'gain': -3., 'invert_b': True, 'filters': [100.]},
                        {'gain': -3., 'invert_b': False, 'filters': []},
                        {'gain': -3., 'filters': [100.]}):
            with self.assertRaises(AssertionError):
                assert_tree(self, changed, reference)


if __name__ == '__main__':
    if sys.argv[1:] == ['--write-golden']:
        baseline = {
            'baseline_commit': 'stage3-working-tree',
            'historical_fixture': 'synth_v075.json (unchanged)',
            'intentional_changes': 'Coherence-weighted, narrow-dip-excluding cut-only EQ. Raw SYNTH captures and pair advice must remain unchanged.',
            'purpose': 'Characterization only; not hardware or reference-analyzer validation.',
            'dependencies': {name: importlib.metadata.version(name) for name in ('numpy', 'scipy')},
            'parameters': {'lo_hz': 20, 'hi_hz': 16000, 'target_db': 0,
                           'confirmed': True, 'environments': list(ENVIRONMENTS)},
            'scenarios': {name: scenario_output(name) for name in advisor.SCENARIOS},
        }
        GOLDEN.parent.mkdir(exist_ok=True)
        GOLDEN.write_text(json.dumps(baseline, indent=2, ensure_ascii=False, allow_nan=False)+'\n', encoding='utf-8')
        print(f'Wrote {GOLDEN}; review before committing.')
    else:
        unittest.main()
