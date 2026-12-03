import csv
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from ingest.epa_naics_catalog import read_catalog, run


class NAICSCatalogTests(unittest.TestCase):
    def test_reference_conflict(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / 'codes.csv'
            p.write_text('code,title\n311710,Seafood\n311710,Other\n', encoding='utf-8')
            with self.assertRaises(ValueError):
                read_catalog(p)

    def test_import_and_repeat_windows_safe(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / 'db.sqlite'
            with closing(sqlite3.connect(p)) as db:
                with db:
                    db.execute('CREATE TABLE epa_facility_candidates(candidate_id TEXT,name TEXT,region_id TEXT)')
                    db.execute('CREATE TABLE epa_facility_classification(candidate_id TEXT,naics_primary TEXT,naics_all TEXT,sector TEXT,classification_status TEXT)')
                    db.execute("INSERT INTO epa_facility_candidates VALUES('a','Site','US-WA')")
                    db.execute("INSERT INTO epa_facility_classification VALUES('a','311710','311710','manufacturing','classified')")
            reference = Path(t) / 'ref.csv'
            reference.write_text('code,title\n311710,Seafood Product Preparation and Packaging\n', encoding='utf-8')
            kwargs = {'reference': reference, 'source_url': 'https://www.census.gov/naics/'}
            self.assertEqual(run(p, **kwargs)['exact_title_coverage'], 1)
            self.assertEqual(run(p, apply=True, **kwargs)['status'], 'imported')
            self.assertEqual(run(p, apply=True, **kwargs)['status'], 'imported')
            with closing(sqlite3.connect(p)) as db:
                row = db.execute('SELECT industry_title FROM epa_facility_industry_view').fetchone()
                self.assertEqual(row[0], 'Seafood Product Preparation and Packaging')
