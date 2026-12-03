import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from ingest.phase11a_frs_enrichment import run, summarize

class TestPhase11A(unittest.TestCase):
    def test_classification(self):
        self.assertEqual(summarize(['311111'],'a','b','WA'),('manufacturing_naics','complete'))
        self.assertEqual(summarize(['311111','541330'],'','','WA'),('mixed_naics','partial'))
        self.assertEqual(summarize([], '', '', ''),('unknown','missing'))

    def test_dry_run_and_idempotence(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'test.sqlite'
            with closing(sqlite3.connect(path)) as db:
                db.executescript('''CREATE TABLE frs_national_facility(registry_id TEXT,primary_name TEXT,street TEXT,city TEXT,county TEXT,state TEXT,postal TEXT,source_archive_sha256 TEXT);
                CREATE TABLE frs_national_related(registry_id TEXT,kind TEXT,payload_json TEXT);
                CREATE TABLE frs_organization_links(registry_id TEXT,affiliation_type TEXT);
                INSERT INTO frs_national_facility VALUES('123','Example','Road','Seattle','King','WA','98101','hash');
                INSERT INTO frs_organization_links VALUES('123','OPERATOR');''')
                db.execute('INSERT INTO frs_national_related VALUES(?,?,?)',('123','naics',json.dumps({'NAICS_CODE':'332710'})))
                db.commit()
            self.assertEqual(run(path)['total_facilities'],1)
            with closing(sqlite3.connect(path)) as db:
                self.assertFalse(db.execute("SELECT 1 FROM sqlite_master WHERE name='frs_facility_enrichment'").fetchone())
            for _ in range(2):
                self.assertEqual(run(path,True)['written_rows'],1)
            with closing(sqlite3.connect(path)) as db:
                self.assertEqual(db.execute('SELECT COUNT(*) FROM frs_facility_enrichment').fetchone()[0],1)
                self.assertEqual(db.execute('SELECT industry_status FROM frs_facility_enrichment').fetchone()[0],'manufacturing_naics')

if __name__=='__main__': unittest.main()
