import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from ingest.phase11cd_geo_reuse import run

class GeoReuseTests(unittest.TestCase):
    def test_exact_match_conflict_and_idempotence(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'sample.sqlite'
            with closing(sqlite3.connect(path)) as db:
                with db:
                    db.executescript('''CREATE TABLE epa_facility_candidates(candidate_id TEXT,latitude REAL,longitude REAL,source_url TEXT,source_sha256 TEXT);
                        CREATE TABLE epa_facility_metadata(candidate_id TEXT,registry_id TEXT);
                        CREATE TABLE frs_facility_enrichment(registry_id TEXT PRIMARY KEY,latitude REAL,longitude REAL);
                        INSERT INTO frs_facility_enrichment VALUES('A',NULL,NULL),('B',NULL,NULL),('C',NULL,NULL);
                        INSERT INTO epa_facility_candidates VALUES('a',47,-122,'https://epa.gov/a','hash'),('b',48,-123,'https://epa.gov/b','hash'),('c',49,-123,'https://epa.gov/c'),('d',0,0,'https://epa.gov/d','hash');
                    '''.replace("('c',49,-123,'https://epa.gov/c')","('c',49,-123,'https://epa.gov/c','hash')"))
                    db.executemany('INSERT INTO epa_facility_metadata VALUES (?,?)',[('a','A'),('b','B'),('c','B'),('d','C')])
            dry=run(path)
            self.assertEqual(dry['eligible'],1)
            self.assertEqual(dry['conflicting_registry_ids'],1)
            self.assertEqual(run(path,True)['written_rows'],1)
            self.assertEqual(run(path,True)['written_rows'],0)
            with closing(sqlite3.connect(path)) as db:
                self.assertEqual(db.execute('SELECT COUNT(*) FROM frs_coordinate_evidence').fetchone()[0],1)
                self.assertEqual(db.execute("SELECT latitude FROM frs_facility_enrichment WHERE registry_id='A'").fetchone()[0],47)
