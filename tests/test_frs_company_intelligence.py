import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from ingest.frs_company_intelligence import audit,search,group,facility

class IntelligenceTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.path=Path(self.temp.name)/'db.sqlite'
        with closing(sqlite3.connect(self.path)) as db:
            db.executescript('''CREATE TABLE frs_national_facility(registry_id TEXT PRIMARY KEY,primary_name TEXT,street TEXT,city TEXT,county TEXT,state TEXT,postal TEXT,site_type TEXT,detail_url TEXT,updated_at TEXT,source_archive_sha256 TEXT);
            CREATE TABLE frs_national_related(registry_id TEXT,kind TEXT,row_hash TEXT,payload_json TEXT,source_archive_sha256 TEXT);
            CREATE TABLE frs_organization_name_groups(group_id TEXT,normalized_name TEXT,display_name TEXT,distinct_facilities INTEGER,source_rows INTEGER);
            CREATE TABLE frs_organization_links(registry_id TEXT,row_hash TEXT,group_id TEXT,original_name TEXT,affiliation_type TEXT,program_system TEXT,source_archive_sha256 TEXT);''')
            db.execute('INSERT INTO frs_national_facility VALUES (?,?,?,?,?,?,?,?,?,?,?)',('1','Plant','123 Main','Seattle','King','WA','98101','Site','https://epa.gov','2026','sha'))
            db.execute('INSERT INTO frs_organization_name_groups VALUES (?,?,?,?,?)',('FRS-NAME-A','ACME INC','ACME INC',1,1))
            db.execute('INSERT INTO frs_organization_links VALUES (?,?,?,?,?,?,?)',('1','hash','FRS-NAME-A','ACME INC','OWNER','FRS','sha'))
            db.execute('INSERT INTO frs_national_related VALUES (?,?,?,?,?)',('1','naics','naics1',json.dumps({'NAICS_CODE':'334413'}),'sha'))
            db.commit()
    def tearDown(self):
        self.temp.cleanup()
    def test_audit_and_search(self):
        self.assertEqual(audit(self.path)['orphan_links'],0)
        self.assertEqual(search(self.path,'acme',state='WA')['total'],1)
        self.assertEqual(search(self.path,'acme',state='OR')['total'],0)
    def test_group_and_facility(self):
        self.assertEqual(group(self.path,'FRS-NAME-A')['rows'][0]['street'],'123 Main')
        self.assertEqual(facility(self.path,'1')['registrations']['naics'],['334413'])
    def test_invalid_and_missing(self):
        with self.assertRaises(ValueError): search(self.path,limit=0)
        with self.assertRaises(ValueError): group(self.path,'bad')
        with self.assertRaises(FileNotFoundError): audit(Path(self.temp.name)/'absent.sqlite')

if __name__=='__main__': unittest.main()
