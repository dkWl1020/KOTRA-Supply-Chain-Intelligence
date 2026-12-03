import sqlite3
import tempfile
import unittest
from pathlib import Path
from contextlib import closing
from ingest.phase11h_relationship_candidates import run

class Phase11HTests(unittest.TestCase):
    def test_candidate_and_idempotence(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'test.sqlite'
            with closing(sqlite3.connect(path)) as db:
                db.executescript('''CREATE TABLE frs_national_facility(registry_id TEXT);
                CREATE TABLE frs_national_related(registry_id TEXT,kind TEXT,row_hash TEXT,payload_json TEXT,source_archive_sha256 TEXT);
                CREATE TABLE frs_organization_links(registry_id TEXT);
                CREATE TABLE frs_organization_name_groups(group_id TEXT,normalized_name TEXT);''')
                db.executemany('INSERT INTO frs_national_facility VALUES (?)',[('1',),('2',)])
                db.execute('INSERT INTO frs_organization_name_groups VALUES (?,?)',('G1','ACME INC'))
                db.execute('INSERT INTO frs_national_related VALUES (?,?,?,?,?)',('1','organization','hash1','{"ORG_NAME":"Acme Inc","AFFILIATION_TYPE":"reported"}','a'*64))
                db.commit()
            self.assertEqual(run(path)['candidate_facilities'],1)
            self.assertEqual(run(path,True)['stored_total'],1)
            self.assertEqual(run(path,True)['stored_total'],1)
            with closing(sqlite3.connect(path)) as db:
                self.assertEqual(db.execute('SELECT COUNT(*) FROM frs_organization_links').fetchone()[0],0)
    def test_missing_database(self):
        with self.assertRaises(FileNotFoundError):
            run('/no/such/db.sqlite')
