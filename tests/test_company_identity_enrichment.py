import csv
from contextlib import closing
import sqlite3
import tempfile
from pathlib import Path
import unittest
from ingest.company_identity_enrichment import run, audit, import_evidence, category

class CompanyIdentityTests(unittest.TestCase):
    def test_classification(self):
        self.assertEqual(category('CITY OF SEATTLE')[0], 'public_or_institutional_candidate')
        self.assertEqual(category('EXAMPLE INDUSTRIES LLC')[0], 'business_name_candidate')

    def test_build_and_review_preservation(self):
        with tempfile.TemporaryDirectory() as tmp:
            dbpath = Path(tmp)/'test.sqlite'
            with closing(sqlite3.connect(dbpath)) as db:
                with db:
                    db.execute('CREATE TABLE company_candidate_catalog (group_id TEXT,display_name TEXT,facility_count INTEGER,states_json TEXT,industry_codes_json TEXT)')
                    db.executemany('INSERT INTO company_candidate_catalog VALUES (?,?,?,?,?)', [
                        ('g1','ACME INC',2,'["WA"]','["334413"]'),
                        ('g2','ACME CORPORATION',1,'["OR"]','["334413"]'),
                        ('g3','CITY OF SEATTLE',1,'["WA"]','[]')])
            csvpath=Path(tmp)/'companies.csv'
            csvpath.write_text('company_id,name_en\nCO-ACME,Acme Inc\n',encoding='utf-8')
            self.assertEqual(run(dbpath,csvpath)['organization_candidates'],3)
            self.assertEqual(run(dbpath,csvpath,True)['duplicate_review_pairs'],1)
            with closing(sqlite3.connect(dbpath)) as db:
                with db:
                    db.execute("UPDATE company_identity_duplicate_review SET review_status='rejected'")
            run(dbpath,csvpath,True)
            with closing(sqlite3.connect(dbpath)) as db:
                self.assertEqual(db.execute('SELECT review_status FROM company_identity_duplicate_review').fetchone()[0],'rejected')
            self.assertEqual(audit(dbpath)['candidates'],3)
            evidence=Path(tmp)/'evidence.csv'
            evidence.write_text('group_id,source_url,source_publisher,official_name,observed_at\ng1,https://example.gov/company,State Registry,ACME INC,2026-11-24\n',encoding='utf-8')
            self.assertEqual(import_evidence(dbpath,evidence,True)['evidence_rows'],1)
            self.assertEqual(audit(dbpath)['official_evidence_rows'],1)

if __name__ == '__main__':
    unittest.main()
