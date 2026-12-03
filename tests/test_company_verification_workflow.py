import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from ingest.company_verification_workflow import init, queue, detail, decide, audit


class VerificationWorkflowTests(unittest.TestCase):
    def test_review_history_and_guard(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'test.sqlite'
            with closing(sqlite3.connect(path)) as db, db:
                db.execute('CREATE TABLE company_sec_match_review (group_id TEXT,cik TEXT,match_basis TEXT,review_status TEXT)')
                db.execute('CREATE TABLE company_sec_issuers (cik TEXT,official_name TEXT,ticker TEXT)')
                db.execute('CREATE TABLE frs_organization_name_groups (group_id TEXT,display_name TEXT)')
                db.execute("INSERT INTO company_sec_match_review VALUES ('g','0000000123','exact','pending')")
                db.execute("INSERT INTO company_sec_issuers VALUES ('0000000123','EXAMPLE INC','EX')")
                db.execute("INSERT INTO frs_organization_name_groups VALUES ('g','EXAMPLE INC')")
            self.assertEqual(init(path)['status'],'ready')
            self.assertEqual(queue(path)['total'],1)
            with self.assertRaises(ValueError):
                decide(path,'g','0000000123','approved','Analyst','short')
            self.assertEqual(decide(path,'g','0000000123','on_hold','Analyst','Need more independent evidence')['status'],'updated')
            self.assertEqual(len(detail(path,'g','0000000123')['history']),1)
            with self.assertRaises(ValueError):
                decide(path,'g','0000000123','approved','Analyst','Independent evidence reviewed')
            self.assertEqual(audit(path)['decisions_without_history'],0)

    def test_missing_pair(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'test.sqlite'
            with closing(sqlite3.connect(path)) as db, db:
                db.execute('CREATE TABLE company_sec_match_review (group_id TEXT,cik TEXT,match_basis TEXT,review_status TEXT)')
                db.execute('CREATE TABLE company_sec_issuers (cik TEXT,official_name TEXT,ticker TEXT)')
                db.execute('CREATE TABLE frs_organization_name_groups (group_id TEXT,display_name TEXT)')
            init(path)
            with self.assertRaises(ValueError):
                detail(path,'unknown','0000000001')

if __name__=='__main__': unittest.main()
