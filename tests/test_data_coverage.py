import sqlite3
import tempfile
import unittest
from pathlib import Path
from ingest.data_coverage import audit


class CoverageTests(unittest.TestCase):
    def test_missing_file_does_not_create_db(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'missing.sqlite'
            with self.assertRaises(FileNotFoundError):
                audit(path)
            self.assertFalse(path.exists())

    def test_coverage_and_missing_years(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'test.sqlite'
            db = sqlite3.connect(path)
            try:
                db.execute('CREATE TABLE census_acs_observations (year INTEGER, region_id TEXT, verification_status TEXT)')
                db.execute("INSERT INTO census_acs_observations VALUES (2023,'US-WA','unverified')")
                db.commit()
            finally:
                db.close()
            report = audit(path, 2022, 2024)
            self.assertEqual(report['integrity_check'], 'ok')
            census = report['tables']['census']['sources']['all']
            self.assertEqual(census['regions']['US-WA']['missing_years'], [2022, 2024])
            self.assertEqual(census['verification']['unverified'], 1)
            self.assertEqual(report['tables']['bls_historical']['status'], 'missing_table')

    def test_invalid_range(self):
        with self.assertRaises(ValueError):
            audit('unused', 2025, 2024)


if __name__ == '__main__':
    unittest.main()
