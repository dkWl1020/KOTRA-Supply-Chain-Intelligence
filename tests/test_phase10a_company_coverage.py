import importlib.util
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts' / 'phase10a_company_coverage.py'
spec = importlib.util.spec_from_file_location('phase10a_company_coverage', SCRIPT)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

class CoverageTests(unittest.TestCase):
    def test_missing_db_does_not_create(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'absent.sqlite'
            with self.assertRaises(FileNotFoundError):
                mod.audit(path)
            self.assertFalse(path.exists())

    def test_counts_and_profile_fields(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'test.sqlite'
            with closing(sqlite3.connect(path)) as db:
                db.execute('CREATE TABLE company_sec_profiles(cik TEXT, profile_json TEXT, source_url TEXT)')
                db.execute('INSERT INTO company_sec_profiles VALUES(?,?,?)', ('123', '{"name":"Example", "sic":"1234"}', 'https://example.org'))
                db.commit()
            r = mod.audit(path)
            self.assertEqual(r['tables']['company_sec_profiles']['rows'], 1)
            self.assertEqual(r['sec_profile_fields']['fields']['name']['populated'], 1)
            self.assertFalse(r['tables']['company_candidate_catalog']['present'])

if __name__ == '__main__':
    unittest.main()
