import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from ingest.epa_facility_platform import map_points

class MapPointsTests(unittest.TestCase):
    def test_all_matching_rows_and_region(self):
        with tempfile.TemporaryDirectory() as tmp:
            dbpath = Path(tmp) / 'test.sqlite'
            with closing(sqlite3.connect(dbpath)) as db:
                with db:
                    db.execute('CREATE TABLE epa_facility_candidates (candidate_id TEXT, name TEXT, region_id TEXT, latitude REAL, longitude REAL)')
                    db.executemany('INSERT INTO epa_facility_candidates VALUES (?,?,?,?,?)', [
                        ('EPA-'+'a'*16,'ABC Factory','US-WA',47,-122),
                        ('EPA-'+'b'*16,'ABC Plant','US-WA',48,-121),
                        ('EPA-'+'c'*16,'ABC Factory','US-OR',45,-123),
                        ('EPA-'+'d'*16,'ABC Missing','US-WA',None,None)])
            result = map_points(dbpath, region='US-WA', name='ABC')
            self.assertEqual(result['total_geocoded_matches'],2)
            self.assertEqual(len(result['rows']),2)
            self.assertFalse(result['truncated'])
    def test_rejects_invalid_region(self):
        with self.assertRaises(ValueError):
            map_points('missing.sqlite',region='US-INVALID')
