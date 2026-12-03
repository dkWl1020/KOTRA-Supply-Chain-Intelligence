import csv
import sqlite3
import tempfile
import unittest
from pathlib import Path
from contextlib import closing
from ingest.company_unification_intelligence import coverage, profile


class CompanyIntelligenceTests(unittest.TestCase):
    def test_coverage_profile_and_windows_cleanup(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            csvfile = root / 'companies.csv'
            with csvfile.open('w',newline='',encoding='utf-8') as f:
                writer=csv.DictWriter(f,fieldnames=['company_id','name_en','aliases'])
                writer.writeheader()
                writer.writerow({'company_id':'CO-MICRON','name_en':'Micron','aliases':''})
                writer.writerow({'company_id':'CO-INTEL','name_en':'Intel Corporation','aliases':''})
            dbfile=root/'db.sqlite'
            with closing(sqlite3.connect(dbfile)) as db:
                db.executescript('''
                CREATE TABLE curated_frs_match_candidates(company_id TEXT,group_id TEXT,match_basis TEXT,curated_name TEXT,frs_name TEXT,facility_count INT,match_status TEXT,assessed_at TEXT);
                CREATE TABLE frs_organization_name_groups(group_id TEXT,display_name TEXT,normalized_name TEXT,distinct_facilities INT);
                CREATE TABLE frs_organization_links(group_id TEXT,registry_id TEXT,affiliation_type TEXT,program_system TEXT);
                CREATE TABLE frs_national_facility(registry_id TEXT,primary_name TEXT,street TEXT,city TEXT,county TEXT,state TEXT,postal TEXT,site_type TEXT,detail_url TEXT);
                CREATE TABLE frs_national_related(registry_id TEXT,kind TEXT);
                INSERT INTO frs_organization_name_groups VALUES ('g1','MICRON TECHNOLOGY INC','MICRON TECHNOLOGY INC',3);
                INSERT INTO frs_organization_name_groups VALUES ('g2','OMICRON','OMICRON',1);
                INSERT INTO frs_organization_name_groups VALUES ('g3','INTEL CORPORATION','INTEL CORPORATION',1);
                INSERT INTO curated_frs_match_candidates VALUES ('CO-INTEL','g3','exact_curated_name','Intel Corporation','INTEL CORPORATION',1,'name_candidate','now');
                INSERT INTO frs_organization_links VALUES ('g3','11001','OWNER','RCRAINFO');
                INSERT INTO frs_national_facility VALUES ('11001','Intel site','123 Road','Hillsboro','Washington','OR','97000','STATIONARY','https://epa.gov');
                ''')
                db.commit()
            report=coverage(dbfile,csvfile)
            self.assertEqual(report['without_exact_name_candidates'],1)
            self.assertEqual([x['name'] for x in report['unmatched_examples'][0]['suggestions']],['MICRON TECHNOLOGY INC'])
            micron=profile(dbfile,csvfile,'CO-MICRON')
            self.assertEqual(micron['rows'],[])
            intel=profile(dbfile,csvfile,'CO-INTEL')
            self.assertEqual(intel['rows'][0]['reported_role'],'owner_reported')
            self.assertFalse(intel['rows'][0]['relationship_verified'])
            # TemporaryDirectory deletion on Windows detects leaked SQLite handles.

    def test_validation(self):
        with self.assertRaises(ValueError):
            coverage('none.sqlite','none.csv',limit=0)
        with self.assertRaises(ValueError):
            profile('none.sqlite','none.csv','CO-X',limit=True)
