import csv
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from contextlib import closing
from ingest.raw_import import ingest_file
from ingest.census_db import import_census, query


class CensusDBTests(unittest.TestCase):
    def test_missing_manifest(self):
        with tempfile.TemporaryDirectory() as temp:
            self.assertEqual(import_census(root=temp, apply=True)['status'], 'no_data')

    def test_import_and_idempotence(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'runtime').mkdir()
            with closing(sqlite3.connect(root / 'runtime' / 'kotra.sqlite')) as conn:
                conn.execute('CREATE TABLE untouched (id INTEGER PRIMARY KEY)')
                conn.execute('INSERT INTO untouched VALUES (1)')
                conn.commit()
            payload = json.dumps([['NAME','B01003_001E','B19013_001E','state','county'],
                                  ['Test County','123','456','53','001']]).encode()
            raw = root / 'acs5_2024_WA.json'
            raw.write_bytes(payload)
            ingest_file(raw, root=root, source_id='CENSUS-ACS5',
                        source_url='https://api.census.gov/data/2024/acs/acs5?get=NAME')
            self.assertEqual(import_census(root=root)['records'], 1)
            self.assertEqual(import_census(root=root, apply=True)['status'], 'imported')
            self.assertEqual(import_census(root=root, apply=True)['records'], 1)
            rows = query(root=root, region='US-WA', year=2024)
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]['population'], 123)
            self.assertEqual(rows[0]['verification_status'], 'unverified')
            with closing(sqlite3.connect(root / 'runtime' / 'kotra.sqlite')) as conn:
                self.assertEqual(conn.execute('SELECT COUNT(*) FROM untouched').fetchone()[0], 1)

    def test_tamper_fails(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            raw = root / 'acs5_2024_WA.json'
            raw.write_text('[]')
            result = ingest_file(raw, root=root, source_id='CENSUS-ACS5',
                                 source_url='https://api.census.gov/data/2024/acs/acs5')
            (root / 'data' / 'raw' / 'objects' / (result['sha256'] + '.json')).write_text('tampered')
            with self.assertRaises(ValueError):
                import_census(root=root)
