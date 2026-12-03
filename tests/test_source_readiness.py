import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from ingest.source_readiness import audit, inspect_database


class SourceReadinessTests(unittest.TestCase):
    def test_missing_db_does_not_create_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'missing.sqlite'
            self.assertEqual(inspect_database(path, {'epa_facility_candidates': ('candidate_id',)})['status'], 'missing_file')
            self.assertFalse(path.exists())

    def test_schema_and_region(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'epa.sqlite'
            with closing(sqlite3.connect(path)) as db:
                with db:
                    db.execute('CREATE TABLE epa_facility_candidates(candidate_id TEXT,name TEXT,region_id TEXT,source_url TEXT)')
                    db.execute('INSERT INTO epa_facility_candidates VALUES (?,?,?,?)', ('EPA-1', 'Example', 'US-WA', 'https://example.org'))
            info = inspect_database(path, {'epa_facility_candidates': ('candidate_id', 'name', 'region_id', 'source_url')})
            self.assertEqual(info['tables']['epa_facility_candidates']['records'], 1)
            self.assertEqual(info['tables']['epa_facility_candidates']['regions']['US-WA'], 1)

    def test_audit_no_files(self):
        with tempfile.TemporaryDirectory() as folder:
            report = audit(folder)
            self.assertEqual(report['epa']['status'], 'missing_file')
            self.assertEqual(report['economic']['status'], 'not_inspected')


if __name__ == '__main__':
    unittest.main()
