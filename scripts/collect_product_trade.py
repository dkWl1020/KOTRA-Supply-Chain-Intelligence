"""Official US HS6 exports by partner: bounded single-month country-flow snapshots."""
import hashlib,json,os,time
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.parse import urlencode
from urllib.error import HTTPError
ROOT=Path(__file__).resolve().parents[1]
def collect(root=ROOT,period='2026-09'):
 import datetime
 if datetime.date.fromisoformat(period+'-01').strftime('%Y-%m')!=period:raise ValueError('Invalid period')
 root=Path(root);out=root/'runtime/product_trade';out=out if period=='2026-09' else out/period
 out.mkdir(parents=True,exist_ok=True)
 key=os.environ.get('CENSUS_API_KEY','')
 if not key and (root/'.env').exists():
  for line in (root/'.env').read_text(encoding='utf-8-sig').splitlines():
   if line.startswith('CENSUS_API_KEY='):key=line.split('=',1)[1].strip().strip('\"\'')
 if not key:raise ValueError('Existing Census key unavailable')
 reports=[];stopped=False
 for code in ('854232','381800','880240','030214','200410'):
  for scope in ('partners','world'):
   suffix='.json'if scope=='partners'else'.world.json';path=out/(code+suffix);meta=path.with_suffix('.meta.json')
   if path.exists()and meta.exists():
    cached=json.loads(meta.read_text(encoding='utf8'))
    if hashlib.sha256(path.read_bytes()).hexdigest()==cached.get('sha256'):
     reports.append({'hs6':code,'scope':scope,'status':'cached'});continue
    reports.append({'hs6':code,'scope':scope,'status':'cache_hash_mismatch'});continue
   params={'get':'CTY_CODE,CTY_NAME,E_COMMODITY,E_COMMODITY_SDESC,ALL_VAL_MO'if scope=='partners'else'E_COMMODITY,E_COMMODITY_SDESC,ALL_VAL_MO','time':period,'E_COMMODITY':code}
   if scope=='partners':params['CTY_CODE']='*'
   url='https://api.census.gov/data/timeseries/intltrade/exports/hs?'+urlencode(params)
   try:
    with urlopen(Request(url+'&key='+key,headers={'User-Agent':'KOTRA local research/1.0'}),timeout=60)as response:
     payload=response.read(8*1024*1024+1)
    if len(payload)>8*1024*1024:raise ValueError('Source exceeds size limit')
    data=json.loads(payload)
    if not isinstance(data,list)or len(data)<2 or(scope=='world'and len(data)!=2):raise ValueError('Unexpected observation cardinality')
    if path.exists() or meta.exists():raise ValueError('Incomplete previous snapshot')
    with path.open('xb') as stream:stream.write(payload)
    meta.write_text(json.dumps({'query_url':url,'source_url':'https://www.census.gov/foreign-trade/data/index.html','sha256':hashlib.sha256(payload).hexdigest(),'period':period,'flow':'US_exports','unit':'current_usd','hs_vintage':period[:4]+' Schedule B','retrieved_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'company_transactions':False},indent=2),encoding='utf8');reports.append({'hs6':code,'scope':scope,'status':'downloaded','rows':len(data)-1})
   except HTTPError as exc:
    reports.append({'hs6':code,'scope':scope,'status':'http_error','http_status':exc.code})
    if exc.code in (403,429):stopped=True;break
   except Exception as exc:reports.append({'hs6':code,'scope':scope,'status':'failed','error_type':type(exc).__name__})
   time.sleep(.3)
  if stopped:break
 (out/'collection.json').write_text(json.dumps(reports,indent=2),encoding='utf8');print(json.dumps(reports));return reports
if __name__=='__main__':collect()
