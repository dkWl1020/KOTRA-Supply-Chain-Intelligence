import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from api.industry_region_intelligence import overview

class IndustryRegionTests(unittest.TestCase):
    def test_disjoint_two_digit_codes_and_suppression(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'test.sqlite'
            with closing(sqlite3.connect(p)) as db:
                db.execute('CREATE TABLE cbp_county_industry (year INTEGER, county_fips TEXT, region_id TEXT, naics_code TEXT, establishments INTEGER, employment INTEGER)')
                db.executemany('INSERT INTO cbp_county_industry VALUES (?,?,?,?,?,?)',[
                    (2023,'53001','US-WA','33',5,20),
                    (2023,'53001','US-WA','334',10,100),
                    (2023,'53003','US-WA','33',2,None),
                    (2023,'41001','US-OR','33',3,12)])
                db.commit()
            r=overview(p,year=2023)
            sector=next(x for x in r['sectors'] if x['code']=='33')
            self.assertEqual(sector['establishments'],10)
            self.assertEqual(sector['employment'],32)
            self.assertEqual(sector['missing_employment'],1)
            self.assertEqual(overview(p,region='US-WA')['sectors'][0]['establishments'],7)
    def test_validation_and_missing_db(self):
        with self.assertRaises(ValueError):overview('missing',region='INVALID')
        with self.assertRaises(ValueError):overview('missing',year=True)
        self.assertEqual(overview('/no/such/file')['status'],'not_available')
