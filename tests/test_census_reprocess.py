import io
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from ingest.census_acs import collect
from ingest.census_reprocess import reprocess


class Response(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


class CensusReprocessTests(unittest.TestCase):
    def test_dry_run_apply_and_idempotence(self):
        with tempfile.TemporaryDirectory() as folder:
            payload = json.dumps([['NAME','B01003_001E','B19013_001E','state','county'],
                                  ['Alameda','100','50000','06','001'],
                                  ['Sacramento','200','60000','06','067'],
                                  ['Los Angeles','300','70000','06','037']]).encode()
            collect(root=folder, year=2024, states=['CA'], opener=lambda *a, **k: Response(payload))
            before = reprocess(root=folder)
            self.assertEqual(before['results'][0]['county_count'], 2)
            with closing(sqlite3.connect(Path(folder)/'runtime'/'raw_imports.sqlite')) as db:
                count = db.execute('SELECT COUNT(*) FROM raw_imports').fetchone()[0]
            self.assertEqual(count, 2)
            first = reprocess(root=folder, dry_run=False)
            self.assertEqual(first['results'][0]['import_status'], 'duplicate')
            second = reprocess(root=folder, dry_run=False)
            self.assertEqual(second['results'][0]['import_status'], 'duplicate')
            with closing(sqlite3.connect(Path(folder)/'runtime'/'raw_imports.sqlite')) as db:
                self.assertEqual(db.execute('SELECT COUNT(*) FROM raw_imports').fetchone()[0], 2)

    def test_tampered_raw_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            payload = json.dumps([['NAME','B01003_001E','B19013_001E','state','county'],
                                  ['Laramie','100','50000','56','021']]).encode()
            result = collect(root=folder, year=2024, states=['WY'], opener=lambda *a, **k: Response(payload))
            stored = Path(folder) / result[0]['raw']['stored_path']
            stored.write_bytes(b'bad')
            with self.assertRaisesRegex(ValueError, 'integrity'):
                reprocess(root=folder)

    def test_missing_manifest_is_no_data(self):
        with tempfile.TemporaryDirectory() as folder:
            result = reprocess(root=folder)
            self.assertEqual(result['status'], 'no_data')
            self.assertEqual(result['sources'], 0)
            self.assertEqual(reprocess(root=folder, dry_run=False)['status'], 'no_data')
            self.assertFalse((Path(folder) / 'runtime' / 'raw_imports.sqlite').exists())

    def test_empty_manifest(self):
        with tempfile.TemporaryDirectory() as folder:
            from ingest.raw_import import _connect
            db = _connect(Path(folder)/'runtime'/'raw_imports.sqlite')
            db.close()
            self.assertEqual(reprocess(root=folder)['sources'], 0)


if __name__ == '__main__':
    unittest.main()
