import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from urllib.request import Request
from ingest.economic_county import collect, import_counties, _count_rows

class Response:
    def __init__(self,payload): self.payload=payload
    def __enter__(self): return self
    def __exit__(self,*args): return False
    def read(self,n): return self.payload[:n]

class CountyTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        (self.root/'runtime').mkdir()
        self.db=self.root/'runtime'/'kotra.sqlite'
        with closing(sqlite3.connect(self.db)): pass

    def test_bea_county_and_idempotence(self):
        payload=json.dumps({'BEAAPI':{'Results':{'Data':[{'TimePeriod':'2023','GeoFips':'06001','LineCode':'1','DataValue':'12,000'}]}}}).encode()
        import os
        from unittest.mock import patch
        with patch.dict(os.environ,{'BEA_API_KEY':'test-only'}):
            def opener(req,timeout):
                self.assertIsInstance(req,Request)
                self.assertIn('UserID=',req.full_url)
                return Response(payload)
            collect(root=self.root,source='bea',year=2023,counties=['001'],opener=opener)
        self.assertEqual(import_counties(root=self.root)['records'],1)
        self.assertEqual(import_counties(root=self.root,apply=True)['status'],'imported')
        import_counties(root=self.root,apply=True)
        with closing(sqlite3.connect(self.db)) as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM economic_county_observations').fetchone()[0],1)
            self.assertEqual(db.execute('SELECT value FROM economic_county_observations').fetchone()[0],12000)

    def test_bls_county_series(self):
        payload=('area_fips,year,industry_code,own_code,agglvl_code,annual_avg_emplvl,annual_avg_wkly_wage\n'
                 '06001,2023,10,0,70,123,800\n').encode()
        collect(root=self.root,source='bls',year=2023,counties=['001'],opener=lambda req,timeout:Response(payload))
        self.assertEqual(import_counties(root=self.root,apply=True)['records'],2)

    def test_reject_outside_boundary_and_wrong_geo(self):
        with self.assertRaises(ValueError):
            collect(root=self.root,source='bls',year=2023,counties=['037'])
        bad=('area_fips,year,industry_code,own_code,agglvl_code,annual_avg_emplvl,annual_avg_wkly_wage\n'
             '06003,2023,10,0,70,123,800\n').encode()
        with self.assertRaises(ValueError):
            _count_rows(bad,'bls',2023,'001')

    def test_no_data(self):
        self.assertEqual(import_counties(root=self.root)['status'],'no_data')

if __name__=='__main__': unittest.main()
