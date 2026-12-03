import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from api.store import connect, initialize
from scripts.sync_geography import sync


class GeographySyncTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.dbpath = Path(self.temp.name) / 'test.sqlite'
        db = connect(self.dbpath)
        try:
            initialize(db)
            db.execute("INSERT INTO regions(region_id,name_ko,name_en,area_type) VALUES ('US','미국','United States','country')")
            db.execute("INSERT INTO regions(region_id,name_ko,name_en,area_type,parent_id) VALUES ('US-CA','CA','California','state','US')")
            db.execute("INSERT INTO regions(region_id,name_ko,name_en,area_type,parent_id) VALUES ('US-CA-BAY9','Bay','Bay','research_region','US-CA')")
            db.execute("INSERT INTO region_memberships(membership_id,research_region_id,member_region_id) VALUES ('OLD-BAY','US-CA-BAY9','US-CA')")
            db.commit()
        finally:
            db.close()

    def test_dry_run_does_not_change_database(self):
        result = sync(self.dbpath)
        self.assertEqual(result['mode'], 'dry-run')
        db = connect(self.dbpath)
        try:
            self.assertIsNone(db.execute("SELECT 1 FROM regions WHERE region_id='US-WY'").fetchone())
        finally:
            db.close()

    def test_apply_backup_and_idempotence(self):
        result = sync(self.dbpath, apply=True)
        self.assertTrue(Path(result['backup']).is_file())
        db = connect(self.dbpath)
        try:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM region_memberships WHERE research_region_id='US-CA-NORTH'").fetchone()[0], 48)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM region_memberships WHERE research_region_id='US-CA-BAY9'").fetchone()[0], 9)
            self.assertIsNone(db.execute("SELECT 1 FROM region_memberships WHERE membership_id='OLD-BAY'").fetchone())
            self.assertIsNotNone(db.execute("SELECT 1 FROM regions WHERE region_id='US-WY'").fetchone())
            self.assertEqual(list(db.execute('PRAGMA foreign_key_check')), [])
        finally:
            db.close()
        again = sync(self.dbpath, apply=True)
        self.assertEqual(again['regions_to_upsert'], 0)
        self.assertEqual(again['memberships_to_upsert'], 0)
        self.assertEqual(again['obsolete_ca_memberships_to_remove'], [])

    def test_invalid_reference_rejected_without_change(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'data').mkdir()
            (root / 'data' / 'regions.csv').write_text('region_id,name_ko,name_en,area_type,parent_id,fips,scope_note\nUS,US,US,country,,,\n',encoding='utf-8')
            (root / 'data' / 'region_memberships.csv').write_text('membership_id,research_region_id,member_region_id,valid_from,valid_to\n',encoding='utf-8')
            with self.assertRaises(ValueError):
                sync(self.dbpath, root=root, apply=True)


if __name__ == '__main__':
    unittest.main()
