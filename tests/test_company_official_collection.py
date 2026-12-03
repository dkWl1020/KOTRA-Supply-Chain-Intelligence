import json
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest
from ingest.company_official_collection import parse_sec, build, audit


class OfficialCollectionTests(unittest.TestCase):
    def test_parse_sec(self):
        raw = json.dumps({'0': {'cik_str': 123, 'title': 'ACME INC', 'ticker': 'ACME'}}).encode()
        self.assertEqual(parse_sec(raw), [('0000000123', 'ACME INC', 'ACME')])
        with self.assertRaises(ValueError):
            parse_sec(b'{}')

    def test_apply_preserves_review_and_does_not_modify_identity(self):
        with tempfile.TemporaryDirectory() as temp:
            dbpath = Path(temp) / 'test.sqlite'
            cache = Path(temp) / 'sec.json'
            cache.write_text(json.dumps({'0': {'cik_str': 123, 'title': 'ACME CORPORATION', 'ticker': 'ACME'}}))
            with closing(sqlite3.connect(dbpath)) as db:
                db.execute('CREATE TABLE company_identity_candidates (group_id TEXT, display_name TEXT)')
                db.execute('INSERT INTO company_identity_candidates VALUES (?,?)', ('g1', 'ACME INC'))
                db.commit()
            self.assertEqual(build(dbpath, cache)['review_matches'], 1)
            self.assertEqual(build(dbpath, cache, True)['matched_groups'], 1)
            with closing(sqlite3.connect(dbpath)) as db:
                db.execute("UPDATE company_sec_match_review SET review_status='rejected'")
                db.commit()
            build(dbpath, cache, True)
            self.assertEqual(audit(dbpath)['review_statuses'], {'rejected': 1})


if __name__ == '__main__':
    unittest.main()
