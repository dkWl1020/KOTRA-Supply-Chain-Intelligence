import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from ingest.economic_deduplication import series
from ingest.economic_db import DDL as STATE
from ingest.economic_county import DDL as COUNTY
from ingest.bls_historical_db import DDL as HIST

class DedupTests(unittest.TestCase):
    def test_prefer_modern_exact_key_and_preserve_other_history(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'db.sqlite'
            with closing(sqlite3.connect(p)) as db:
                with db:
                    for ddl in (STATE,COUNTY,HIST): db.execute(ddl)
                    db.execute('INSERT INTO economic_observations VALUES (?,?,?,?,?,?,?,?,?,?)',
                               ('bls',2020,'US-WA','50:0:10','annual_avg_employment',10,'jobs','a'*64,'https://data.bls.gov','unverified'))
                    for year,industry,value in [(2020,'10',11),(2019,'10',9),(2020,'20',20)]:
                        db.execute('INSERT INTO bls_historical_observations VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)',
                                   (year,'53000','US-WA','50','0',industry,'0','annual_avg_employment',value,'jobs','b'*64,'https://data.bls.gov','unverified'))
            rows=series(p,'US-WA',year=2020)
            self.assertEqual(len(rows),2)
            self.assertEqual({r['series_key']:r['value'] for r in rows},{'50:0:10':10,'50:0:20':20})
            self.assertEqual(series(p,'US-WA',year=2019)[0]['selected_source'],'historical')

    def test_county_and_state_not_confused(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'db.sqlite'
            with closing(sqlite3.connect(p)) as db:
                with db:
                    for ddl in (STATE,COUNTY,HIST): db.execute(ddl)
                    db.execute('INSERT INTO economic_county_observations VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                               ('bls',2020,'US-CA-NORTH','06001','70:0:10','annual_avg_employment',42,'jobs','a'*64,'https://data.bls.gov','unverified'))
                    db.execute('INSERT INTO bls_historical_observations VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)',
                               (2020,'06001','US-CA-NORTH','70','0','10','0','annual_avg_employment',42,'jobs','b'*64,'https://data.bls.gov','unverified'))
            rows=series(p,'US-CA-NORTH',year=2020)
            self.assertEqual(len(rows),1)
            self.assertEqual(rows[0]['selected_source'],'modern')

    def test_validation(self):
        with self.assertRaises(ValueError): series('missing.sqlite','BAD')
