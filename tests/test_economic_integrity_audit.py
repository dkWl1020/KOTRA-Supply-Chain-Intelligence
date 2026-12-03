
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from ingest.economic_integrity_audit import audit
from ingest.economic_db import DDL as ECON
from ingest.bls_historical_db import DDL as HIST


class AuditTests(unittest.TestCase):

    def test_missing_db(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / 'absent.sqlite'

            with self.assertRaises(FileNotFoundError):
                audit(p)

            self.assertFalse(p.exists())

    def test_negative_and_overlap(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / 'db.sqlite'

            # Explicitly close SQLite connection before temp cleanup.
            with closing(sqlite3.connect(p)) as db:
                with db:
                    db.execute(ECON)
                    db.execute(HIST)

                    db.execute(
                        'INSERT INTO economic_observations '
                        'VALUES (?,?,?,?,?,?,?,?,?,?)',
                        (
                            'bls',
                            2020,
                            'US-WA',
                            '50:0:10',
                            'annual_avg_employment',
                            -2,
                            'jobs',
                            'a' * 64,
                            'https://data.bls.gov',
                            'unverified'
                        )
                    )

                    db.execute(
                        'INSERT INTO bls_historical_observations '
                        'VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)',
                        (
                            2020,
                            '53000',
                            'US-WA',
                            '50',
                            '0',
                            '10',
                            '0',
                            'annual_avg_employment',
                            3,
                            'jobs',
                            'b' * 64,
                            'https://data.bls.gov',
                            'unverified'
                        )
                    )

            # All database connections created above are now closed.
            result = audit(p)

            self.assertEqual(
                result['integrity_check'],
                'ok'
            )

            self.assertEqual(
                result['tables']['economic_observations']
                ['issues']['value_negative'],
                1
            )

            self.assertEqual(
                len(result['overlapping_bls_region_years']),
                1
            )

    def test_bad_limit(self):
        with self.assertRaises(ValueError):
            audit('missing.sqlite', 1001)


if __name__ == '__main__':
    unittest.main()
