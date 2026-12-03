import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from ingest.facility_unified_mart import audit, apply, query

class FullMartTests(unittest.TestCase):
    def test_full_coverage_and_idempotence(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'test.sqlite'
            with closing(sqlite3.connect(path)) as db:
                with db:
                    db.executescript('''
                    CREATE TABLE frs_national_facility(registry_id TEXT PRIMARY KEY,primary_name TEXT,street TEXT,city TEXT,county TEXT,state TEXT,postal TEXT,site_type TEXT,detail_url TEXT);
                    CREATE TABLE frs_organization_links(registry_id TEXT,group_id TEXT,affiliation_type TEXT,program_system TEXT,row_hash TEXT);
                    INSERT INTO frs_national_facility VALUES('1','Plant A','Street','City','County','WA','12345','STATIONARY','https://epa.gov');
                    INSERT INTO frs_national_facility VALUES('2','Plant B','','City','County','OR','12345','STATIONARY','https://epa.gov');
                    INSERT INTO frs_organization_links VALUES('1','G1','OWNER','RCRA','hash1');
                    INSERT INTO frs_organization_links VALUES('1','G1','OWNER','RCRA','hash1');
                    INSERT INTO frs_organization_links VALUES('1','G1','OPERATOR','RCRA','hash2');
                    ''')
            self.assertEqual(audit(path)['facilities'],2)
            self.assertEqual(apply(path)['facilities'],2)
            self.assertEqual(apply(path)['organization_links'],1)
            result=query(path,'Plant')
            self.assertEqual(result['total'],2)
            self.assertEqual(result['rows'][0]['relationship_records'],2)
            self.assertEqual(result['rows'][1]['organization_groups'],0)
    def test_missing_database(self):
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaises(FileNotFoundError): audit(Path(temp)/'missing.sqlite')
