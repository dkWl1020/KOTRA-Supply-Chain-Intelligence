import csv
import sqlite3
import tempfile
import unittest
from pathlib import Path
from contextlib import closing
from ingest.epa_facility_search import search, normalize_name


class SearchTests(unittest.TestCase):
    def test_search_and_exact_name_match(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with closing(sqlite3.connect(root/'db.sqlite')) as db:
                with db:
                    db.execute('CREATE TABLE epa_facility_candidates (candidate_id TEXT, name TEXT, region_id TEXT, latitude REAL, longitude REAL, address TEXT, source_url TEXT, status TEXT, manufacturing_confirmed INTEGER)')
                    db.executemany('INSERT INTO epa_facility_candidates VALUES (?,?,?,?,?,?,?,?,?)', [
                        ('A','ACME, INC.','US-WA',None,None,'','https://epa.gov','auto_validated',0),
                        ('B','OTHER','US-OR',None,None,'','https://epa.gov','auto_validated',0)])
            with (root/'companies.csv').open('w',newline='') as f:
                w=csv.writer(f); w.writerow(['company_id','name_en']); w.writerow(['CO1','Acme Inc'])
            with (root/'facilities.csv').open('w',newline='') as f:
                w=csv.writer(f); w.writerow(['facility_id','facility_name'])
            result=search(root/'db.sqlite',region='US-WA',query='ACME',data_dir=root)
            self.assertEqual(result['total'],1)
            self.assertEqual(result['rows'][0]['possible_curated_matches'][0]['id'],'CO1')
            self.assertFalse(result['rows'][0]['match_verified'])
    def test_bad_inputs(self):
        with self.assertRaises(ValueError): search('unused',region='US-CA')
        with self.assertRaises(ValueError): search('unused',limit=0)
        self.assertEqual(normalize_name(' A.B '),'a b')

if __name__ == '__main__': unittest.main()
