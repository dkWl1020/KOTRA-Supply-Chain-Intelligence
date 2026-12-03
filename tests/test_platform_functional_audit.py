import sqlite3
from contextlib import closing
import tempfile
import unittest
from pathlib import Path
from ingest.platform_functional_audit import run, markdown


class FunctionalAuditTests(unittest.TestCase):
    def test_readonly_counts_and_domain_classification(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'runtime').mkdir()
            (root / 'api').mkdir()
            (root / 'api' / 'services.py').write_text('def make_report(): pass\n', encoding='utf-8')
            path = root / 'runtime' / 'kotra.sqlite'
            db = sqlite3.connect(path)
            try:
                db.execute('CREATE TABLE reports (id INTEGER PRIMARY KEY)')
                db.execute('INSERT INTO reports DEFAULT VALUES')
                db.commit()
            finally:
                db.close()
            report = run(root, ['runtime/kotra.sqlite'])
            self.assertEqual(report['databases'][0]['tables']['reports']['rows'], 1)
            self.assertIn('api.services', report['domains']['reports']['code_modules_found'])
            self.assertIn('미검증', markdown(report))
            with closing(sqlite3.connect(path)) as check:
                self.assertEqual(check.execute('SELECT COUNT(*) FROM reports').fetchone()[0], 1)

    def test_missing_database_does_not_create_file(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            report = run(root, ['runtime/missing.sqlite'])
            self.assertFalse(report['databases'][0]['exists'])
            self.assertFalse((root / 'runtime/missing.sqlite').exists())


if __name__ == '__main__':
    unittest.main()
