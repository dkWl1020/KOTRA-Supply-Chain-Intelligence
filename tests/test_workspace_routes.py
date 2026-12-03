import json
import sqlite3
import tempfile
import threading
import unittest
from contextlib import closing
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen
from urllib.request import Request
from unittest.mock import patch

from api.server import Handler
from api.workspace_data import browse, facility, map_data


class WorkspaceTests(unittest.TestCase):
    def test_echo_overlay_requires_matching_accepted_evidence_and_preserves_source(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.executescript('''CREATE TABLE frs_echo_industry_codes(registry_id,scheme,code);
                CREATE TABLE frs_echo_facility_profile(registry_id,response_sha256);
                CREATE TABLE frs_echo_external_evidence(registry_id,response_sha256,fetch_status,http_status,review_status);''')
            db.execute("UPDATE unified_search_facility SET industry_codes_json='[]'")
            db.execute("INSERT INTO frs_echo_industry_codes VALUES('110000000001','NAICS','334413')")
            db.execute("INSERT INTO frs_echo_facility_profile VALUES('110000000001','hash')")
            db.execute("INSERT INTO frs_echo_external_evidence VALUES('110000000001','hash','downloaded',200,'pending')")
        before=self.path.read_bytes()
        self.assertEqual(browse(self.path,{'kind':'facilities','naics':'334413'})['total'],1)
        self.assertEqual(facility(self.path,'110000000001')['industry_codes'],['334413'])
        self.assertEqual(self.path.read_bytes(),before)
        with closing(sqlite3.connect(self.path)) as db,db:
            db.execute("UPDATE frs_echo_external_evidence SET review_status='rejected'")
        self.assertEqual(browse(self.path,{'kind':'facilities','naics':'334413'})['total'],0)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'fixture.sqlite'
        with closing(sqlite3.connect(self.path)) as db:
            db.executescript('''CREATE TABLE company_candidate_catalog(group_id,display_name,facility_count,states_json,industry_codes_json);
                CREATE TABLE unified_search_facility(registry_id,name,street,city,state,industry_codes_json,industry_titles_json,source_url,
                  county,postal,site_type,organization_names_json,curated_companies_json,search_name,campus_key);
                CREATE TABLE frs_organization_links(group_id,registry_id,affiliation_type);
                CREATE TABLE frs_organization_name_groups(group_id,display_name);''')
            db.executemany('INSERT INTO company_candidate_catalog VALUES(?,?,?,?,?)', [
                ('g1', 'Zulu', 5, '["OR"]', '["334413"]'), ('g2', 'Alpha', 2, '["CA"]', '["311"]'),
                ('g3', '100% Real', 1, '["OR"]', '[]')])
            db.execute('INSERT INTO unified_search_facility VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                       ('110000000001', 'Zulu facility', 'Street', 'Portland', 'OR', '["334413"]', '["Semiconductor"]',
                        'https://example.invalid', 'County', '', 'site', '["Zulu"]', '[]', 'ZULU FACILITY', ''))
            db.execute('INSERT INTO frs_organization_links VALUES(?,?,?)', ('g1','110000000001','reported operator'))
            db.execute('INSERT INTO frs_organization_name_groups VALUES(?,?)', ('g1','Zulu'))
            db.commit()

    def test_filter_sort_paginate_readonly(self):
        original = self.path.read_bytes()
        result = browse(self.path, {'sort':'name', 'limit':'1','offset':'1'})
        self.assertEqual(result['total'], 3)
        self.assertEqual(result['rows'][0]['name'], 'Alpha')
        self.assertEqual(browse(self.path, {'state':'OR','naics':'334'})['total'], 1)
        self.assertEqual(self.path.read_bytes(), original)

    def test_literal_query_and_invalid_sort(self):
        self.assertEqual(browse(self.path, {'q':'%'})['total'], 1)
        self.assertEqual(browse(self.path, {'q':"' OR 1=1 --"})['total'], 0)
        for params in ({'sort':'name;DROP TABLE x'}, {'kind':'other'}, {'limit':'500'}, {'offset':'-1'}, {'state':'ORX'}):
            with self.assertRaises(ValueError):
                browse(self.path, params)

    def test_facility_search_and_profile(self):
        self.assertEqual(browse(self.path, {'kind':'facilities','q':'Zulu','state':'OR'})['total'], 1)
        item = facility(self.path, '110000000001')
        self.assertEqual(item['organizations'][0]['affiliation_type'], 'reported operator')
        self.assertEqual(item['industry_titles'], ['Semiconductor'])
        self.assertIsNone(facility(self.path, '110000000002'))
        with self.assertRaises(ValueError):
            facility(self.path, '../secret')

    def test_map_bounds_clusters_and_no_fabricated_points(self):
        with closing(sqlite3.connect(self.path))as db,db:
            db.execute('CREATE TABLE frs_facility_enrichment(registry_id,latitude,longitude)')
            db.execute('INSERT INTO frs_facility_enrichment VALUES(?,?,?)',('110000000001',45.5,-122.6))
        original=self.path.read_bytes()
        d=map_data(self.path,{'bbox':'-123,45,-122,46','zoom':'8','naics':'334'})
        self.assertEqual(facility(self.path,'110000000001')['coordinates']['latitude'],45.5)
        self.assertEqual(d['total'],1);self.assertEqual(d['markers'][0]['count'],1)
        self.assertEqual(map_data(self.path,{'bbox':'-170,50,-130,72'})['total'],0)
        for bbox in ('nan,0,1,2','-180,-90,181,90','2,2,1,0','1,2,3'):
            with self.assertRaises(ValueError):map_data(self.path,{'bbox':bbox})
        self.assertEqual(original,self.path.read_bytes())

    def test_map_bbox_crossing_dateline_keeps_canonical_source_longitude(self):
        with closing(sqlite3.connect(self.path))as db,db:
            db.execute('CREATE TABLE frs_facility_enrichment(registry_id,latitude,longitude)')
            db.execute('INSERT INTO frs_facility_enrichment VALUES(?,?,?)',('110000000001',55,179.5))
        original=self.path.read_bytes()
        d=map_data(self.path,{'bbox':'170,50,-170,60','zoom':'4'})
        self.assertEqual(d['total'],1);self.assertEqual(d['rows'][0]['longitude'],179.5)
        self.assertEqual(map_data(self.path,{'bbox':'-170,50,170,60','zoom':'4'})['total'],0)
        self.assertEqual(original,self.path.read_bytes())

    def test_facility_missing_or_invalid_coordinate_has_no_map_point(self):
        self.assertIsNone(facility(self.path,'110000000001')['coordinates'])
        with closing(sqlite3.connect(self.path))as db,db:
            db.execute('CREATE TABLE frs_facility_enrichment(registry_id,latitude,longitude)')
            db.execute('INSERT INTO frs_facility_enrichment VALUES(?,?,?)',('110000000001',999,-122.6))
        self.assertIsNone(facility(self.path,'110000000001')['coordinates'])

    def test_http_aliases_and_legacy_pages(self):
        server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.addCleanup(server.server_close)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            base = 'http://127.0.0.1:' + str(server.server_port)
            for route in ('/', '/dashboard', '/discovery/', '/companies/g1', '/facilities/110000000001',
                          '/industries', '/regions','/map','/supply-chain','/research'):
                with urlopen(base+route, timeout=5) as response:
                    self.assertIn(b'workspace.js', response.read(), route)
            for route in ('/index.html','/regional_economy.html','/workspace.css','/workspace.js'):
                with urlopen(base+route, timeout=5) as response:
                    self.assertEqual(response.status, 200)
            with self.assertRaises(HTTPError) as caught:
                urlopen(base+'/%2e%2e/api/server.py', timeout=5)
            self.assertEqual(caught.exception.code, 404)
        finally:
            server.shutdown()
            thread.join()

    def test_http_research_and_graph_resolve_core_db_before_legacy_routes(self):
        server=ThreadingHTTPServer(('127.0.0.1',0),Handler);self.addCleanup(server.server_close)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        base='http://127.0.0.1:'+str(server.server_port)
        try:
            with patch('api.research.save',return_value={'id':'fixture'})as save:
                request=Request(base+'/api/workspace/research/items',data=b'{"kind":"company","entity_id":"fixture"}',headers={'Content-Type':'application/json'})
                with urlopen(request)as r:self.assertEqual(json.load(r)['id'],'fixture')
                self.assertTrue(save.call_args.args[2].name.endswith('.sqlite'))
            with patch('api.research.read',return_value={'document':{}}),patch('api.document_export.export',return_value=(b'fixture-docx','application/vnd.openxmlformats-officedocument.wordprocessingml.document')):
                with urlopen(base+'/api/workspace/research/reports/fixture/export?format=docx')as r:
                    self.assertEqual(r.headers['Content-Disposition'],'attachment; filename="kotra_report.docx"')
                    self.assertEqual(r.read(),b'fixture-docx')
            with patch('api.evidence_graph.network',return_value={'nodes':[],'edges':[]})as network:
                with urlopen(base+'/api/workspace/network?company=fixture&hops=3')as r:self.assertEqual(json.load(r)['edges'],[])
                self.assertEqual(network.call_args.args[2],3)
        finally:server.shutdown();thread.join()


if __name__ == '__main__':
    unittest.main()
