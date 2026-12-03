import csv
import io
import sqlite3
import tempfile
import unittest
import zipfile
from contextlib import closing
from pathlib import Path
from ingest.frs_national_combined import TABLES
from ingest.phase11g_frs_bulk_sync import run

class BulkSyncTests(unittest.TestCase):
    def test_full_refresh_preserves_geo_and_is_repeatable(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); db=root/'data.sqlite'; archive=root/'national_combined.zip'
            with closing(sqlite3.connect(db)) as conn:
                conn.execute('CREATE TABLE epa_facility_candidates(candidate_id TEXT PRIMARY KEY)')
                conn.execute('CREATE TABLE epa_facility_metadata(candidate_id TEXT, registry_id TEXT)')
                conn.execute("INSERT INTO epa_facility_metadata VALUES ('A','110000000001')")
                conn.execute('CREATE TABLE frs_organization_links (registry_id TEXT, affiliation_type TEXT)')
                conn.execute("INSERT INTO frs_organization_links VALUES ('110000000001','operator')")
                conn.commit()
            with zipfile.ZipFile(archive,'w') as z:
                for filename, (kind, columns) in TABLES.items():
                    output=io.StringIO(); writer=csv.DictWriter(output,fieldnames=columns); writer.writeheader()
                    row={key:'' for key in columns}; row['REGISTRY_ID']='110000000001'
                    if kind=='facility': row.update(PRIMARY_NAME='Facility',LOCATION_ADDRESS='10 Main',CITY_NAME='Seattle',STATE_CODE='WA')
                    if kind=='naics': row['NAICS_CODE']='334413'
                    writer.writerow(row);z.writestr(filename,output.getvalue())
            # Bootstrap official base tables with the existing importer, then exercise refresh.
            from ingest.frs_national_combined import run as import_frs
            import_frs(archive,db,True)
            with closing(sqlite3.connect(db)) as conn:
                conn.execute('CREATE TABLE frs_facility_enrichment (registry_id TEXT PRIMARY KEY, facility_name TEXT, street TEXT, city TEXT, county TEXT, state TEXT, postal TEXT, latitude REAL, longitude REAL, naics_json TEXT NOT NULL, sic_json TEXT NOT NULL, industry_status TEXT NOT NULL, address_status TEXT NOT NULL, organization_links INTEGER NOT NULL, reported_roles_json TEXT NOT NULL, source_archive_sha256 TEXT NOT NULL, classification_basis TEXT NOT NULL)')
                conn.execute("INSERT INTO frs_facility_enrichment VALUES ('110000000001','','','','','','',47.6,-122.3,'[]','[]','unknown','missing',0,'[]','','')")
                conn.commit()
            self.assertEqual(run(archive,db,root/'dry.json')['mode'],'dry_run')
            for i in range(2):
                result=run(archive,db,root/f'apply{i}.json',apply=True,backup_dir=root/'backups')
                self.assertEqual(result['after']['frs_facility_enrichment'],1)
                with closing(sqlite3.connect(db)) as conn:
                    row=conn.execute('SELECT latitude,longitude,industry_status FROM frs_facility_enrichment').fetchone()
                    self.assertEqual(row,(47.6,-122.3,'manufacturing_naics'))
    def test_missing_related_file_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); db=root/'db.sqlite'; z=root/'incomplete.zip'
            with closing(sqlite3.connect(db)) as conn:
                conn.execute('CREATE TABLE frs_national_facility(registry_id TEXT)')
                conn.execute('CREATE TABLE frs_national_related(registry_id TEXT)')
                conn.execute('CREATE TABLE frs_facility_enrichment(registry_id TEXT)')
                conn.commit()
            with zipfile.ZipFile(z,'w') as archive:
                archive.writestr('NATIONAL_FACILITY_FILE.CSV','REGISTRY_ID\n')
            with self.assertRaises(ValueError): run(z,db,root/'report.json')
