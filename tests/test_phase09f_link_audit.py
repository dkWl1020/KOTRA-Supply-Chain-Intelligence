import unittest
from scripts.phase09f_link_audit import check

class Phase09FTests(unittest.TestCase):
    def test_local_only(self):
        with self.assertRaises(ValueError):
            check('https://example.com','not-a-db')
    def test_missing_database(self):
        with self.assertRaises(FileNotFoundError):
            check('http://127.0.0.1:8001','missing-phase09f-db.sqlite')
