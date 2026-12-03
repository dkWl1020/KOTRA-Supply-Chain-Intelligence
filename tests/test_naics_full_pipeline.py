import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from ingest.naics_full_pipeline import parse_csv, parse_census_metadata, run

class NAICSFullTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.db=Path(self.temp.name)/'db.sqlite'
        with closing(sqlite3.connect(self.db)) as db:
            with db:
                db.execute('CREATE TABLE epa_facility_candidates(candidate_id TEXT PRIMARY KEY,name TEXT,region_id TEXT)')
                db.execute('CREATE TABLE epa_facility_classification(candidate_id TEXT PRIMARY KEY,naics_primary TEXT,naics_all TEXT,sector TEXT)')
                db.executemany('INSERT INTO epa_facility_candidates VALUES(?,?,?)', [('a','A','US-WA'),('b','B','US-AK')])
                db.executemany('INSERT INTO epa_facility_classification VALUES(?,?,?,?)', [('a','311710','311710,447110','mixed'),('b','334413','334413','manufacturing')])
        self.ref=Path(self.temp.name)/'reference.csv'
        self.ref.write_text('code,title\n311710,Seafood Product Preparation and Packaging\n447110,Gasoline Stations with Convenience Stores\n334413,Semiconductor and Related Device Manufacturing\n',encoding='utf-8')
    def tearDown(self):
        self.temp.cleanup()
    def test_csv_and_metadata(self):
        self.assertEqual(len(parse_csv(self.ref.read_bytes())),3)
        raw=json.dumps({'values':{'item':{'311710':'Seafood','334413':{'label':'Semiconductor'}}}}).encode()
        self.assertEqual(len(parse_census_metadata(raw)),2)
        with self.assertRaises(ValueError):parse_census_metadata(b'{"values":{}}')
    def test_import_idempotent_and_readonly(self):
        args={'reference':self.ref,'source_url':'https://www.census.gov/naics/'}
        self.assertEqual(run(self.db,**args)['primary_title_coverage'],2)
        self.assertEqual(run(self.db,apply=True,**args)['status'],'imported')
        self.assertEqual(run(self.db,apply=True,**args)['facility_naics_links'],3)
        with closing(sqlite3.connect(self.db)) as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM epa_facility_naics_labels').fetchone()[0],3)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM epa_facility_candidates').fetchone()[0],2)
            self.assertEqual(db.execute("SELECT industry_title FROM epa_facility_industry_enriched WHERE candidate_id='a'").fetchone()[0],'Seafood Product Preparation and Packaging')
        self.assertEqual(run(self.db)['primary_title_coverage'],2)
    def test_bad_source_and_vintage(self):
        with self.assertRaises(ValueError):run(self.db,reference=self.ref,source_url='http://example.com')
        with self.assertRaises(ValueError):run(self.db,vintage='2022')
        with self.assertRaises(ValueError):parse_csv(b'code,title\n311710,Seafood\n311710,Other\n')
if __name__=='__main__':unittest.main()
