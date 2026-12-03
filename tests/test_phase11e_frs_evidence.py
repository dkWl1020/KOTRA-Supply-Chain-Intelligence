import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from ingest.phase11e_frs_evidence_backfill import run

class EvidenceTests(unittest.TestCase):
    def test_dry_run_and_repeat_apply(self):
        with tempfile.TemporaryDirectory() as folder:
            dbpath=Path(folder)/'test.sqlite'
            with closing(sqlite3.connect(dbpath)) as db:
                db.executescript("""CREATE TABLE frs_national_facility(registry_id TEXT,source_archive_sha256 TEXT);
                    CREATE TABLE frs_national_related(registry_id TEXT,kind TEXT,payload_json TEXT);
                    CREATE TABLE frs_facility_enrichment(registry_id TEXT,industry_status TEXT,organization_links INTEGER,address_status TEXT);
                    CREATE TABLE frs_organization_links(registry_id TEXT);
                    INSERT INTO frs_national_facility VALUES('123','hash');
                    INSERT INTO frs_facility_enrichment VALUES('123','unknown',0,'partial');""")
                db.execute('INSERT INTO frs_national_related VALUES(?,?,?)',('123','sic',json.dumps({'SIC_CODE':'3674'})))
                db.execute('INSERT INTO frs_national_related VALUES(?,?,?)',('123','organization',json.dumps({'ORG_NAME':'Example LLC','AFFILIATION_TYPE':'OPERATOR'})))
                db.commit()
            result=run(dbpath)
            self.assertEqual(result['counts']['unknown_with_sic_evidence'],1)
            self.assertEqual(result['counts']['without_links_but_raw_org_rows'],1)
            with closing(sqlite3.connect(dbpath)) as db:
                self.assertIsNone(db.execute("SELECT name FROM sqlite_master WHERE name='frs_facility_evidence_backfill'").fetchone())
            for _ in range(2): self.assertEqual(run(dbpath,True)['written_rows'],1)
            with closing(sqlite3.connect(dbpath)) as db:
                self.assertEqual(db.execute('SELECT COUNT(*) FROM frs_facility_evidence_backfill').fetchone()[0],1)
                self.assertEqual(db.execute('SELECT sic_only_codes_json FROM frs_facility_evidence_backfill').fetchone()[0],'["3674"]')

if __name__=='__main__': unittest.main()
