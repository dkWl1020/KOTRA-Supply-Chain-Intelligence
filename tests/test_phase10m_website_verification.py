import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from contextlib import closing
from ingest.sec_website_verification import audit, classify_evidence, inspect_url

class VerificationTests(unittest.TestCase):
    def test_evidence_classification(self):
        self.assertEqual(classify_evidence('Our internet address is www.aarcorp.com.', 'https://www.aarcorp.com'), 'explicit_self_reference')
        self.assertEqual(classify_evidence('This report is available on our website at www.analog.com/corporate-responsibility.', 'https://www.analog.com'), 'contextual_website_mention')
        self.assertEqual(classify_evidence('No website mentioned', 'https://www.example.com'), 'insufficient_excerpt')
    def test_reject_insecure_url(self):
        self.assertEqual(inspect_url('http://www.example.com')['status'],'invalid_url')
    def test_read_only_audit(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=Path(tmp)/'sample.sqlite'
            with closing(sqlite3.connect(db)) as conn:
                with conn:
                    conn.execute('CREATE TABLE company_sec_website_candidates (cik TEXT, filing_url TEXT, website_url TEXT, source_sha256 TEXT, evidence_excerpt TEXT, review_status TEXT)')
                    conn.execute('INSERT INTO company_sec_website_candidates VALUES (?,?,?,?,?,?)', ('0000001750','https://www.sec.gov/Archives/edgar/data/1750/x','https://www.aarcorp.com','a'*64,'Our internet address is www.aarcorp.com.','pending'))
            result=audit(db)
            self.assertEqual(result['total'],1)
            self.assertEqual(result['auto_approved'],0)
            self.assertEqual(result['items'][0]['evidence_type'],'explicit_self_reference')
            with closing(sqlite3.connect(db)) as conn:
                self.assertEqual(conn.execute('SELECT review_status FROM company_sec_website_candidates').fetchone()[0],'pending')
if __name__=='__main__': unittest.main()
