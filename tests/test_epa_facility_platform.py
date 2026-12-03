import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from ingest.epa_facility_platform import query, summary

class FacilityPlatformTests(unittest.TestCase):
    def test_search_filters_and_summary(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / 'test.sqlite'
            with closing(sqlite3.connect(p)) as db:
                with db:
                    db.execute('''CREATE TABLE epa_facility_candidates (
                        candidate_id TEXT, name TEXT, region_id TEXT, latitude REAL, longitude REAL,
                        address TEXT, source_url TEXT, status TEXT, manufacturing_confirmed INTEGER)''')
                    db.executemany('INSERT INTO epa_facility_candidates VALUES (?,?,?,?,?,?,?,?,?)', [
                        ('a','Micron Technology','US-ID',43.6,-116.2,'','https://epa.gov','auto_validated',0),
                        ('b','100% Fabrication','US-WA',None,None,'','https://epa.gov','needs_review',0)])
            self.assertEqual(summary(p)['total'], 2)
            self.assertEqual(query(p, region='US-ID')['total'], 1)
            self.assertEqual(query(p, name='100%')['total'], 1)
            self.assertEqual(query(p, has_coordinates=True)['total'], 1)
            self.assertEqual(query(p, bbox=(-117,43,-115,44))['total'], 1)
            self.assertFalse(query(p)['rows'][0]['manufacturing_verified'])
    def test_invalid_input_and_missing_db(self):
        with self.assertRaises(ValueError): query('none.sqlite', limit=0)
        with self.assertRaises(ValueError): query('none.sqlite', region='US-CA')
        with self.assertRaises(FileNotFoundError): summary('missing_does_not_exist.sqlite')

if __name__ == '__main__': unittest.main()
