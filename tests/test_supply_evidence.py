import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from ingest.supply_evidence import DDL, LAYERS, mentions, store_sec, freight_rows, layer_snapshot, collect_sec
from api.supply_evidence import browse

class Phase13(unittest.TestCase):
    def test_mentions_and_search(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'db.sqlite'
            with closing(sqlite3.connect(p)) as db:
                db.executescript(DDL)
                record={'excerpt':'Our suppliers provide raw materials used in manufacturing products. Our customers purchase products and services worldwide.','filing_url':'https://www.sec.gov/Archives/edgar/data/1/000000000000000001/a.htm'}
                store_sec(db,'0000000001','Test issuer',record,'text_candidate')
                store_sec(db,'0000000001','Test issuer',record,'text_candidate')
            r=browse(p,q='suppliers',category='supply')
            self.assertEqual(r['total'],1);self.assertFalse(r['rows'][0]['relationship_verified'])
            self.assertEqual(browse(p,q='%')['total'],0)
    def test_freight(self):
        s={'kind':'rail','source_url':LAYERS['rail'][0],'oid':'ID','display':'NAME','collected_at':'date','features':[{'attributes':{'ID':1,'NAME':'Terminal','STATE':'WA'},'geometry':{'x':-122,'y':47}}]}
        row=freight_rows(s)[0];self.assertEqual(row[3:6],('WA',-122,47))
        s['features'][0]['geometry']={'rings':[]};self.assertEqual(freight_rows(s)[0][4:6],(None,None))
    def test_layer_completeness(self):
        def fetch(url):
            if 'returnIdsOnly' in url:return b'{"objectIds":[1,2]}'
            if '/query?' in url:return b'{"features":[{"attributes":{"ID":1}}]}'
            return b'{"objectIdField":"ID","displayField":"NAME"}'
        with self.assertRaises(ValueError):layer_snapshot('rail',fetch)
    def test_no_filing_resume(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t); dbpath=p/'db.sqlite';cache=p/'profiles';cache.mkdir()
            (cache/'0000000001.json').write_text(json.dumps({'cik':1,'filings':{'recent':{}}}))
            def fail(*args,**kwargs):raise AssertionError('Network should not run')
            with closing(sqlite3.connect(dbpath)) as db:
                db.executescript(DDL);db.execute('CREATE TABLE company_sec_profiles(cik TEXT,profile_json TEXT)');db.execute('INSERT INTO company_sec_profiles VALUES (?,?)',('0000000001','{"name":"Issuer"}'));db.commit()
                r=collect_sec(db,p/'raw',fail,cache,p/'old');self.assertEqual(r['stored_statuses'],{'no_recent_10k':1})
                r=collect_sec(db,p/'raw',fail,cache,p/'old');self.assertEqual(r['attempt'],{'reused':1})
