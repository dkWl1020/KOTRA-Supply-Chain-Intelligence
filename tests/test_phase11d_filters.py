import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from ingest.epa_facility_platform import query, map_points

class Phase11DFilterTests(unittest.TestCase):
    def test_list_map_same_classification(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'db.sqlite'
            with closing(sqlite3.connect(path)) as db:
                db.executescript('''
                CREATE TABLE epa_facility_candidates(candidate_id TEXT,name TEXT,region_id TEXT,latitude REAL,longitude REAL,address TEXT,source_url TEXT,status TEXT,manufacturing_confirmed INTEGER);
                CREATE TABLE epa_facility_metadata(candidate_id TEXT,registry_id TEXT,county_fips TEXT,naics_codes TEXT,epa_object_id TEXT,address TEXT);
                CREATE TABLE frs_facility_enrichment(registry_id TEXT,industry_status TEXT);
                ''')
                for i,(rid,code,kind) in enumerate([('R1','334','manufacturing_naics'),('R2','111','other_naics'),('R3','','unknown'),('R4','311','mixed_naics')]):
                    cid='EPA-'+str(i)*16
                    db.execute('INSERT INTO epa_facility_candidates VALUES (?,?,?,?,?,?,?,?,?)',(cid,'Facility','US-WA',47.,-122.,'Address','https://epa.gov','needs_review',0))
                    db.execute('INSERT INTO epa_facility_metadata VALUES (?,?,?,?,?,?)',(cid,rid,'',code,None,'Address'))
                    db.execute('INSERT INTO frs_facility_enrichment VALUES (?,?)',(rid,kind))
                db.commit()
            for category,expected in [('related',2),('other',1),('unknown',1)]:
                self.assertEqual(query(path,manufacturing=category)['total'],expected)
                self.assertEqual(map_points(path,manufacturing=category)['total_geocoded_matches'],expected)
            with self.assertRaises(ValueError):
                query(path,manufacturing='bad')

    def test_legacy_no_enrichment(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'db.sqlite'
            with closing(sqlite3.connect(path)) as db:
                db.execute('CREATE TABLE epa_facility_candidates(candidate_id TEXT,name TEXT,region_id TEXT,latitude REAL,longitude REAL,address TEXT,source_url TEXT,status TEXT,manufacturing_confirmed INTEGER)')
                db.commit()
            self.assertEqual(query(path,manufacturing='related')['total'],0)
            self.assertEqual(map_points(path,manufacturing='related')['total_geocoded_matches'],0)
