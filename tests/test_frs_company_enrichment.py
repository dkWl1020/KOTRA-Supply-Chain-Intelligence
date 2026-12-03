import csv
import sqlite3
import tempfile
import unittest
from pathlib import Path
from contextlib import closing
from ingest.frs_company_enrichment import run


class FRSEnrichmentTests(unittest.TestCase):
    def test_match_idempotent_and_conflict(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            dbpath = root / 'db.sqlite'
            csvpath = root / 'frs.csv'
            with closing(sqlite3.connect(dbpath)) as db:
                with db:
                    db.execute('CREATE TABLE epa_facility_candidates(candidate_id TEXT PRIMARY KEY,name TEXT,region_id TEXT,latitude REAL,longitude REAL)')
                    db.execute('CREATE TABLE epa_facility_metadata(candidate_id TEXT, registry_id TEXT)')
                    db.execute("INSERT INTO epa_facility_candidates(candidate_id) VALUES ('A'),('B'),('C')")
                    db.executemany('INSERT INTO epa_facility_metadata VALUES (?,?)',
                                   [('A','110000000001'),('B','110000000002'),('C','110000000003')])
                    db.execute('CREATE TABLE epa_facility_classification(candidate_id TEXT, naics_primary TEXT, sector TEXT)')
            with csvpath.open('w', newline='', encoding='utf-8') as f:
                w = csv.writer(f)
                w.writerow(['REGISTRY_ID','PRIMARY_NAME','LOCATION_ADDRESS','CITY_NAME','STATE_CODE'])
                w.writerow(['110000000001','Example Factory','1 Main St','Seattle','WA'])
                w.writerow(['110000000002','Site A','2 Main St','Portland','OR'])
                w.writerow(['110000000002','Site B','2 Main St','Portland','OR'])
            first = run(dbpath, csvpath)
            self.assertEqual(first['matched'], 1)
            self.assertEqual(first['conflicting_frs_rows'], 1)
            self.assertEqual(first['unmatched'], 1)
            self.assertEqual(run(dbpath, csvpath, True)['matched'], 1)
            self.assertEqual(run(dbpath, csvpath, True)['matched'], 1)
            with closing(sqlite3.connect(dbpath)) as db:
                self.assertEqual(db.execute('SELECT COUNT(*) FROM epa_frs_enrichment').fetchone()[0], 1)

    def test_missing_reference(self):
        with self.assertRaises(FileNotFoundError):
            run('missing.sqlite', 'missing.csv')
