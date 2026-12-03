import sqlite3
import tempfile
import unittest
from pathlib import Path
from contextlib import closing
from ingest.epa_classification_rebuild import classify, run

class ClassificationTests(unittest.TestCase):
    def test_classification(self):
        self.assertEqual(classify('311710')[2], 'manufacturing')
        self.assertEqual(classify('447110')[2], 'non_manufacturing')
        self.assertEqual(classify('311710,447110')[2], 'mixed')
        self.assertEqual(classify('')[2], 'unknown')
        self.assertEqual(classify('junk')[2], 'unknown')

    def test_apply_is_idempotent_and_source_preserved(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'epa.sqlite'
            with closing(sqlite3.connect(path)) as db:
                with db:
                    db.execute('CREATE TABLE epa_facility_candidates (candidate_id TEXT PRIMARY KEY, name TEXT, region_id TEXT)')
                    db.execute('CREATE TABLE epa_facility_metadata (candidate_id TEXT, naics_codes TEXT, registry_id TEXT)')
                    db.executemany('INSERT INTO epa_facility_candidates VALUES (?,?,?)', [('a','Plant','US-WA'),('b','Shop','US-WA')])
                    db.executemany('INSERT INTO epa_facility_metadata VALUES (?,?,?)', [('a','311710','123'),('b','447110','123')])
            self.assertEqual(run(path)['total'],2)
            self.assertEqual(run(path,True)['registry_ids_shared_by_multiple_candidates'],1)
            run(path,True)
            with closing(sqlite3.connect(path)) as db:
                self.assertEqual(db.execute('SELECT COUNT(*) FROM epa_facility_classification').fetchone()[0],2)
                self.assertEqual(db.execute('SELECT COUNT(*) FROM epa_facility_candidates').fetchone()[0],2)

if __name__=='__main__':unittest.main()
