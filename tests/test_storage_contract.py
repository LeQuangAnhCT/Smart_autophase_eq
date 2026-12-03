"""Current NPZ/CSV contracts, including explicitly named stage-2 limitations."""
import csv
import json
import io
from pathlib import Path
import tempfile
import unittest
import zipfile
from unittest.mock import patch

import numpy as np

from smart_autophase.core.cross_import import load_captures
from smart_autophase.core.dsp import Trace
from smart_autophase.core import storage

FIELDS = ['frequency_hz', 'magnitude_db', 'phase_deg', 'coherence', 'rta_dbfs',
          'measurement_delay_samples', 'sample_rate']


class StorageContractTests(unittest.TestCase):
    def test_oversized_npy_header_is_rejected_before_array_materialization(self):
        header=io.BytesIO()
        np.lib.format.write_array_header_1_0(header,{
            'descr':'<f8','fortran_order':False,'shape':(1000000000,)})
        path=self.directory/'hostile.npz'
        with zipfile.ZipFile(path,'w') as archive:
            archive.writestr('0_f.npy',header.getvalue())
        with patch('smart_autophase.core.storage.np.load',side_effect=AssertionError('Must reject before np.load')):
            with self.assertRaisesRegex(ValueError,'Invalid trace arrays'):
                storage.load(path)

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        f = np.arange(32, dtype=float)*100
        self.trace = Trace(f, f*0, f*0, f*0+.9, f*0-60, 48000, 137,
                           'Đường đo – 日本 🎵', '#123456', 'Sub', True)

    def write_npz(self, **updates):
        t = self.trace
        metadata = {'version': 1, 'traces': [{
            'name': t.name, 'color': t.color, 'fs': t.fs,
            'delay_samples': t.delay_samples, 'role': t.role, 'synthetic': t.synthetic}]}
        arrays = {f'0_{key}': getattr(t, key) for key in ('f', 'mag', 'phase', 'coh', 'rta')}
        arrays['metadata'] = np.array(json.dumps(metadata))
        arrays.update(updates)
        path = self.directory/'input.npz'
        np.savez_compressed(path, **arrays)
        return path

    def write_csv(self, rows=None, fields=FIELDS):
        path = self.directory/'Đường đo.csv'
        if rows is None:
            rows = [[100*i, 0, 0, .9, -60, 137, 48000] for i in range(32)]
        with path.open('w', encoding='utf-8-sig', newline='') as handle:
            writer = csv.writer(handle)
            writer.writerow(fields)
            writer.writerows(rows)
        return path

    def test_unicode_and_missing_measurement_bins_roundtrip(self):
        self.trace.mag[3] = np.nan
        self.trace.phase[3] = np.nan
        path = self.directory/'Phiên đo 日本.npz'
        storage.save(path, [self.trace])
        loaded = storage.load(path)[0]
        self.assertEqual(loaded.name, self.trace.name)
        self.assertEqual((loaded.role, loaded.synthetic, loaded.delay_samples), ('Sub', True, 137))
        np.testing.assert_array_equal(loaded.mag, self.trace.mag)

    def test_legacy_v1_without_role_and_synthetic_uses_defaults(self):
        path = self.write_npz()
        with np.load(path, allow_pickle=False) as archive:
            metadata = json.loads(str(archive['metadata']))
        del metadata['traces'][0]['role']
        del metadata['traces'][0]['synthetic']
        path = self.write_npz(metadata=np.array(json.dumps(metadata)))
        loaded = storage.load(path)[0]
        self.assertEqual((loaded.role, loaded.synthetic), ('Other', False))

    def test_unsupported_versions_and_missing_fields_fail(self):
        for version in (0, 3, 999):
            with self.subTest(version=version):
                path = self.write_npz(metadata=np.array(json.dumps({'version': version, 'traces': []})))
                with self.assertRaisesRegex(ValueError, 'Unsupported project'):
                    storage.load(path)
        with self.assertRaises(KeyError):
            storage.load(self.write_npz(metadata=np.array('{}')))
        np.savez_compressed(self.directory/'missing.npz', metadata='{"version":1,"traces":[{}]}')
        with self.assertRaises(KeyError):
            storage.load(self.directory/'missing.npz')

    def test_corrupt_archive_and_json_are_rejected(self):
        path = self.directory/'broken.npz'
        path.write_bytes(b'not an NPZ')
        with self.assertRaises(ValueError):
            storage.load(path)
        with self.assertRaises(json.JSONDecodeError):
            storage.load(self.write_npz(metadata=np.array('{broken')))

    def test_shape_frequency_order_and_sample_limit(self):
        for updates in ({'0_phase': np.zeros(3)}, {'0_f': np.zeros(32)},
                        {'0_f': np.full(32, np.nan)}):
            with self.subTest(fields=list(updates)):
                with self.assertRaisesRegex(ValueError, 'Invalid trace arrays'):
                    storage.load(self.write_npz(**updates))
        long_arrays = {f'0_{key}': np.arange(100001, dtype=float)
                       for key in ('f', 'mag', 'phase', 'coh', 'rta')}
        with self.assertRaisesRegex(ValueError, 'Invalid trace arrays'):
            storage.load(self.write_npz(**long_arrays))
        metadata = {'version': 1, 'traces': [{}]*201}
        with self.assertRaisesRegex(ValueError, 'Unsupported project'):
            storage.load(self.write_npz(metadata=np.array(json.dumps(metadata))))

    def test_pickle_objects_are_not_loaded(self):
        path = self.write_npz(metadata=np.array({'version': 1}, dtype=object))
        with self.assertRaisesRegex(ValueError, 'Object arrays'):
            storage.load(path)

    def test_failed_atomic_replace_preserves_previous_project_and_removes_temp(self):
        path = self.directory/'session.npz'
        storage.save(path, [self.trace])
        before = path.read_bytes()
        with patch('smart_autophase.core.storage.os.replace', side_effect=PermissionError('file locked')):
            with self.assertRaises(PermissionError):
                storage.save(path, [])
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(set(self.directory.iterdir()), {path})

    def test_csv_utf8_bom_and_numeric_capture(self):
        trace = load_captures(self.write_csv())[0]
        self.assertEqual(trace.name, 'Đường đo')
        self.assertEqual((trace.fs, trace.delay_samples), (48000, 137))
        np.testing.assert_array_equal(trace.f, self.trace.f)

    def test_legacy_npz_and_csv_keep_missing_transfer_bins(self):
        self.trace.mag[3] = np.nan
        self.trace.phase[3] = np.nan
        rows = [[100*i, 'nan' if i == 3 else 0, 'nan' if i == 3 else 0,
                 .3 if i == 3 else .9, -60, 137, 48000] for i in range(32)]
        for path in (self.write_npz(), self.write_csv(rows)):
            with self.subTest(format=path.suffix):
                trace = load_captures(path)[0]
                self.assertTrue(np.isnan(trace.mag[3]))
                self.assertTrue(np.isnan(trace.phase[3]))
                self.assertTrue(np.isfinite(trace.mag[4]))
                self.assertIsNone(trace.snr_db)

    def test_csv_missing_fields_bad_values_and_metadata(self):
        with self.assertRaises(ValueError):
            load_captures(self.write_csv([], FIELDS[:2]))
        with self.assertRaisesRegex(ValueError, 'Insufficient'):
            load_captures(self.write_csv([]))
        for column, value in ((0, -1), (3, 2), (3, float('nan')),
                              (5, .5), (5, 999999), (6, 12345), (6, float('nan')),
                              (1, 'not a number')):
            with self.subTest(column=column, value=value):
                rows = [[100*i, 0, 0, .9, -60, 137, 48000] for i in range(32)]
                rows[0][column] = value
                with self.assertRaises(ValueError):
                    load_captures(self.write_csv(rows))

    def test_csv_size_and_row_limits(self):
        path = self.write_csv()
        # Mock stat at the OS boundary; do not allocate a 50 MB fixture.
        with patch.object(Path, 'stat') as stat:
            stat.return_value.st_size = 50*1024*1024+1
            with self.assertRaisesRegex(ValueError, '50 MB'):
                load_captures(path)
        rows = ([i, 0, 0, .9, -60, 0, 192000] for i in range(100001))
        with self.assertRaisesRegex(ValueError, 'Too many'):
            load_captures(self.write_csv(rows))

    def test_npz_rejects_invalid_metadata_before_exposing_a_trace(self):
        self.trace.fs = 0
        self.trace.delay_samples = 999999
        self.trace.coh[:] = 2
        with self.assertRaises(ValueError):
            storage.load(self.write_npz())

    def test_known_limitation_csv_has_no_synthetic_provenance(self):
        # Current format carries neither role nor SYNTH flag; do not treat as safe.
        trace = load_captures(self.write_csv())[0]
        self.assertEqual((trace.role, trace.synthetic), ('Other', False))
        self.assertFalse(trace.source_known)
        from smart_autophase.advisor.analysis import trace_report
        with self.assertRaisesRegex(ValueError, 'CSV_PROVENANCE'):
            trace_report(trace, 20, 1000, 0, 'Outdoor / open air')


if __name__ == '__main__':
    unittest.main()
