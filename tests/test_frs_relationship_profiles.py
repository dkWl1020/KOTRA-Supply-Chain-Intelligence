import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from contextlib import closing
from ingest.frs_relationship_profiles import audit, profile
from ingest.frs_national_combined import DDL


class ProfilesTests(unittest.TestCase):
    def test_profile_and_audit(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'db.sqlite'
            with closing(sqlite3.connect(path)) as db:
                db.executescript(DDL)
                db.execute('INSERT INTO frs_national_facility VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                           ('123','Factory','Main St','Seattle','King','WA','98101','SITE','https://example.org','2026','sha'))
                payload = {'REGISTRY_ID':'123','ORG_NAME':'Example Inc','AFFILIATION_TYPE':'CONTACT'}
                db.execute('INSERT INTO frs_national_related VALUES (?,?,?,?,?)',
                           ('123','organization','hash',json.dumps(payload),'sha'))
                db.execute('INSERT INTO frs_national_import_log VALUES (?,?,?,?)', ('sha','2026',1,1))
                db.commit()
            self.assertEqual(audit(path)['status'], 'ok')
            self.assertEqual(profile(path, '123')['organization_affiliation_counts']['CONTACT'], 1)
            with self.assertRaises(KeyError):
                profile(path, '456')

    def test_missing_db_and_bad_id(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'missing.sqlite'
            with self.assertRaises(FileNotFoundError):
                audit(path)
            with self.assertRaises(ValueError):
                profile(path, 'not-an-id')
