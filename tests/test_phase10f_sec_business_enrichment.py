import json
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest
from ingest.sec_business_enrichment import latest_10k, extract_candidate, apply

class SecBusinessTests(unittest.TestCase):
    def test_recent_10k_and_text(self):
        data={'filings':{'recent':{'form':['8-K','10-K'],'accessionNumber':['a','0000123456-26-000001'], 'primaryDocument':['x','report.htm'],'filingDate':['2026-01-01','2026-02-01']}}}
        self.assertEqual(latest_10k(data)['document'],'report.htm')
        self.assertEqual(extract_candidate(b'<html><p>Other content</p></html>')['extraction_status'],'not_found')
    def test_apply_is_idempotent_and_preserves_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=Path(tmp)/'test.sqlite';cache=Path(tmp)/'cache';cache.mkdir()
            with closing(sqlite3.connect(db)) as conn:
                with conn:
                    conn.execute('CREATE TABLE company_sec_profiles (cik TEXT PRIMARY KEY)')
                    conn.execute("INSERT INTO company_sec_profiles VALUES ('0000000123')")
            r={'cik':'0000000123','filing_url':'https://www.sec.gov/Archives/edgar/data/123/abc/report.htm',
               'filing_date':'2026-02-01','excerpt':'sample','source_sha256':'abc','collected_at':'2026-03-01', 'extraction_status':'review_required'}
            (cache/'0000000123.json').write_text(json.dumps(r))
            self.assertEqual(apply(db,cache)['stored_candidates'],1)
            self.assertEqual(apply(db,cache)['stored_candidates'],1)
            with closing(sqlite3.connect(db)) as conn:
                self.assertEqual(conn.execute('SELECT review_status FROM company_sec_business_candidates').fetchone()[0],'pending')
if __name__=='__main__':unittest.main()
