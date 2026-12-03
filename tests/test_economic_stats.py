import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from api.economic_stats import economic_series
from ingest.economic_db import DDL as STATE_DDL
from ingest.economic_county import DDL as COUNTY_DDL

class EconomicSeriesTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'db.sqlite'
        with closing(sqlite3.connect(self.path)) as db:
            with db:
                db.execute(STATE_DDL);db.execute(COUNTY_DDL)
                db.execute("INSERT INTO economic_observations (source,year,region_id,series_key,metric,value,unit,raw_sha256,source_url) VALUES ('bea',2023,'US-WA','CAGDP1:1','gdp',10,'million_current_usd',?,?)",('a'*64,'https://apps.bea.gov/'))
                for i in range(1,116,2):
                    if i in (25,29,37,59,65,71,73,79,83,111):continue
                    db.execute("INSERT INTO economic_county_observations (source,year,region_id,county_fips,series_key,metric,value,unit,raw_sha256,source_url) VALUES ('bea',2023,'US-CA-NORTH',?,'CAGDP1:1','gdp',2,'million_current_usd',?,?)",('06'+f'{i:03d}','a'*64,'https://apps.bea.gov/'))
    def test_state(self):
        self.assertEqual(economic_series(self.path,'US-WA')['rows'][0]['value'],10)
    def test_complete_counties(self):
        r=economic_series(self.path,'US-CA-NORTH')['rows'][0]
        self.assertEqual(r['value'],96)
        self.assertTrue(r['complete'])
    def test_real_chained_county_gdp_is_not_added(self):
        with closing(sqlite3.connect(self.path)) as db,db:
            db.execute("UPDATE economic_county_observations SET unit='thousand_chained_2017_usd'")
        result=economic_series(self.path,'US-CA-NORTH')
        self.assertFalse(result['aggregation_available'])
        self.assertTrue(all('county_fips'in r for r in result['rows']))
    def test_missing_county_suppresses_sum(self):
        with closing(sqlite3.connect(self.path)) as db:
            with db:db.execute("DELETE FROM economic_county_observations WHERE county_fips='06001'")
        self.assertIsNone(economic_series(self.path,'US-CA-NORTH')['rows'][0]['value'])
    def test_wage_is_not_aggregated(self):
        self.assertEqual(economic_series(self.path,'US-CA-NORTH','annual_avg_weekly_wage','70:0:10')['rows'],[])
    def test_bls_requires_series(self):
        self.assertIn('series_key',economic_series(self.path,'US-WA','annual_avg_employment')['note'])
    def test_invalid_input(self):
        for region,metric in [('US-CA','gdp'),('US-WA','wrong')]:
            with self.assertRaises(ValueError):economic_series(self.path,region,metric)
