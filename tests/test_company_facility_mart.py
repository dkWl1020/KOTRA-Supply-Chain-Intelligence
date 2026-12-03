import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from ingest.company_facility_mart import audit, apply, query

class MartTests(unittest.TestCase):
    def test_dedup_and_reapply(self):
        with tempfile.TemporaryDirectory() as t:
            path=Path(t)/'db.sqlite'
            with closing(sqlite3.connect(path)) as db:
                db.executescript('''
                CREATE TABLE curated_frs_match_candidates(company_id TEXT,group_id TEXT,match_status TEXT,match_basis TEXT);
                CREATE TABLE frs_organization_links(group_id TEXT,registry_id TEXT,affiliation_type TEXT,program_system TEXT,row_hash TEXT);
                CREATE TABLE frs_national_facility(registry_id TEXT,primary_name TEXT,street TEXT,city TEXT,county TEXT,state TEXT,postal TEXT,site_type TEXT,detail_url TEXT);
                INSERT INTO curated_frs_match_candidates VALUES ('CO-INTEL','G1','name_candidate','exact_curated_name');
                INSERT INTO frs_national_facility VALUES ('123','Plant','Street','City','County','OR','12345','STATIONARY','https://example.org');
                INSERT INTO frs_organization_links VALUES ('G1','123','OWNER','RCRAINFO','a');
                INSERT INTO frs_organization_links VALUES ('G1','123','OWNER','RCRAINFO','a');
                INSERT INTO frs_organization_links VALUES ('G1','123','OPERATOR','RCRAINFO','b');
                ''')
                db.commit()
            self.assertEqual(audit(path)['company_group_facility_rows'],1)
            self.assertEqual(apply(path)['rows'],1)
            self.assertEqual(apply(path)['rows'],1)
            result=query(path,'CO-INTEL')
            self.assertEqual(result['total'],1)
            self.assertEqual(result['rows'][0]['relationship_rows'],2)
            self.assertEqual(result['rows'][0]['reported_roles']['owner_reported'],1)
            self.assertEqual(result['rows'][0]['reported_roles']['operator_reported'],1)

    def test_missing_database_and_limits(self):
        with tempfile.TemporaryDirectory() as t:
            path=Path(t)/'missing.sqlite'
            with self.assertRaises(FileNotFoundError):
                audit(path)
            self.assertFalse(path.exists())
            with self.assertRaises(ValueError):
                query(path,'X',limit=0)

if __name__=='__main__':
    unittest.main()
