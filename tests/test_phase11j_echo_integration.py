import json
import sqlite3
import tempfile
import threading
import unittest
from contextlib import closing
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.request import urlopen
from ingest.phase11i_echo_bulk import DDL
from ingest.phase11j_echo_integration import run, extract
from ingest.epa_facility_platform import query, map_points, detail, handler_factory

RID='110000000001'
CID='EPA-'+'a'*16


def sample(rid=RID):
    return {'registry_id':rid,'endpoint_url':'https://echodata.epa.gov/echo/dfr_rest_services.get_dfr?p_id='+rid+'&output=JSON',
            'response_sha256':'a'*64,'fetched_at_utc':'2026-11-30T00:00:00Z','fetch_status':'downloaded',
            'http_status':200,'error_type':None,'review_status':'pending', 'response_json':json.dumps({'Results':{
                'Message':'Success','RegistryID':rid,'Permits':[
                    {'EPASystem':'FRS','SourceID':rid,'FacilityName':'Not a legal entity'},
                    {'EPASystem':'ICIS-NPDES','SourceID':'WA1','NAICS':'334413','SIC':'3674 3679','FacilityName':'Permit facility'}],
                'NAICS':{'Sources':[{'NAICSCodes':[{'SourceID':'WA1','EPASystem':'ICIS-NPDES','NAICSCode':'334413','NAICSDesc':'Semiconductors'},
                    {'SourceID':'wrong','EPASystem':'ICIS-NPDES','NAICSCode':'111111'}]}]},
                'EnforcementComplianceSummaries':{'Summaries':[{'Statute':'CWA','CurrentStatus':'Undetermined'}]}}})}


class EchoIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'test.sqlite'
        with closing(sqlite3.connect(self.path)) as db:
            db.execute(DDL)
            db.executescript('''CREATE TABLE frs_national_facility(registry_id TEXT PRIMARY KEY);
                CREATE TABLE frs_facility_enrichment(registry_id TEXT PRIMARY KEY,naics_json TEXT,sic_json TEXT,industry_status TEXT,address_status TEXT,organization_links INTEGER,reported_roles_json TEXT,source_archive_sha256 TEXT);
                CREATE TABLE frs_organization_links(registry_id TEXT);
                CREATE TABLE epa_facility_candidates(candidate_id TEXT,name TEXT,region_id TEXT,latitude REAL,longitude REAL,address TEXT,source_url TEXT,status TEXT,manufacturing_confirmed INTEGER);
                CREATE TABLE epa_facility_metadata(candidate_id TEXT,registry_id TEXT,county_fips TEXT,naics_codes TEXT,epa_object_id TEXT,address TEXT);''')
            db.execute('INSERT INTO frs_national_facility VALUES(?)',(RID,))
            db.execute('INSERT INTO frs_facility_enrichment VALUES(?,?,?,?,?,?,?,?)',(RID,'[]','[]','unknown','complete',0,'[]','original'))
            db.execute('INSERT INTO epa_facility_candidates VALUES(?,?,?,?,?,?,?,?,?)',(CID,'Facility','US-WA',47.,-122.,'Address','https://epa.gov','needs_review',0))
            db.execute('INSERT INTO epa_facility_metadata VALUES(?,?,?,?,?,?)',(CID,RID,'','',None,'Address'))
            r=sample(); db.execute('INSERT INTO frs_echo_external_evidence VALUES(:registry_id,:endpoint_url,:response_sha256,:response_json,:fetch_status,:http_status,:error_type,:fetched_at_utc,:review_status)',r)
            db.commit()

    def test_validation_and_explicit_code_sources(self):
        r=sample(); p=extract(r)
        self.assertEqual({x['code'] for x in p['naics']},{'334413'})
        self.assertEqual({x['code'] for x in p['sic']},{'3674','3679'})
        self.assertFalse(p['operator_verified'])
        for update in ({'response_json':'{}'},{'registry_id':'110000000002'}, {'review_status':'rejected'}, {'endpoint_url':'https://evil.example/'}, {'http_status':403}):
            with self.assertRaises(ValueError): extract(dict(r,**update))

    def test_dry_run_and_atomic_repeat(self):
        self.assertEqual(run(self.path)['counts']['frs_unknown_with_echo_naics'],1)
        with closing(sqlite3.connect(self.path)) as db:
            self.assertIsNone(db.execute("SELECT name FROM sqlite_master WHERE name='frs_echo_facility_profile'").fetchone())
        for _ in range(2): self.assertEqual(run(self.path,True)['written_profiles'],1)
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM frs_echo_industry_codes').fetchone()[0],3)
            self.assertEqual(db.execute('SELECT industry_status FROM frs_facility_enrichment').fetchone()[0],'unknown')
            self.assertEqual(db.execute('SELECT COUNT(*) FROM frs_organization_links').fetchone()[0],0)
            db.execute("UPDATE frs_echo_external_evidence SET review_status='rejected'");db.commit()
        with self.assertRaises(ValueError): run(self.path,True)
        self.assertNotIn('echo_evidence',detail(self.path,CID))
        self.assertEqual(query(self.path,echo_naics='334')['total'],0)

    def test_list_map_detail_and_http(self):
        self.assertEqual(query(self.path,echo_naics='334')['total'],0)
        run(self.path,True)
        self.assertEqual(query(self.path,echo_naics='334',manufacturing='unknown')['total'],1)
        self.assertEqual(map_points(self.path,echo_naics='334')['total_geocoded_matches'],1)
        self.assertEqual(query(self.path,echo_naics='111')['total'],0)
        self.assertEqual(query(self.path,manufacturing='related')['total'],0)
        self.assertEqual(detail(self.path,CID)['echo_evidence']['registry_id'],RID)
        self.assertFalse(detail(self.path,CID)['manufacturing_verified'])
        server=ThreadingHTTPServer(('127.0.0.1',0),handler_factory(self.path))
        worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
        try:
            for suffix,key in [('/api/epa/facilities?echo_naics=334','total'),('/api/epa/map-points?echo_naics=334','total_geocoded_matches')]:
                with urlopen('http://127.0.0.1:'+str(server.server_port)+suffix,timeout=5) as resp:
                    self.assertEqual(json.load(resp)[key],1)
            with urlopen('http://127.0.0.1:'+str(server.server_port)+'/api/epa/detail?id='+CID,timeout=5) as resp:
                self.assertEqual(json.load(resp)['echo_evidence']['registry_id'],RID)
        finally:
            server.shutdown();worker.join();server.server_close()
