import csv
import hashlib
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from ingest.bls_historical_db import import_history

class HistoricalDBTests(unittest.TestCase):
    def test_empty(self):
        with tempfile.TemporaryDirectory() as t:
            self.assertEqual(import_history(root=t)['status'],'no_data')

    def test_import_and_idempotence(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)
            objects=root/'data/raw/objects'
            objects.mkdir(parents=True)
            (root/'runtime').mkdir()
            (root/'runtime/kotra.sqlite').touch()
            data='year,area_fips,agglvl_code,own_code,industry_code,annual_avg_emplvl,annual_avg_wkly_wage\n2010,06001,70,5,10,100,200\n'
            raw=data.encode()
            digest=hashlib.sha256(raw).hexdigest()
            path=objects/digest
            path.write_bytes(raw)
            with closing(sqlite3.connect(root/'runtime/raw_imports.sqlite')) as db:
                db.execute('CREATE TABLE raw_imports(sha256 TEXT,original_filename TEXT,stored_path TEXT,first_source_id TEXT,first_source_url TEXT)')
                db.execute('INSERT INTO raw_imports VALUES (?,?,?,?,?)',(digest,'bls_historical_2010_06001.csv',str(path.relative_to(root)),'BLS-QCEW-HISTORICAL-EXTRACT','https://data.bls.gov/cew/data/files/2010/csv/2010_annual_by_area.zip'))
                db.commit()
            self.assertEqual(import_history(root=root)['records'],2)
            self.assertEqual(import_history(root=root,apply=True)['status'],'imported')
            self.assertEqual(import_history(root=root,apply=True)['records'],2)
            with closing(sqlite3.connect(root/'runtime/kotra.sqlite')) as db:
                self.assertEqual(db.execute('SELECT COUNT(*) FROM bls_historical_observations').fetchone()[0],2)
                self.assertEqual(db.execute('SELECT DISTINCT region_id FROM bls_historical_observations').fetchone()[0],'US-CA-NORTH')

if __name__=='__main__': unittest.main()
