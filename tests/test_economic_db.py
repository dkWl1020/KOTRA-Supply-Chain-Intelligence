import csv
import hashlib
import io
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from ingest.economic_db import archived_rows, import_economic
from ingest.raw_import import ingest_file


class EconomicDBTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root/'runtime').mkdir()
        self.db = self.root/'runtime'/'kotra.sqlite'
        with closing(sqlite3.connect(self.db)):
            pass

    def archive(self, name, source, body, url):
        path = self.root/name
        path.write_bytes(body)
        ingest_file(path, root=self.root, source_id=source, source_url=url)

    def test_bea_import_and_idempotence(self):
        body = json.dumps({'BEAAPI': {'Results': {'Data': [
            {'TimePeriod':'2023','GeoFIPS':'53000','LineCode':'1','DataValue':'123,456'}]}}}).encode()
        self.archive('bea_2023_WA.json','BEA-REGIONAL-GDP',body,
                     'https://apps.bea.gov/api/data/?method=GetData')
        self.assertEqual(import_economic(root=self.root)['records'],1)
        self.assertEqual(import_economic(root=self.root,apply=True)['status'],'imported')
        import_economic(root=self.root,apply=True)
        with closing(sqlite3.connect(self.db)) as conn:
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM economic_observations').fetchone()[0],1)
            self.assertEqual(conn.execute('SELECT value FROM economic_observations').fetchone()[0],123456)

    def test_bls_series_and_california_exclusion(self):
        text = ('area_fips,year,annual_avg_emplvl,industry_code,own_code,agglvl_code,annual_avg_wkly_wage\n'
                '53000,2023,100,10,0,50,800\n53000,2023,200,20,0,50,900\n')
        self.archive('bls_2023_WA.csv','BLS-QCEW',text.encode(),
                     'https://data.bls.gov/cew/data/api/2023/a/area/53000.csv')
        self.archive('bls_2023_CA.csv','BLS-QCEW',text.replace('53000','06000').encode(),
                     'https://data.bls.gov/cew/data/api/2023/a/area/06000.csv')
        result=import_economic(root=self.root,apply=True)
        self.assertEqual(result['skipped_california_archives'],1)
        self.assertEqual(result['records'],4)
        with closing(sqlite3.connect(self.db)) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM economic_observations WHERE region_id='US-CA-NORTH'").fetchone()[0],0)

    def test_corrupt_archive_fails_closed(self):
        self.archive('bea_2023_WA.json','BEA-REGIONAL-GDP',b'{}','https://apps.bea.gov/api/data/')
        with self.assertRaises(ValueError):
            import_economic(root=self.root,apply=True)
        with closing(sqlite3.connect(self.db)) as conn:
            self.assertFalse(conn.execute("SELECT name FROM sqlite_master WHERE name='economic_observations'").fetchone())

    def test_no_data(self):
        self.assertEqual(import_economic(root=self.root)['status'],'no_data')


if __name__=='__main__':
    unittest.main()
