import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from ingest.company_public_explorer import search, detail

class CompanyPublicExplorerTests(unittest.TestCase):
    def test_search_detail_and_sources(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'sample.sqlite'
            with closing(sqlite3.connect(path)) as db:
                db.executescript('''
                    CREATE TABLE company_candidate_catalog(group_id TEXT,display_name TEXT,facility_count INTEGER,states_json TEXT,industry_codes_json TEXT,reported_roles_json TEXT);
                    CREATE TABLE frs_organization_links(group_id TEXT,registry_id TEXT,affiliation_type TEXT);
                    CREATE TABLE frs_national_facility(registry_id TEXT,primary_name TEXT,street TEXT,city TEXT,state TEXT);
                ''')
                gid='FRS-NAME-'+'a'*20
                db.execute('INSERT INTO company_candidate_catalog VALUES(?,?,?,?,?,?)',(gid,'TEST INDUSTRIES INC',1,json.dumps(['WA']),json.dumps(['334413']),json.dumps({'OWNER':1})))
                db.execute('INSERT INTO frs_organization_links VALUES(?,?,?)',(gid,'110000000001','OWNER'))
                db.execute('INSERT INTO frs_national_facility VALUES(?,?,?,?,?)',('110000000001','TEST PLANT','1 MAIN ST','SEATTLE','WA'))
                db.commit()
            found=search(path,q='TEST',state='WA',naics='334')
            self.assertEqual(found['total'],1)
            self.assertNotIn('identity_status',found['rows'][0])
            item=detail(path,gid)
            self.assertEqual(item['facility_total'],1)
            self.assertIn('110000000001',item['facilities'][0]['source_url'])
            self.assertEqual(item['reported_relationships'][0]['type'],'OWNER')
            self.assertEqual(search(path,q='NOT FOUND')['total'],0)

    def test_validation(self):
        with self.assertRaises(ValueError):
            search('missing.sqlite',naics='xyz')
        with self.assertRaises(ValueError):
            detail('missing.sqlite','invalid')

if __name__=='__main__': unittest.main()
