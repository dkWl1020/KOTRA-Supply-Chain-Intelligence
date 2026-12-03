import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from ingest.frs_relationship_quality import relevance, search, group_evidence, audit


class RelationshipQualityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / 'db.sqlite'
        with closing(sqlite3.connect(self.db)) as conn:
            conn.executescript('''
                CREATE TABLE frs_national_facility(registry_id TEXT,primary_name TEXT,street TEXT,city TEXT,county TEXT,state TEXT,detail_url TEXT);
                CREATE TABLE frs_organization_name_groups(group_id TEXT,display_name TEXT);
                CREATE TABLE frs_organization_links(registry_id TEXT,group_id TEXT,original_name TEXT,affiliation_type TEXT,program_system TEXT,source_archive_sha256 TEXT);
                INSERT INTO frs_national_facility VALUES ('1','Plant','123 Main','Boise','Ada','ID','https://epa.gov/1');
                INSERT INTO frs_national_facility VALUES ('2','Retail','9 Oak','Seattle','King','WA','https://epa.gov/2');
                INSERT INTO frs_organization_name_groups VALUES ('FRS-NAME-1','MICRON TECHNOLOGY INC');
                INSERT INTO frs_organization_name_groups VALUES ('FRS-NAME-2','OMICRON INVESTMENTS');
                INSERT INTO frs_organization_links VALUES ('1','FRS-NAME-1','MICRON TECHNOLOGY INC','OWNER','RCRA','sha');
                INSERT INTO frs_organization_links VALUES ('2','FRS-NAME-1','MICRON TECHNOLOGY INC','PARENT COMPANY','TRI','sha');
                INSERT INTO frs_organization_links VALUES ('2','FRS-NAME-2','OMICRON INVESTMENTS','OTHER CONTACT','TRI','sha');
            ''')
    def tearDown(self):
        self.tmp.cleanup()
    def test_token_search_and_region(self):
        self.assertIsNone(relevance('OMICRON INVESTMENTS', 'Micron'))
        self.assertIsNone(relevance('MICRONNA', 'Micron'))
        self.assertEqual(search(self.db, 'Micron')['total'], 1)
        self.assertEqual(search(self.db, 'Micron', state='WA')['rows'][0]['facilities'], 1)
        self.assertEqual(search(self.db, 'Micron', role='owner_reported')['rows'][0]['facilities'], 1)
    def test_evidence_preserves_roles(self):
        result = group_evidence(self.db, 'FRS-NAME-1')
        self.assertEqual(result['distinct_facilities'], 2)
        self.assertEqual({r['relationship_category'] for r in result['rows']}, {'owner_reported','parent_reported'})
        self.assertEqual(audit(self.db)['orphan_links'], 0)
    def test_bad_input_and_missing_db(self):
        with self.assertRaises(ValueError): search(self.db, 'Micron', limit=0)
        with self.assertRaises(ValueError): search(self.db, 'Micron', role='invalid')
        with self.assertRaises(ValueError): group_evidence(self.db, 'bad')
        with self.assertRaises(FileNotFoundError): audit(Path(self.tmp.name) / 'absent.sqlite')

if __name__ == '__main__':
    unittest.main()
