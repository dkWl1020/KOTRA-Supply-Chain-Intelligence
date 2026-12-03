import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
from ingest.sec_profile_batch import missing_ciks, import_cache


class BatchTests(unittest.TestCase):
    def test_missing_only(self):
        with tempfile.TemporaryDirectory() as td:
            dbp=Path(td)/'test.sqlite'
            with closing(sqlite3.connect(dbp)) as db:
                with db:
                    db.execute('CREATE TABLE company_sec_issuers (cik TEXT)')
                    db.execute('CREATE TABLE company_sec_profiles (cik TEXT)')
                    db.executemany('INSERT INTO company_sec_issuers VALUES (?)',[('1',),('2',)])
                    db.execute('INSERT INTO company_sec_profiles VALUES (?)',('0000000001',))
            self.assertEqual(missing_ciks(dbp,10),['0000000002'])

    def test_import_is_idempotent_and_does_not_touch_frs(self):
        with tempfile.TemporaryDirectory() as td:
            dbp=Path(td)/'test.sqlite'; cache=Path(td)/'cache';cache.mkdir()
            with closing(sqlite3.connect(dbp)) as db:
                with db:
                    db.execute('CREATE TABLE company_sec_issuers (cik TEXT)')
                    db.execute('INSERT INTO company_sec_issuers VALUES (?)',('0000000001',))
                    db.execute('CREATE TABLE company_sec_match_review (review_status TEXT)')
                    db.execute("INSERT INTO company_sec_match_review VALUES ('pending')")
            (cache/'0000000001.json').write_text(json.dumps({'cik':1,'name':'Example'}))
            self.assertEqual(import_cache(dbp,cache,10,True)['eligible'],1)
            self.assertEqual(import_cache(dbp,cache,10,True)['eligible'],0)
            with closing(sqlite3.connect(dbp)) as db:
                self.assertEqual(db.execute('SELECT COUNT(*) FROM company_sec_profiles').fetchone()[0],1)
                self.assertEqual(db.execute('SELECT review_status FROM company_sec_match_review').fetchone()[0],'pending')

if __name__=='__main__':unittest.main()
