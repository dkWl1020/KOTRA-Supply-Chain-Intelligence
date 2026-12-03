"""Counterexamples for identity, direction, time, sources and graph bounds."""
import hashlib,json,sqlite3,tempfile,unittest
from contextlib import closing
from pathlib import Path
from api.supply_chain_data import catalog,network,https

class SupplyChainTests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name);(self.root/'data').mkdir();self.db=self.root/'fixture.sqlite'
  (self.root/'data/industries.csv').write_text('industry_id,industry_name\nIND-X,Fixture\n')
  with closing(sqlite3.connect(self.db)) as db,db:
   db.executescript('''CREATE TABLE companies(company_id,name_en,name_ko,country,aliases,website,is_demo);
   CREATE TABLE evidence(record_id,evidence_id,record_type,source_id,support_type,review_status,excerpt,locator);
   CREATE TABLE sources(source_id,url,title,published_at);
   CREATE TABLE relationships(relationship_id,from_company_id,to_company_id,relationship_type,product_id,valid_from,valid_to,record_basis);
   CREATE TABLE facilities(facility_id,owner_company_id,operator_company_id,latitude,longitude);
   CREATE TABLE products(product_id,product_name);''')
   db.executemany('INSERT INTO companies VALUES(?,?,?,?,?,?,?)',[(str(n),str(n),'','US','','https://other.example/document',int(n==4)) for n in range(5)])
  self.ref={'schema_version':1,'batch_id':'fixture','entities':[],'sources':[{'id':'s','url':'https://official.example/press','title':'Fixture','status':'reported'}],'relationships':[]}
 def write(self,edges):
  self.ref['relationships']=[dict(id=k,**{'from':a,'to':b},type=t,status='reported',source_ids=[s],valid_from=start,valid_to=end)for k,a,b,t,s,start,end in edges]
  (self.root/'data/supply_chain_reference.json').write_text(json.dumps(self.ref),encoding='utf8')
 def test_directions_cycles_and_time_do_not_reverse_arrows(self):
  self.write([('a','0','1','supply','s',None,None),('b','1','2','supply','s',None,None),('c','2','0','supply','s',None,None),('expired','2','3','supply','s',None,'2020-01-01')])
  before=self.db.read_bytes();down=network(self.db,'0',1,'downstream',root=self.root);up=network(self.db,'0',1,'upstream',root=self.root)
  self.assertEqual([(e['from'],e['to'])for e in down['edges']],[('0','1')]);self.assertEqual([(e['from'],e['to'])for e in up['edges']],[('2','0')])
  self.assertEqual({n['id']for n in network(self.db,'0',3,root=self.root)['nodes']},{'0','1','2'});self.assertEqual(before,self.db.read_bytes())
 def test_acquisition_missing_evidence_demo_and_unsafe_url_excluded(self):
  self.write([('acq','0','1','asset_acquisition','s',None,None),('bad','0','2','supply','missing',None,None),('demo','0','4','supply','s',None,None)])
  self.assertFalse(network(self.db,'0',root=self.root)['edges']);self.assertEqual(len(network(self.db,'0',relation='all',root=self.root)['edges']),1)
  self.assertIsNone(catalog(self.db,self.root)['entities'][0]['official_url']);self.assertFalse(https('https://user:pass@example.org'));self.assertFalse(https('javascript:alert(1)'))
 def test_future_invalid_filters_and_unknown_identity(self):
  self.write([('future','0','1','supply','s','2099-01-01',None)])
  self.assertFalse(network(self.db,'0',root=self.root)['edges'])
  for kwargs in ({'hops':0},{'hops':True},{'direction':'backwards'},{'relation':'guessed'},{'as_of':'wrong'}):
   with self.assertRaises(ValueError):network(self.db,'0',root=self.root,**kwargs)
  with self.assertRaises(ValueError):network(self.db,'FRS-NAME-0',root=self.root)
 def test_unverified_reference_not_promoted_and_large_graph_bounded(self):
  self.write([('candidate','0','1','supply','s',None,None)])
  self.ref['sources'][0]['status']='unverified';(self.root/'data/supply_chain_reference.json').write_text(json.dumps(self.ref),encoding='utf8')
  self.assertFalse(network(self.db,'0',root=self.root)['edges'])
  self.ref['sources'][0]['status']='reported'
  self.ref['entities']=[{'id':'x'+str(i),'name':'Fixture '+str(i),'source_ids':['s'],'products':[],'industries':[]}for i in range(180)]
  self.write([(str(i),'0','x'+str(i),'supply','s',None,None)for i in range(180)])
  graph=network(self.db,'0',3,root=self.root);self.assertEqual(len(graph['nodes']),150);self.assertTrue(graph['truncated']);self.assertLessEqual(len(graph['edges']),300)

class ProductTradeTests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name);self.folder=self.root/'runtime/product_trade';self.folder.mkdir(parents=True)
 def write(self,rows,total=30):
  raw=json.dumps([['CTY_CODE','CTY_NAME','E_COMMODITY','E_COMMODITY_SDESC','ALL_VAL_MO','time']]+rows).encode()
  (self.folder/'854232.json').write_bytes(raw)
  (self.folder/'854232.meta.json').write_text(json.dumps({'period':'2026-09','sha256':hashlib.sha256(raw).hexdigest(),'source_url':'https://api.census.gov/','query_url':'https://api.census.gov/query','hs_vintage':'2026 Schedule B'}))
  world=json.dumps([['E_COMMODITY','ALL_VAL_MO','time'],['854232',str(total),'2026-09']]).encode();(self.folder/'854232.world.json').write_bytes(world);(self.folder/'854232.world.meta.json').write_text(json.dumps({'sha256':hashlib.sha256(world).hexdigest()}))
 def test_country_sum_world_scope_and_korea(self):
  from api.product_intelligence import trade
  self.write([['5800','KOREA','854232','MEMORY','10','2026-09'],['5880','JAPAN','854232','MEMORY','20','2026-09'],['0003','AGGREGATE','854232','MEMORY','30','2026-09']])
  d=trade(self.root,'854232');self.assertEqual(d['partner_subtotal'],d['world_total']);self.assertEqual(d['korea']['value'],10);self.assertFalse(d['company_transactions'])
 def test_tampered_duplicate_nonfinite_and_wrong_total_rejected(self):
  from api.product_intelligence import trade
  row=['5800','KOREA','854232','MEMORY','10','2026-09']
  for rows,total in (([row,row],30),([row],1),([['5800','KOREA','854232','MEMORY','NaN','2026-09']],30)):
   self.write(rows,total)
   with self.assertRaises(ValueError):trade(self.root,'854232')
  self.write([row]);(self.folder/'854232.json').write_text('[]')
  with self.assertRaises(ValueError):trade(self.root,'854232')

class EventCalendarTests(unittest.TestCase):
 def test_dates_have_distinct_meanings_and_no_inferred_risk(self):
  from unittest.mock import patch
  from api.supply_chain_events import calendar
  record={'regulation_id':'fixture','title':'시험 일정','published_at':'2026-12-01','effective_at':'2026-12-02','expires_at':'2026-12-03','status':'published','sources':[{'url':'https://example.invalid/fixture'}]}
  with patch('api.supply_chain_events.activity',return_value={'regulations':[record]}),patch('api.supply_chain_events.reference',return_value={'sources':[],'calendar':[]}):
   rows=calendar('unused',as_of='2026-12-02')['rows']
  self.assertEqual([(r['kind'],r['temporal_status'],r['days'])for r in rows],[('발표','history',-1),('시행','today',0),('만료','upcoming',1)])
  self.assertTrue(all('risk_level'not in r for r in rows))

class SavedEvidenceAnalysisTests(unittest.TestCase):
 def test_named_subject_excludes_unrelated_saved_items(self):
  from api.research_analysis import analyze
  with tempfile.TemporaryDirectory()as directory:
   path=Path(directory)/'research.sqlite'
   with closing(sqlite3.connect(path))as db,db:
    db.execute('CREATE TABLE research_items(id,kind,title,snapshot_json,source_urls_json,note,deleted)')
    db.executemany('INSERT INTO research_items VALUES(?,?,?,?,?,?,?)',[(str(i)*32,'event',title,json.dumps({'description':text}),json.dumps(['https://example.invalid/fixture']),'',0)for i,title,text in [(1,'마이크론','마이크론 제품 발표'),(2,'다른 지역 사건','질문과 무관한 관측')]])
   d=analyze(path,{'question':'마이크론 자료를 정리해줘','item_ids':['1'*32,'2'*32]});self.assertEqual([s['title']for s in d['sections']],['마이크론'])
   with self.assertRaises(ValueError):analyze(path,{'question':'질문','item_ids':[]})

if __name__=='__main__':unittest.main()
