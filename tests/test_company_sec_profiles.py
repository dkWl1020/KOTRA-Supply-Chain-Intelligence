import json
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest
from ingest.company_sec_profiles import parse_profile, build, audit


class SecProfileTests(unittest.TestCase):
    def test_parse_and_cik_guard(self):
        raw=json.dumps({'cik':123,'name':'EXAMPLE INC','sic':'3674','addresses':{'business':{'city':'Seattle'}}}).encode()
        self.assertEqual(parse_profile(raw,'0000000123')['business_address']['city'],'Seattle')
        with self.assertRaises(ValueError):
            parse_profile(raw,'0000000456')

    def test_build_preserves_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=Path(tmp)/'test.sqlite'
            cache=Path(tmp)/'cache';cache.mkdir()
            with closing(sqlite3.connect(db)) as conn, conn:
                conn.execute('CREATE TABLE company_sec_match_review (group_id TEXT,cik TEXT,match_basis TEXT,review_status TEXT)')
                conn.execute('CREATE TABLE company_sec_issuers (cik TEXT,official_name TEXT)')
                conn.execute('CREATE TABLE frs_organization_name_groups (group_id TEXT,display_name TEXT)')
                conn.execute("INSERT INTO company_sec_match_review VALUES ('g','0000000123','exact','pending')")
                conn.execute("INSERT INTO company_sec_issuers VALUES ('0000000123','EXAMPLE INC')")
                conn.execute("INSERT INTO frs_organization_name_groups VALUES ('g','EXAMPLE INC')")
            (cache/'0000000123.json').write_text(json.dumps({'cik':123,'name':'EXAMPLE INC'}))
            self.assertEqual(build(db,cache,True)['evaluated_pairs'],1)
            self.assertEqual(audit(db)['review_statuses'],{'pending':1})
            self.assertEqual(build(db,cache,True)['evaluated_pairs'],1)
            self.assertEqual(audit(db)['profiles'],1)

if __name__=='__main__':unittest.main()
