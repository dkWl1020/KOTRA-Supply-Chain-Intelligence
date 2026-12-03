import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from ingest.company_facility_consolidation import consolidate, group_profile, company_profile, audit


class ConsolidationTests(unittest.TestCase):
    def test_same_facility_many_relationships(self):
        base=('G','R','h1','INTEL','OWNER','RCRA','FAC','ROAD','CITY','COUNTY','OR','123','STATIONARY','https://example.org')
        rows=[base,('G','R','h2','INTEL','OPERATOR','RCRA',*base[6:]),base]
        result=consolidate(rows)
        self.assertEqual(result['distinct_facilities'],1)
        self.assertEqual(result['relationship_rows'],3)
        self.assertEqual(result['facilities'][0]['relationship_rows'],2)
        self.assertIsNone(result['facilities'][0]['operating_status'])
        self.assertEqual(set(result['facilities'][0]['reported_roles']),{'owner_reported','operator_reported'})

    def test_readonly_and_windows_cleanup(self):
        with tempfile.TemporaryDirectory() as t:
            path=Path(t)/'db.sqlite'
            with closing(sqlite3.connect(path)) as db, db:
                db.executescript('''
                CREATE TABLE curated_frs_match_candidates(company_id TEXT,group_id TEXT,match_basis TEXT,match_status TEXT,curated_name TEXT,frs_name TEXT);
                CREATE TABLE frs_organization_name_groups(group_id TEXT,display_name TEXT);
                CREATE TABLE frs_national_facility(registry_id TEXT PRIMARY KEY,primary_name TEXT,street TEXT,city TEXT,county TEXT,state TEXT,postal TEXT,site_type TEXT,detail_url TEXT);
                CREATE TABLE frs_organization_links(group_id TEXT,registry_id TEXT,row_hash TEXT,original_name TEXT,affiliation_type TEXT,program_system TEXT);
                INSERT INTO frs_organization_name_groups VALUES ('FRS-NAME-1','INTEL');
                INSERT INTO curated_frs_match_candidates VALUES ('CO-INTEL','FRS-NAME-1','exact','name_candidate','Intel','INTEL');
                INSERT INTO frs_national_facility VALUES ('R','Intel Campus','Street','City','County','OR','123','STATIONARY','https://example.org');
                INSERT INTO frs_organization_links VALUES ('FRS-NAME-1','R','h1','INTEL','OWNER','RCRA');
                INSERT INTO frs_organization_links VALUES ('FRS-NAME-1','R','h2','INTEL','OPERATOR','RCRA');
                ''')
            self.assertEqual(company_profile(path,'CO-INTEL')['distinct_facilities'],1)
            self.assertEqual(group_profile(path,'FRS-NAME-1')['relationship_rows'],2)
            self.assertEqual(audit(path)['orphan_relationship_rows'],0)
            self.assertEqual(company_profile(path,'CO-NONE')['distinct_facilities'],0)
        self.assertFalse(path.exists())

    def test_invalid_group(self):
        with self.assertRaises(ValueError): group_profile('missing.sqlite','bad')


if __name__=='__main__': unittest.main()
