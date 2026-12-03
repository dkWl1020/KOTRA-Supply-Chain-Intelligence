import csv
import sqlite3
import tempfile
import unittest
from pathlib import Path
from contextlib import closing
from ingest.company_facility_unification import run, profile
from ingest.frs_entity_resolution import DDL as GROUP_DDL
from ingest.frs_national_combined import DDL as FRS_DDL

class UnificationTests(unittest.TestCase):
    def test_matching_and_idempotence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            dbpath=root/'db.sqlite'
            csvpath=root/'companies.csv'
            with csvpath.open('w',newline='',encoding='utf-8') as f:
                writer=csv.writer(f);writer.writerow(['company_id','name_en','aliases']);writer.writerow(['CO-1','Micron Technology Inc','Micron']);writer.writerow(['CO-2','Unmatched Corp',''])
            with closing(sqlite3.connect(dbpath)) as db:
                db.executescript(FRS_DDL)
                db.executescript(GROUP_DDL)
                db.execute('INSERT INTO frs_organization_name_groups VALUES (?,?,?,?,?)',('FRS-NAME-1','MICRON TECHNOLOGY INC','MICRON TECHNOLOGY INC',1,1))
                db.execute('INSERT INTO frs_national_facility VALUES (?,?,?,?,?,?,?,?,?,?,?)',('1101','MICRON PLANT','ST','CITY','COUNTY','ID','1','STATIONARY','https://epa.gov','','a'*64))
                db.execute('INSERT INTO frs_organization_links VALUES (?,?,?,?,?,?,?)',('1101','hash','FRS-NAME-1','MICRON TECHNOLOGY INC','OWNER','RCRAINFO','a'*64))
                db.commit()
            dry=run(dbpath,csvpath)
            self.assertEqual(dry['candidate_links'],1)
            self.assertEqual(dry['companies_without_candidates'],1)
            self.assertEqual(run(dbpath,csvpath,True)['status'],'imported')
            self.assertEqual(run(dbpath,csvpath,True)['candidate_links'],1)
            self.assertEqual(profile(dbpath,'CO-1')['rows'][0]['affiliation_type'],'OWNER')
    def test_missing_db(self):
        with tempfile.TemporaryDirectory() as tmp:
            csvpath=Path(tmp)/'companies.csv'
            csvpath.write_text('company_id,name_en,aliases\nC,Test,\n')
            with self.assertRaises(FileNotFoundError):
                run(Path(tmp)/'missing.sqlite',csvpath)

if __name__=='__main__': unittest.main()
