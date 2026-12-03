import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from ingest.epa_facility_platform import detail


class DetailTests(unittest.TestCase):
    def test_detail_and_missing(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / 'test.sqlite'
            with closing(sqlite3.connect(p)) as db:
                with db:
                    db.execute('CREATE TABLE epa_facility_candidates (candidate_id TEXT, name TEXT, region_id TEXT, latitude REAL, longitude REAL, address TEXT, source_url TEXT, status TEXT, manufacturing_confirmed INTEGER)')
                    db.execute('INSERT INTO epa_facility_candidates VALUES (?,?,?,?,?,?,?,?,?)', ('EPA-' + 'a'*16, 'Test facility', 'US-WA', 47.0, -122.0, '', 'https://epa.gov', 'auto_validated', 0))
            self.assertEqual(detail(p, 'EPA-' + 'a'*16)['name'], 'Test facility')
            self.assertIsNone(detail(p, 'EPA-' + 'b'*16))
            with self.assertRaises(ValueError):
                detail(p, 'bad')
