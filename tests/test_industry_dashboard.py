import sqlite3
import tempfile
import unittest
from pathlib import Path
from api.industry_dashboard import overview

class IndustryDashboardTests(unittest.TestCase):
    def test_aggregation_and_missing(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t)/'db.sqlite'
            from contextlib import closing
            with closing(sqlite3.connect(p)) as db:
                with db:
                    db.execute('CREATE TABLE cbp_county_industry (year INTEGER,county_fips TEXT,region_id TEXT,naics_code TEXT,establishments INTEGER,employment INTEGER,annual_payroll_thousands INTEGER)')
                    db.executemany('INSERT INTO cbp_county_industry VALUES (?,?,?,?,?,?,?)',[(2023,'53001','US-WA','334',3,20,1000),(2023,'53003','US-WA','334',2,None,500),(2023,'53001','US-WA','33',10,40,2000)])
            result=overview(p,year=2023,naics='334')
            wa=result['regions'][0]
            self.assertEqual(wa['establishments'],5)
            self.assertEqual(wa['employment'],20)
            self.assertEqual(wa['employment_missing'],1)
            self.assertEqual(result['regions'][1]['establishments'],None)
    def test_invalid_inputs(self):
        with self.assertRaises(ValueError): overview('x',naics='33%')
        with self.assertRaises(ValueError): overview('x',year=True)
    def test_missing_table(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'db.sqlite'
            from contextlib import closing
            with closing(sqlite3.connect(p)) as db: pass
            self.assertEqual(overview(p)['status'],'not_imported')
