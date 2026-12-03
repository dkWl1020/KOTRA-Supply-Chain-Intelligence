"""Supply-chain read models. Identity, trade statistics and graph reachability stay separate."""
import csv
import hashlib
import json
import math
from collections import deque
from contextlib import closing
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit
from .workspace_data import open_readonly

ROOT=Path(__file__).resolve().parents[1]
RELATED_HS={'PRD-DRAM':'854232','PRD-WAFER':'381800','PRD-AIRCRAFT':'880240','PRD-POTATO':'200410','PRD-SALMON':'030214'}
SUPPLY_TYPES={'supply','supply_codevelopment','manufacturing_supply','component_integration','system_delivery','aircraft_order','service_supply','supply_agreement','distribution','electricity_supply'}
TYPE_NAMES={'supply':'공급','supply_codevelopment':'공급·공동개발','manufacturing_supply':'위탁생산','component_integration':'부품 탑재','system_delivery':'시스템 도입','aircraft_order':'항공기 주문','purchase_intent':'구매 의향','asset_acquisition':'자산 인수'}
TYPE_NAMES.update(service_supply='서비스 도입',supply_agreement='공급 협약')
TYPE_NAMES.update(distribution='제품 유통',development_agreement='제조·개발 계획',electricity_supply='전력 공급',business_unit='사업부 관계',joint_venture='공동사업',retail_listing='판매 목록')

def https(value):
    try:
        u=urlsplit(value or '')
        return u.scheme=='https' and bool(u.hostname) and not u.username and not u.password
    except ValueError:return False

def reference(root=ROOT):
    p=Path(root)/'data/supply_chain_reference.json'
    if not p.exists():return {'entities':[],'relationships':[],'sources':[]}
    d=json.loads(p.read_text(encoding='utf8'))
    if d.get('schema_version')!=1:raise ValueError('Unsupported supply reference version')
    return d

def catalog(core_db,root=ROOT):
    ref=reference(root);sources={s['id']:dict(s) for s in ref['sources'] if https(s.get('url')) and s.get('status')in('reported','verified')}
    entities={};edges=[];facilities=[];products=[]
    with closing(open_readonly(core_db)) as db:
        for r in db.execute('SELECT * FROM companies WHERE COALESCE(is_demo,0)=0'):
            r=dict(r);entities[r['company_id']]={'id':r['company_id'],'name':r.get('name_ko') or r['name_en'],'name_en':r.get('name_en',''),'country':r.get('country',''),'aliases':r.get('aliases',''),'role':'','products':[],'industries':[],'official_url':None,'source_links':[{'url':r['website'],'title':'등록 원문'}] if https(r.get('website')) else [],'identity_basis':'curated_company'}
        evidence={}
        for r in db.execute("SELECT e.*,s.url,s.title,s.published_at FROM evidence e JOIN sources s ON s.source_id=e.source_id WHERE e.record_type IN ('relationship','relationships','facility','facilities')"):
            r=dict(r)
            if not https(r.get('url')) or any(t in (r.get('support_type') or '').lower() for t in ('synthetic','fixture','hypothesis')) or r.get('review_status')=='rejected':continue
            evidence.setdefault(r['record_id'],[]).append({'id':r['evidence_id'],'url':r['url'],'title':r['title'],'published_at':r.get('published_at'),'summary':r.get('excerpt','')[:1000],'locator':r.get('locator'),'provenance':'existing_core_evidence'})
        for r in db.execute("SELECT * FROM relationships WHERE record_basis IN ('reported_fact','reported','verified')"):
            r=dict(r)
            if r['from_company_id'] not in entities or r['to_company_id'] not in entities or not evidence.get(r['relationship_id']):continue
            edges.append({'id':r['relationship_id'],'from':r['from_company_id'],'to':r['to_company_id'],'type':r['relationship_type'],'product_id':r.get('product_id'),'product':'','valid_from':r.get('valid_from'),'valid_to':r.get('valid_to'),'status':'verified' if r['record_basis']=='verified' else 'reported','evidence':evidence[r['relationship_id']]})
        for row in db.execute('SELECT * FROM facilities'):
            r=dict(row)
            if not evidence.get(r['facility_id']):continue
            r['facility_name']=r.get('facility_name')or r.get('address')or '등록 시설'
            r['evidence']=evidence[r['facility_id']]
            lat,lon=r.get('latitude'),r.get('longitude')
            r['coordinates']={'latitude':lat,'longitude':lon} if all(isinstance(x,(int,float)) and math.isfinite(x) for x in (lat,lon)) and -90<=lat<=90 and -180<=lon<=180 else None
            facilities.append(r)
        products=[dict(r) for r in db.execute('SELECT * FROM products')]
    for r in ref['entities']:
        if r['id']not in entities and not any(s in sources for s in r.get('source_ids',[])):continue
        entity=entities.setdefault(r['id'],{'id':r['id'],'source_links':[],'identity_basis':'official_source_reference'})
        entity.update(r)
        entity['source_links']+=[sources[s] for s in r.get('source_ids',[]) if s in sources]
        if entity.get('official_url') and not https(entity['official_url']):entity['official_url']=None
    for key,tags in ref.get('project_industry_tags',{}).items():
        if key in entities:entities[key]['industries']=tags
    for r in ref.get('products',[]):
        if not any(p['product_id']==r['product_id']for p in products):products.append(r)
    for r in ref['relationships']:
        ev=[dict(sources[s],provenance='official_page_review') for s in r['source_ids'] if s in sources]
        if r['from'] in entities and r['to'] in entities and ev and r['status'] in ('reported','verified'):
            edges.append(dict(r,evidence=ev))
    # Official directory association does not establish ownership or operator status.
    for row in ref.get('facilities',[]):
        evidence_rows=[dict(sources[s],provenance='official_directory_review') for s in row.get('source_ids',[]) if s in sources]
        if row.get('related_company_id') not in entities or not evidence_rows or row.get('status') not in ('reported','verified'):continue
        item=dict(row,evidence=evidence_rows,coordinates=None)
        existing=next((f for f in facilities if f['facility_id']==item['facility_id']),None)
        if existing:
            # Add address and directory evidence without overwriting the core entity relationship.
            if item.get('address'):existing['address']=item['address']
            existing['evidence']+=evidence_rows
            existing['related_company_id']=item['related_company_id']
        else:facilities.append(item)
    names={r['product_id']:r['product_name'] for r in products}
    for product in products:product['related_hs6']=RELATED_HS.get(product['product_id'])
    for edge in edges:
        edge['type_name']=TYPE_NAMES.get(edge['type'],edge['type']);edge['product']=edge.get('product') or names.get(edge.get('product_id'),'')
        for key in ('from','to'):
            if edge.get('product_id') and edge['product_id'] not in entities[edge[key]]['products']:entities[edge[key]]['products'].append(edge['product_id'])
    entity_names={key:value['name'] for key,value in entities.items()}
    for entity in entities.values():
        entity['product_labels']=list(dict.fromkeys(names.get(p,p)for p in entity['products']))
        related=[e for e in edges if entity['id'] in (e['from'],e['to'])]
        entity['profile']=company_profile(entity,related,entity_names)
    with (Path(root)/'data/industries.csv').open(encoding='utf-8-sig',newline='') as f:industries=list(csv.DictReader(f))
    return {'entities':list(entities.values()),'relationships':edges,'facilities':facilities,'products':products,'industries':industries,'reference_batch':ref.get('batch_id'),'source_snapshot_sha256':hashlib.sha256(json.dumps(ref,sort_keys=True).encode()).hexdigest()}

def network(core_db,company,hops=2,direction='both',as_of=None,relation='supply',root=ROOT):
    if type(hops) is not int or not 1<=hops<=3 or direction not in ('upstream','downstream','both') or relation not in ('supply','all'):raise ValueError('Invalid graph filters')
    as_of=as_of or date.today().isoformat();date.fromisoformat(as_of)
    d=catalog(core_db,root);nodes={n['id']:n for n in d['entities']}
    if company not in nodes:raise ValueError('Unknown company')
    edges=[e for e in d['relationships'] if (relation=='all' or e['type'] in SUPPLY_TYPES) and (not e.get('valid_from') or e['valid_from'][:10]<=as_of) and (not e.get('valid_to') or e['valid_to'][:10]>=as_of)]
    queue=deque([company]);distance={company:0};selected={};truncated=False
    while queue:
        current=queue.popleft()
        if distance[current]>=hops:continue
        for e in edges:
            target=e['to'] if direction in ('downstream','both') and e['from']==current else e['from'] if direction in ('upstream','both') and e['to']==current else None
            if target is None:continue
            if len(selected)>=300 or (target not in distance and len(distance)>=150):truncated=True;continue
            selected[e['id']]=e
            if target not in distance:distance[target]=distance[current]+1;queue.append(target)
    return {'root':company,'hops':hops,'direction':direction,'as_of':as_of,'relation':relation,'nodes':[dict(nodes[k],hop=v) for k,v in distance.items()],'edges':list(selected.values()),'truncated':truncated,'semantics':'기업 관계 경로이며 동일 제품·물량의 연속 이동이나 인과적 피해 경로를 의미하지 않습니다.'}

def company(core_db,identifier,root=ROOT):
    d=catalog(core_db,root);item=next((n for n in d['entities'] if n['id']==identifier),None)
    if not item:raise ValueError('Unknown company')
    return dict(item,facilities=[f for f in d['facilities'] if identifier in (f.get('owner_company_id'),f.get('operator_company_id'),f.get('related_company_id'))],relationships=[e for e in d['relationships'] if identifier in (e['from'],e['to'])])


def company_profile(entity,edges,names):
    """Preserve reviewed company facts; derive missing cards only from attributed edges."""
    if entity.get('profile'):
        return dict(entity['profile'],basis=entity['profile'].get('basis','official_company_review'))
    supply=[e for e in edges if e['type'] in SUPPLY_TYPES]
    outputs=[e for e in supply if e['from']==entity['id']]
    inputs=[e for e in supply if e['to']==entity['id']]
    portfolio=[];seen=set()
    for edge in outputs or inputs:
        product=edge.get('product')or edge.get('type_name')
        if not product or product in seen:continue
        seen.add(product);outgoing=edge['from']==entity['id'];counterparty=names[edge['to']if outgoing else edge['from']]
        portfolio.append({'name':product,'description':counterparty+'와의 '+edge.get('type_name',edge['type'])+' 기록.',
                          'role':'output'if outgoing else'input','url':edge['evidence'][0]['url'],
                          'relationship_id':edge['id'],'realization':edge.get('realization')})
        if len(portfolio)==3:break
    overview=entity.get('role','')
    if portfolio:overview=(overview+' · 'if overview else'')+'공식 자료에 '+', '.join(p['name']for p in portfolio)+' 관련 관계가 기록되어 있다.'
    if not overview:overview=entity['name']+'의 공식 사업·기관 자료와 관련 원문을 연결했다.'
    return {'overview':overview,'portfolio':portfolio,'source_ids':entity.get('source_ids',[]),'basis':'attributed_relationship_summary'}


def ecosystem(core_db,industry='',relation='supply',as_of=None,root=ROOT):
    """Bounded industry network; counterparties retain their own classifications."""
    if relation not in ('supply','all'):raise ValueError('Invalid relation filter')
    as_of=as_of or date.today().isoformat();date.fromisoformat(as_of)
    data=catalog(core_db,root)
    if industry and industry not in {r['industry_id']for r in data['industries']}:raise ValueError('Unknown industry')
    nodes={n['id']:n for n in data['entities']}
    members={n['id']for n in data['entities']if not industry or industry in n['industries']}
    candidates=[e for e in data['relationships']if(e['from']in members or e['to']in members)
                and(relation=='all'or e['type']in SUPPLY_TYPES)
                and(not e.get('valid_from')or e['valid_from'][:10]<=as_of)
                and(not e.get('valid_to')or e['valid_to'][:10]>=as_of)]
    selected=[];included=set();truncated=False
    for edge in sorted(candidates,key=lambda e:e['id']):
        peers={edge['from'],edge['to']}
        if len(selected)>=300 or len(included|peers)>150:truncated=True;continue
        selected.append(edge);included.update(peers)
    for key in sorted(members-included):
        if len(included)>=150:truncated=True;break
        included.add(key)
    return {'root':None,'scope':'industry','industry':industry,'relation':relation,'as_of':as_of,
            'nodes':[dict(nodes[k],hop=None)for k in sorted(included)],'edges':selected,'truncated':truncated,
            'semantics':'선택 산업 기업과 직접 연결된 공개 관계입니다. 상대방의 산업 분류·같은 제품의 연속 이동·거래량·피해를 추정하지 않습니다.'}
