import json
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest
from ingest.sec_website_candidates import audit,extract_website,get_website_candidates

class WebsiteTests(unittest.TestCase):
    def test_explicit_website_only(self):
        self.assertEqual(extract_website('We mention www.other.com in an unrelated context.'),[])
        result=extract_website('Our internet address is www.example.com. Reports are on www.sec.gov.')
        self.assertEqual(result[0]['website_url'],'https://www.example.com')
    def test_audit_idempotence_and_private_api(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); db=root/'test.sqlite';cache=root/'cache';cache.mkdir()
            with closing(sqlite3.connect(db)) as conn:
                with conn:
                    conn.execute('CREATE TABLE company_sec_business_candidates(cik TEXT,filing_url TEXT,source_sha256 TEXT,review_status TEXT)')
                    conn.execute('INSERT INTO company_sec_business_candidates VALUES (?,?,?,?)',('0000000123','https://www.sec.gov/Archives/x','a'*64,'pending'))
            record={'cik':'0000000123','filing_url':'https://www.sec.gov/Archives/x','source_sha256':'a'*64,
                    'excerpt':'Our internet address is www.example.com.'}
            (cache/'0000000123.json').write_text(json.dumps(record),encoding='utf-8')
            self.assertEqual(len(audit(db,cache)['website_candidates']),1)
            self.assertEqual(audit(db,cache,True)['inserted'],1)
            self.assertEqual(audit(db,cache,True)['existing'],1)
            self.assertEqual(get_website_candidates(db,'123')['candidates'][0]['review_status'],'pending')
    def test_mismatch_never_imported(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);db=root/'test.sqlite';cache=root/'cache';cache.mkdir()
            with closing(sqlite3.connect(db)) as conn:
                with conn:
                    conn.execute('CREATE TABLE company_sec_business_candidates(cik TEXT,filing_url TEXT,source_sha256 TEXT,review_status TEXT)')
                    conn.execute('INSERT INTO company_sec_business_candidates VALUES (?,?,?,?)',('0000000123','https://www.sec.gov/Archives/x','a'*64,'pending'))
            (cache/'0000000123.json').write_text(json.dumps({'cik':'0000000123','filing_url':'https://wrong','source_sha256':'a'*64,'excerpt':'Our internet address is www.example.com'}))
            result=audit(db,cache,True)
            self.assertEqual(result['inserted'],0)
            self.assertEqual(len(result['mismatches']),1)
if __name__=='__main__':unittest.main()
