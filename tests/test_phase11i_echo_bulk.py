import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
from ingest.phase11i_echo_bulk import run

class EchoBulkTest(unittest.TestCase):
    def test_dry_run_and_repeat(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'test.sqlite'
            with closing(sqlite3.connect(path)) as db:
                db.execute('CREATE TABLE frs_national_facility (registry_id TEXT PRIMARY KEY)')
                db.execute('CREATE TABLE frs_organization_links (registry_id TEXT)')
                db.executemany('INSERT INTO frs_national_facility VALUES (?)',[('100',),('200',)])
                db.execute('INSERT INTO frs_organization_links VALUES (?)',('200',))
                db.commit()
            self.assertEqual(run(path)['selected'],1)
            with patch('ingest.phase11i_echo_bulk.fetch_one',return_value=('https://example.org','downloaded','a'*64,'{}',200,None)):
                self.assertEqual(run(path,apply=True,delay=0)['counts']['downloaded'],1)
            self.assertEqual(run(path)['selected'],0)
            with closing(sqlite3.connect(path)) as db:
                self.assertEqual(db.execute('SELECT COUNT(*) FROM frs_echo_external_evidence').fetchone()[0],1)
                self.assertEqual(db.execute('SELECT review_status FROM frs_echo_external_evidence').fetchone()[0],'pending')

if __name__=='__main__': unittest.main()
