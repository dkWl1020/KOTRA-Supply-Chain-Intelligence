import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from ingest.company_catalog_expansion import build, search


class CatalogTests(unittest.TestCase):
    def test_build_search_and_preserve_curated(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'db.sqlite'
            with closing(sqlite3.connect(path)) as db:
                db.executescript('''
                    CREATE TABLE frs_organization_name_groups(group_id TEXT,display_name TEXT);
                    CREATE TABLE frs_organization_links(group_id TEXT,registry_id TEXT,affiliation_type TEXT);
                    CREATE TABLE frs_national_facility(registry_id TEXT,state TEXT,city TEXT);
                    CREATE TABLE unified_search_facility(registry_id TEXT,industry_codes_json TEXT);
                    CREATE TABLE curated_frs_match_candidates(company_id TEXT,group_id TEXT);
                    INSERT INTO frs_organization_name_groups VALUES ('g1','INTEL CORPORATION'),('g2','INTELLIGENT SYSTEMS');
                    INSERT INTO frs_organization_links VALUES ('g1','r1','OWNER'),('g1','r1','OPERATOR'),('g1','r2','OWNER');
                    INSERT INTO frs_national_facility VALUES ('r1','OR','Aloha'),('r2','CA','Folsom');
                    INSERT INTO unified_search_facility VALUES ('r1','["334413"]'),('r2','["334413"]');
                    INSERT INTO curated_frs_match_candidates VALUES ('CO-INTEL','g1');
                ''')
                db.commit()
            preview = build(path)
            self.assertEqual(preview['organization_candidates'],2)
            with closing(sqlite3.connect(path)) as db:
                self.assertNotIn('company_candidate_catalog', {x[0] for x in db.execute("SELECT name FROM sqlite_master")})
            self.assertEqual(build(path,apply=True)['facility_links'],2)
            self.assertEqual(build(path,apply=True)['facility_links'],2)
            data=search(path,'INTEL',state='OR',naics='334')
            self.assertEqual(data['total'],1)
            self.assertEqual(data['rows'][0]['facilities'],2)
            self.assertEqual(data['rows'][0]['curated_company_candidates'],['CO-INTEL'])
            self.assertEqual(search(path,'INTEL',state='WA')['total'],0)

    def test_missing_prerequisites(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'db.sqlite'
            with closing(sqlite3.connect(path)):
                pass
            with self.assertRaisesRegex(ValueError,'Missing prerequisite'):
                build(path)

if __name__ == '__main__':
    unittest.main()
