import csv
import io
import sqlite3
import tempfile
import unittest
import zipfile
from pathlib import Path
from contextlib import closing
from ingest.frs_national_combined import run, TABLES

class NationalFRSTests(unittest.TestCase):
    def test_preview_apply_and_idempotence(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp); dbpath=root/'db.sqlite'; zippath=root/'national_combined.zip'
            with closing(sqlite3.connect(dbpath)) as db:
                db.execute('CREATE TABLE epa_facility_candidates(candidate_id TEXT PRIMARY KEY)')
                db.execute('CREATE TABLE epa_facility_metadata(candidate_id TEXT,registry_id TEXT)')
                db.execute("INSERT INTO epa_facility_metadata VALUES ('EPA-1','110000000001')")
                db.commit()
            with zipfile.ZipFile(zippath,'w') as z:
                for filename,(kind,columns) in TABLES.items():
                    output=io.StringIO(); writer=csv.DictWriter(output,fieldnames=columns); writer.writeheader()
                    row={c:'' for c in columns}; row['REGISTRY_ID']='110000000001'
                    if kind=='facility': row.update(PRIMARY_NAME='Test Facility',LOCATION_ADDRESS='100 Main St',STATE_CODE='WA')
                    if kind=='organization': row.update(ORG_NAME='Test Org',AFFILIATION_TYPE='RELATED')
                    writer.writerow(row)
                    z.writestr(filename,output.getvalue())
            preview=run(zippath,dbpath)
            self.assertEqual(preview['matched_facilities'],1)
            self.assertEqual(preview['with_street_address'],1)
            with closing(sqlite3.connect(dbpath)) as db:
                self.assertFalse(db.execute("SELECT 1 FROM sqlite_master WHERE name='frs_national_facility'").fetchone())
            self.assertEqual(run(zippath,dbpath,True)['status'],'imported')
            self.assertEqual(run(zippath,dbpath,True)['status'],'imported')
            with closing(sqlite3.connect(dbpath)) as db:
                self.assertEqual(db.execute('SELECT COUNT(*) FROM frs_national_facility').fetchone()[0],1)
                self.assertEqual(db.execute('SELECT COUNT(*) FROM frs_national_related').fetchone()[0],6)
    def test_missing_registry_mapping(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp); db=root/'db.sqlite'; z=root/'a.zip'
            with closing(sqlite3.connect(db)) as conn:
                conn.execute('CREATE TABLE epa_facility_candidates(candidate_id TEXT)')
            with zipfile.ZipFile(z,'w') as archive:
                archive.writestr('NATIONAL_FACILITY_FILE.CSV','REGISTRY_ID\n')
            with self.assertRaises(ValueError): run(z,db)

if __name__=='__main__': unittest.main()
