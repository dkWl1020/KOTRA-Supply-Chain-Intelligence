import sqlite3
import tempfile
import unittest
from pathlib import Path
from ingest.data_quality_audit import audit
from ingest.census_acs import NORTH_CA


class DataQualityAuditTests(unittest.TestCase):
    def test_union_and_county_completeness(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'test.sqlite'
            db = sqlite3.connect(path)
            try:
                db.execute('CREATE TABLE bls_historical_observations (year INT, region_id TEXT)')
                db.execute("INSERT INTO bls_historical_observations VALUES (2020,'US-WA')")
                db.execute('CREATE TABLE economic_observations (source TEXT, year INT, region_id TEXT)')
                db.execute("INSERT INTO economic_observations VALUES ('bls',2023,'US-WA')")
                db.execute('CREATE TABLE economic_county_observations (source TEXT, year INT, region_id TEXT, county_fips TEXT)')
                db.executemany("INSERT INTO economic_county_observations VALUES ('bea',2024,'US-CA-NORTH',?)",
                               [('06' + fips,) for fips in NORTH_CA])
                db.commit()
            finally:
                db.close()
            result = audit(path)
            self.assertIn(2020, result['coverage']['bls']['US-WA']['available_years'])
            self.assertIn(2023, result['coverage']['bls']['US-WA']['available_years'])
            self.assertNotIn(2023, result['coverage']['bls']['US-WA']['missing_years'])
            self.assertTrue(result['northern_california_counties']['bea']['2024']['complete'])
            self.assertEqual(result['integrity_check'], 'ok')

    def test_read_only_missing_database(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'missing.sqlite'
            with self.assertRaises(FileNotFoundError):
                audit(path)
            self.assertFalse(path.exists())


if __name__ == '__main__':
    unittest.main()
