import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from ingest.epa_facility_platform import detail

class Phase11FEvidenceDetailTests(unittest.TestCase):
    def test_evidence_is_not_promoted_to_manufacturing_or_ownership(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'test.sqlite'
            with closing(sqlite3.connect(path)) as db:
                db.executescript("""
                    CREATE TABLE epa_facility_candidates(candidate_id TEXT,name TEXT,region_id TEXT,latitude REAL,longitude REAL,address TEXT,source_url TEXT,status TEXT,manufacturing_confirmed INTEGER);
                    CREATE TABLE epa_facility_metadata(candidate_id TEXT,registry_id TEXT,county_fips TEXT,naics_codes TEXT,address TEXT,epa_object_id TEXT);
                    CREATE TABLE frs_facility_evidence_backfill(registry_id TEXT,sic_only_codes_json TEXT,raw_organization_names_json TEXT,raw_organization_roles_json TEXT,raw_organization_count INTEGER,evidence_status TEXT,source_archive_sha256 TEXT);
                """)
                cid='EPA-'+'a'*16
                db.execute('INSERT INTO epa_facility_candidates VALUES(?,?,?,?,?,?,?,?,?)',(cid,'Test','US-WA',47.,-122.,'Address','https://www.epa.gov','candidate',0))
                db.execute('INSERT INTO epa_facility_metadata VALUES(?,?,?,?,?,?)',(cid,'R1','',None,'Address',None))
                db.execute('INSERT INTO frs_facility_evidence_backfill VALUES(?,?,?,?,?,?,?)',('R1','["3674"]','[]','[]',0,'evidence_only_not_verified','sha'))
                db.commit()
            result=detail(str(path),cid)
            self.assertEqual(result['frs_evidence_backfill']['sic_reference_codes'],['3674'])
            self.assertFalse(result['frs_evidence_backfill']['naics_inferred'])
            self.assertFalse(result['frs_evidence_backfill']['ownership_verified'])

    def test_missing_evidence_table_remains_optional(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'test.sqlite'
            with closing(sqlite3.connect(path)) as db:
                db.executescript("""
                    CREATE TABLE epa_facility_candidates(candidate_id TEXT,name TEXT,region_id TEXT,latitude REAL,longitude REAL,address TEXT,source_url TEXT,status TEXT,manufacturing_confirmed INTEGER);
                    INSERT INTO epa_facility_candidates VALUES('EPA-aaaaaaaaaaaaaaaa','Test','US-WA',47,-122,'A','https://www.epa.gov','candidate',0);
                """)
                db.commit()
            self.assertNotIn('frs_evidence_backfill',detail(str(path),'EPA-aaaaaaaaaaaaaaaa'))
