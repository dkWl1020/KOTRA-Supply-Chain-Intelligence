import sqlite3
import tempfile
import unittest
from pathlib import Path
from ingest.platform_inventory import make_report, markdown

class InventoryTests(unittest.TestCase):
    def test_readonly_windows_cleanup_and_static_status(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'api').mkdir()
            (root / 'api' / 'facility.py').write_text('def search():\n    return 1\n', encoding='utf-8')
            path = root / 'test.sqlite'
            db = sqlite3.connect(path)
            try:
                db.execute('CREATE TABLE facility (registry_id TEXT PRIMARY KEY, name TEXT)')
                db.commit()
            finally:
                db.close()
            report = make_report(root, ['test.sqlite'])
            self.assertEqual(report['databases'][0]['tables'][0]['name'], 'facility')
            self.assertEqual(report['domains']['facility_registry']['status'], 'code_present_unverified')
            self.assertFalse(report['domains']['facility_registry']['locally_verified'])
            self.assertIn('현행 구현', markdown(report))
            path.unlink()  # Windows regression: connection must be closed.

    def test_missing_db_and_path_guard(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertFalse(make_report(root, ['missing.sqlite'])['databases'][0]['exists'])
            with self.assertRaises(ValueError):
                make_report(root, ['../outside.sqlite'])

if __name__ == '__main__':
    unittest.main()
