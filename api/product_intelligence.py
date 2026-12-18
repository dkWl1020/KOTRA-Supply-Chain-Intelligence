"""Product workspace with separately scoped official country-flow statistics."""
import hashlib,json,math
from pathlib import Path
from .supply_chain_data import catalog,ROOT,RELATED_HS as HS

# Related statistical headings, never asserted as an exact product/NAICS crosswalk.

def trade(root,hs6):
 base=Path(root)/'runtime/product_trade'
 result={'ready':False,'rows':[],'hs6':hs6}
 history=[]
 for folder in [base,*sorted(base.glob('????-??'))]:
  if folder!=base and not (folder/(hs6+'.ready')).exists():continue
  item=read_period(folder,hs6)
  if item['ready']:
   history.append({k:item[k] for k in ('period','world_total','source_sha256')})
   if item['period']>result.get('period',''):result=item
 if history:result['history']=sorted(history,key=lambda h:h['period'])
 return result

def read_period(folder,hs6):
 p=folder/(hs6+'.json');m=folder/(hs6+'.meta.json')
 if not p.exists()or not m.exists():return {'ready':False,'rows':[],'hs6':hs6}
 meta=json.loads(m.read_text(encoding='utf8'));raw=p.read_bytes()
 if hashlib.sha256(raw).hexdigest()!=meta['sha256']:raise ValueError('Product trade source hash mismatch')
 values=json.loads(raw);records=[dict(zip(values[0],r))for r in values[1:]];countries={};total=None;description=''
 for r in records:
  if r.get('E_COMMODITY')!=hs6 or r.get('time')!=meta['period']:raise ValueError('Trade source period/classification mismatch')
  value=float(r['ALL_VAL_MO']);code=r['CTY_CODE'];description=r.get('E_COMMODITY_SDESC','')
  if not math.isfinite(value)or value<0:raise ValueError('Invalid trade value')
  if code=='0000':total=value;continue
  # Four-digit Census country codes 1000..7999; aggregates have 00 suffix and are not country observations.
  if not(code.isdigit() and len(code)==4 and 1000<=int(code)<8000)or r.get('CTY_NAME','').upper().startswith(('TOTAL','EUROPEAN UNION','EURO AREA','OECD','NATO','OPEC')):continue
  if code in countries:raise ValueError('Duplicate country observation')
  countries[code]={'country_code':code,'country':r['CTY_NAME'],'value':value}
 rows=sorted(countries.values(),key=lambda r:-r['value']);subtotal=sum(r['value']for r in rows)
 world=folder/(hs6+'.world.json');world_meta=world.with_suffix('.meta.json')
 if world.exists()and world_meta.exists():
  world_raw=world.read_bytes();world_info=json.loads(world_meta.read_text(encoding='utf8'))
  if hashlib.sha256(world_raw).hexdigest()!=world_info['sha256']:raise ValueError('World trade source hash mismatch')
  world_data=json.loads(world_raw);world_row=dict(zip(world_data[0],world_data[1]))
  if world_row['E_COMMODITY']!=hs6 or world_row['time']!=meta['period']:raise ValueError('World trade scope mismatch')
  total=float(world_row['ALL_VAL_MO'])
  if not math.isfinite(total)or total<0:raise ValueError('Invalid world total')
 if total is not None and subtotal>total+1:raise ValueError('Partner totals exceed world total; investigate aggregate rows')
 return {'ready':True,'hs6':hs6,'description':description,'period':meta['period'],'unit':'current_usd','scope':'미국의 국가별 상품 수출','rows':rows,'world_total':total,'partner_subtotal':subtotal,'korea':next((r for r in rows if r['country_code']=='5800'),None),'source_url':meta['source_url'],'query_url':meta['query_url'],'source_sha256':meta['sha256'],'classification_vintage':meta['hs_vintage'],'company_transactions':False}

def product(core_db,identifier,root=ROOT):
 d=catalog(core_db,root);item=next((r for r in d['products']if r['product_id']==identifier),None)
 if not item:raise ValueError('Unknown product')
 edges=[e for e in d['relationships']if e.get('product_id')==identifier];ids={e[k]for e in edges for k in ('from','to')}
 companies=[n for n in d['entities']if n['id']in ids]
 links=[s for e in edges for s in e['evidence']]
 return dict(item,relationships=edges,companies=companies,source_links=links,trade=trade(root,HS[identifier])if identifier in HS else {'ready':False,'rows':[]},hs_mapping_status='related_statistical_heading' if identifier in HS else 'not_assigned',scope_note='HS 통계 품목은 조사 제품보다 넓을 수 있습니다. 국가 교역을 개별 기업의 납품으로 해석하지 않습니다.')
