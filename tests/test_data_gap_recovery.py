import tempfile
import unittest
from pathlib import Path
from ingest.data_gap_recovery import plan, recover, db_coverage


class GapRecoveryTests(unittest.TestCase):
    def test_plan_54_areas(self):
        with tempfile.TemporaryDirectory() as d:
            jobs = plan(d, 2024, existing={('bls', 2024, 'WA')})
            self.assertEqual(len(jobs), 54)
            self.assertEqual(sum(x['status'] == 'archived' for x in jobs), 1)
            self.assertEqual(sum(x['scope'] == 'county' for x in jobs), 48)

    def test_dry_run_no_network(self):
        with tempfile.TemporaryDirectory() as d:
            result = recover(d, dry_run=True)
            self.assertEqual(result['attempted'], 0)
            self.assertEqual(result['missing'], 54)

    def test_missing_db(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(db_coverage(Path(d) / 'missing.sqlite')['status'], 'database_missing')
