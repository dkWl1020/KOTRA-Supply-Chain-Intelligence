import json
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest
from ingest.sec_business_candidate_store import import_candidates, get_candidate

class CandidateStoreTests(unittest.TestCase):
    def test_dry_run_apply_idempotence_and_private_api(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); db=root/'test.sqlite';cache=root/'cache';cache.mkdir()
            with closing(sqlite3.connect(db)) as conn:
                with conn:
                    conn.execute('CREATE TABLE company_sec_profiles(cik TEXT PRIMARY KEY)')
                    conn.execute("INSERT INTO company_sec_profiles VALUES ('0000000123')")
            rec={'cik':'0000000123','filing_url':'https://www.sec.gov/Archives/edgar/data/123/abc/a.htm',
                 'filing_date':'2026-02-01','excerpt':'business '+('text '*200),
                 'source_sha256':'a'*64,'collected_at':'2026-11-28', 'extraction_status':'review_required'}
            (cache/'0000000123.json').write_text(json.dumps(rec),encoding='utf-8')
            self.assertEqual(import_candidates(db,cache)['eligible'],1)
            self.assertEqual(import_candidates(db,cache,apply=True)['inserted'],1)
            self.assertEqual(import_candidates(db,cache,apply=True)['existing'],1)
            result=get_candidate(db,'123')
            self.assertEqual(result['candidates'][0]['review_status'],'pending')
            self.assertNotIn('excerpt',result['candidates'][0])
    def test_reject_bad_url(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache=Path(tmp);(cache/'0000000123.json').write_text(json.dumps({'cik':'0000000123','filing_url':'https://evil.example/Archives/edgar/data/x', 'source_sha256':'a'*64,'excerpt':'x'*1000,'extraction_status':'review_required'}))
            r=import_candidates(cache_dir=cache)
            self.assertEqual(r['eligible'],0)
            self.assertEqual(len(r['rejected']),1)
if __name__=='__main__':unittest.main()
