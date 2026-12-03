import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from ingest.company_public_explorer import detail


class SecCandidateDetailTests(unittest.TestCase):
    def test_candidate_never_confirmed_and_profile_fields(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'test.sqlite'
            gid = 'FRS-NAME-' + 'a' * 20
            with closing(sqlite3.connect(path)) as db:
                db.executescript('''
                    CREATE TABLE company_candidate_catalog(group_id TEXT,display_name TEXT,facility_count INTEGER,states_json TEXT,industry_codes_json TEXT,reported_roles_json TEXT);
                    CREATE TABLE frs_organization_links(group_id TEXT,registry_id TEXT,affiliation_type TEXT);
                    CREATE TABLE frs_national_facility(registry_id TEXT,primary_name TEXT,street TEXT,city TEXT,state TEXT);
                    CREATE TABLE company_sec_match_review(group_id TEXT,cik TEXT,review_status TEXT);
                    CREATE TABLE company_sec_issuers(cik TEXT,official_name TEXT);
                    CREATE TABLE company_sec_profiles(cik TEXT,profile_json TEXT,source_url TEXT);
                ''')
                db.execute('INSERT INTO company_candidate_catalog VALUES (?,?,?,?,?,?)', (gid,'Example',0,'[]','[]','[]'))
                db.execute('INSERT INTO company_sec_match_review VALUES (?,?,?)', (gid,'0000000001','pending'))
                db.execute('INSERT INTO company_sec_issuers VALUES (?,?)', ('0000000001','Example Inc'))
                db.execute('INSERT INTO company_sec_profiles VALUES (?,?,?)', ('0000000001',json.dumps({'cik':'0000000001','sic_description':'Manufacturing','business_address':{'city':'Seattle'}}),'https://www.sec.gov/example'))
                db.commit()
            result = detail(path, gid)
            self.assertEqual(len(result['sec_candidates']), 1)
            candidate = result['sec_candidates'][0]
            self.assertFalse(candidate['identity_confirmed'])
            self.assertEqual(candidate['review_status'], 'pending')
            self.assertEqual(candidate['sic_description'], 'Manufacturing')
            self.assertEqual(candidate['business_address']['city'], 'Seattle')

    def test_no_sec_tables_backward_compatible(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'test.sqlite'
            gid = 'FRS-NAME-' + 'b' * 20
            with closing(sqlite3.connect(path)) as db:
                db.executescript('''CREATE TABLE company_candidate_catalog(group_id TEXT,display_name TEXT,facility_count INTEGER,states_json TEXT,industry_codes_json TEXT,reported_roles_json TEXT);
                    CREATE TABLE frs_organization_links(group_id TEXT,registry_id TEXT,affiliation_type TEXT);
                    CREATE TABLE frs_national_facility(registry_id TEXT,primary_name TEXT,street TEXT,city TEXT,state TEXT);''')
                db.execute('INSERT INTO company_candidate_catalog VALUES (?,?,?,?,?,?)', (gid,'Example',0,'[]','[]','[]'))
                db.commit()
            self.assertEqual(detail(path, gid)['sec_candidates'], [])
