import sqlite3
import tempfile
import unittest
from pathlib import Path
from scripts.phase09_storage_api_audit import run


class StorageAuditTests(unittest.TestCase):
    def test_readonly_and_code_reference(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'runtime').mkdir()
            (root / 'api').mkdir()
            db = root / 'runtime' / 'sample.sqlite'
            con = sqlite3.connect(db)
            con.execute('CREATE TABLE companies (id INTEGER)')
            con.execute('INSERT INTO companies VALUES (1)')
            con.commit()
            con.close()
            (root / 'api' / 'server.py').write_text('DB = "runtime/sample.sqlite"\n', encoding='utf-8')
            report = run(root)
            self.assertEqual(report['database_count'], 1)
            self.assertEqual(report['databases'][0]['selected_counts']['companies'], 1)
            self.assertEqual(report['literal_db_references'][0]['database_names'], ['sample.sqlite'])
            self.assertFalse((root / 'runtime' / 'sample.sqlite-wal').exists())

    def test_missing_directories(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(run(Path(tmp))['database_count'], 0)


if __name__ == '__main__':
    unittest.main()
