import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from ingest.sec_website_verification_store import import_report
from ingest.sec_website_candidates import get_website_candidates

class Phase10NTests(unittest.TestCase):
    def test_import_idempotent_and_never_approves(self):
        with tempfile.TemporaryDirectory() as td:
            db=Path(td)/'test.sqlite'; report=Path(td)/'audit.json'
            with closing(sqlite3.connect(db)) as conn:
                with conn:
                    conn.execute('CREATE TABLE company_sec_website_candidates (cik TEXT, filing_url TEXT, website_url TEXT, source_sha256 TEXT, evidence_excerpt TEXT, review_status TEXT)')
                    conn.execute('INSERT INTO company_sec_website_candidates VALUES (?,?,?,?,?,?)',('0000001750','https://www.sec.gov/x','https://www.aarcorp.com','a'*64,'Our internet address is www.aarcorp.com','pending'))
            report.write_text(json.dumps({'mode':'read_only_website_verification','database_modified':False,'auto_approved':0,'generated_at_utc':'2026-11-28T12:29:35Z','items':[{'cik':'0000001750','filing_url':'https://www.sec.gov/x','website_url':'https://www.aarcorp.com','valid_cik':True,'valid_sec_filing_url':True,'valid_sha256':True,'evidence_type':'explicit_self_reference','network':{'status':'reachable','http_status':200,'final_url':'https://www.aarcorp.com'}}]}))
            self.assertEqual(import_report(db,report,True)['inserted'],1)
            self.assertEqual(import_report(db,report,True)['existing'],1)
            result=get_website_candidates(db,'1750')['candidates'][0]
            self.assertFalse(result['published'])
            self.assertEqual(result['latest_network_status'],'reachable')
            with closing(sqlite3.connect(db)) as conn:
                self.assertEqual(conn.execute('SELECT review_status FROM company_sec_website_candidates').fetchone()[0],'pending')
    def test_reject_unknown_candidate_without_writes(self):
        with tempfile.TemporaryDirectory() as td:
            db=Path(td)/'test.sqlite'; report=Path(td)/'audit.json'
            with closing(sqlite3.connect(db)) as conn:
                with conn:conn.execute('CREATE TABLE company_sec_website_candidates (cik TEXT, filing_url TEXT, website_url TEXT, source_sha256 TEXT, review_status TEXT)')
            report.write_text(json.dumps({'mode':'read_only_website_verification','database_modified':False,'auto_approved':0,'generated_at_utc':'now','items':[{'cik':'0000001750','filing_url':'x','website_url':'https://x.com','valid_cik':True,'valid_sec_filing_url':True,'valid_sha256':True,'evidence_type':'explicit_self_reference','network':{'status':'reachable'}}]}))
            with self.assertRaises(ValueError):import_report(db,report,True)
            with closing(sqlite3.connect(db)) as conn:
                self.assertFalse(conn.execute("SELECT 1 FROM sqlite_master WHERE name='company_sec_website_verification_history'").fetchone())
