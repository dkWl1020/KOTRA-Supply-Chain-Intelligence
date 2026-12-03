import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from ingest.epa_facility_platform import detail


class Phase11BIntegrationTest(unittest.TestCase):
    def test_frs_enrichment_visible_only_for_matching_registry(self):
        with tempfile.TemporaryDirectory() as tmp:
            dbpath = Path(tmp) / 'test.sqlite'
            with closing(sqlite3.connect(dbpath)) as db:
                db.executescript("""
                    CREATE TABLE epa_facility_candidates (
                      candidate_id TEXT PRIMARY KEY, name TEXT, region_id TEXT,
                      latitude REAL, longitude REAL, address TEXT, source_url TEXT,
                      status TEXT, manufacturing_confirmed INTEGER);
                    CREATE TABLE epa_facility_metadata (
                      candidate_id TEXT PRIMARY KEY, registry_id TEXT, county_fips TEXT,
                      naics_codes TEXT, epa_object_id TEXT, address TEXT,
                      source_sha256 TEXT, source_file TEXT);
                    CREATE TABLE frs_facility_enrichment (
                      registry_id TEXT PRIMARY KEY, naics_json TEXT, sic_json TEXT,
                      industry_status TEXT, address_status TEXT,
                      organization_links INTEGER, reported_roles_json TEXT,
                      source_archive_sha256 TEXT);
                """)
                for n, rid in [('a','R1'), ('b','R2')]:
                    cid='EPA-'+n*16
                    db.execute('INSERT INTO epa_facility_candidates VALUES (?,?,?,?,?,?,?,?,?)',
                               (cid,'Facility', 'US-WA',47.,-122.,'Address','https://epa.gov','needs_review',0))
                    db.execute('INSERT INTO epa_facility_metadata VALUES (?,?,?,?,?,?,?,?)',
                               (cid,rid,'','334',None,'Address','hash','source'))
                db.execute('INSERT INTO frs_facility_enrichment VALUES (?,?,?,?,?,?,?,?)',
                           ('R1',json.dumps(['334111']),json.dumps(['3674']),
                            'manufacturing_naics','complete',2,json.dumps(['operator']), 'sha'))
                db.commit()
            result=detail(dbpath,'EPA-'+'a'*16)
            self.assertEqual(result['frs_enrichment']['naics_codes'],['334111'])
            self.assertEqual(result['frs_enrichment']['reported_organization_links'],2)
            self.assertFalse(result['frs_enrichment']['ownership_verified'])
            self.assertNotIn('frs_enrichment',detail(dbpath,'EPA-'+'b'*16))

    def test_legacy_db_without_enrichment(self):
        with tempfile.TemporaryDirectory() as tmp:
            dbpath=Path(tmp)/'test.sqlite'
            with closing(sqlite3.connect(dbpath)) as db:
                db.execute('CREATE TABLE epa_facility_candidates (candidate_id TEXT, name TEXT, region_id TEXT, latitude REAL, longitude REAL, address TEXT, source_url TEXT, status TEXT, manufacturing_confirmed INTEGER)')
                db.execute('INSERT INTO epa_facility_candidates VALUES (?,?,?,?,?,?,?,?,?)',
                           ('EPA-'+'c'*16,'Legacy','US-WA',None,None,'Address','https://epa.gov','needs_review',0))
                db.commit()
            self.assertNotIn('frs_enrichment',detail(dbpath,'EPA-'+'c'*16))


if __name__ == '__main__':
    unittest.main()
