"""Local research notebook and immutable report revisions in a separate store."""
import hashlib
import json
import sqlite3
import uuid
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = '''CREATE TABLE IF NOT EXISTS research_items(
 id TEXT PRIMARY KEY,kind TEXT NOT NULL,entity_id TEXT NOT NULL,title TEXT NOT NULL,
 snapshot_json TEXT NOT NULL,source_urls_json TEXT NOT NULL,created_at TEXT NOT NULL,
 note TEXT NOT NULL DEFAULT '',tags TEXT NOT NULL DEFAULT '',version INTEGER NOT NULL DEFAULT 1,deleted INTEGER NOT NULL DEFAULT 0,
 UNIQUE(kind,entity_id));
 CREATE TABLE IF NOT EXISTS research_reports(
 id TEXT PRIMARY KEY,title TEXT NOT NULL,report_type TEXT NOT NULL,version INTEGER NOT NULL,
 document_json TEXT NOT NULL,created_at TEXT NOT NULL,updated_at TEXT NOT NULL);
 CREATE TABLE IF NOT EXISTS research_report_versions(
 report_id TEXT NOT NULL,version INTEGER NOT NULL,document_json TEXT NOT NULL,created_at TEXT NOT NULL,
 PRIMARY KEY(report_id,version));'''
TYPES = {'desk_briefing':'심층 조사 브리핑','ews_monthly':'EWS 관찰 보고서','kakao_insight':'핵심 인사이트'}


class Conflict(ValueError):
    pass


def now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def connect(path):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    if path.is_file():
        from .operations import backup
        stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%f')
        destination=path.parent/'backups'/f'{path.stem}_{stamp}_{uuid.uuid4().hex}.sqlite'
        backup(path,destination)
    db=sqlite3.connect(path,timeout=15);db.row_factory=sqlite3.Row
    db.executescript(SCHEMA)
    return db


def read(path, kind='items', report_id=None):
    if not Path(path).is_file():
        return None if report_id else {'rows':[]}
    with closing(sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro',uri=True)) as db:
        db.row_factory=sqlite3.Row
        if report_id:
            row=db.execute('SELECT * FROM research_reports WHERE id=?',(report_id,)).fetchone()
            if row is None:return None
            result=dict(row);result['document']=json.loads(result.pop('document_json'));return result
        if kind=='reports':
            return {'rows':[dict(r) for r in db.execute('SELECT id,title,report_type,version,created_at,updated_at FROM research_reports ORDER BY updated_at DESC')]}
        rows = []
        for row in db.execute('SELECT id,kind,entity_id,title,source_urls_json,created_at,note,tags,version,deleted,snapshot_json FROM research_items ORDER BY created_at DESC'):
            item = dict(row)
            item['detail'] = saved_detail(item['kind'], json.loads(item.pop('snapshot_json')))
            rows.append(item)
        return {'rows': rows}


def snapshot_item(facility_db, core_db, kind, entity_id):
    from .workspace_data import facility, issuer, open_readonly
    from ingest.company_public_explorer import detail
    urls=[]
    if kind=='ai':
        from .gemini import snapshot
        return snapshot(entity_id)
    if kind=='comparison':
        from .phase12_economy import series
        code,metric,year,*selected=entity_id.split('|')
        if metric not in ('establishments','employment','annual_payroll_thousands') or len(selected)not in(2,3) or len(selected)!=len(set(selected)):raise ValueError('비교 조건 오류')
        allowed={'US-CA-NORTH','US-WA','US-OR','US-ID','US-WY','US-MT','US-AK'}
        if not set(selected)<=allowed:raise ValueError('비교 권역 오류')
        data=series(core_db,code)
        rows=[r for r in data['rows']if r['year']==int(year) and r['region_id']in selected]
        if len(rows)!=len(set(selected)):raise ValueError('비교 자료 없음')
        title=f'{year} NAICS {code} 지역 비교';item={'rows':rows,'metric':metric,'naics':code,'year':int(year),'regions':selected}
        urls=[r['source_url']for r in rows]
    elif kind=='sc_issue':
        from .investigation import detail as issue_detail
        item=issue_detail(entity_id);title=item['title'];urls=[s['url'] for s in item['articles']]
    elif kind in ('sc_company','sc_relationship','sc_product','sc_network','sc_ecosystem'):
        from .supply_chain_data import catalog,company
        data=catalog(core_db)
        if kind=='sc_ecosystem':
            from .supply_chain_data import ecosystem
            industry,relation,as_of,*options=entity_id.split('|')
            graph=ecosystem(core_db,''if industry=='all'else industry,relation,as_of)
            title=next((r['industry_name']for r in data['industries']if r['industry_id']==industry),'산업 간')+' 공급망'
            item=dict(graph,relationships=graph['edges'],facilities=[]);edges=item['relationships']
        elif kind=='sc_network':
            from .supply_chain_data import network
            identifier,hops,direction,relation,*dates=entity_id.split('|')
            graph=network(core_db,identifier,int(hops),direction,as_of=dates[0]if dates else None,relation=relation)
            options=dates[1:]
            names={n['id']:n['name']for n in graph['nodes']}
            item=dict(graph,relationships=graph['edges'],facilities=[f for f in data['facilities']if f.get('owner_company_id')in names or f.get('operator_company_id')in names or f.get('related_company_id')in names])
            title=names[identifier]+' 공급망 '+str(hops)+'단계';edges=item['relationships']
        elif kind=='sc_company':
            item=company(core_db,entity_id);title=item['name'];edges=item['relationships']
        elif kind=='sc_relationship':
            item=next((e for e in data['relationships'] if e['id']==entity_id),None)
            if not item:raise ValueError('관계 자료가 없습니다.')
            names={n['id']:n['name']for n in data['entities']};title=names[item['from']]+' → '+names[item['to']];edges=[item]
        else:
            from .product_intelligence import product
            item=product(core_db,entity_id);title=item['product_name'];edges=item['relationships']
        item['company_names']={n['id']:n['name']for n in data['entities']}
        if kind in ('sc_network','sc_ecosystem'):
            if options and options[0]not in('all','hide_plans'):raise ValueError('관계 표시 조건 오류')
            if options and options[0]=='hide_plans':
                edges=[e for e in edges if e.get('realization')not in('planned','announced')]
                item['relationships']=edges;item['edges']=edges
                included={v for e in edges for v in(e['from'],e['to'])}
                item['nodes']=[n for n in item['nodes']if n['id']in included or n['id']==item.get('root')]
            item['display_filter']='hide_plans'if options and options[0]=='hide_plans'else'all'
        urls=[ev['url'] for edge in edges for ev in edge.get('evidence',[])]
        urls += [s['url'] for s in item.get('source_links',[]) if s.get('url')]
        urls += [s['url'] for f in item.get('facilities',[])for s in f.get('evidence',[])]
        if item.get('trade',{}).get('ready'):urls.append(item['trade']['source_url'])
        if item.get('official_url'):urls.append(item['official_url'])
    elif kind=='company':
        item=detail(facility_db,entity_id,limit=100)
        if not item:raise ValueError('기업 자료가 없습니다.')
        title=item['name'];urls=[f['source_url'] for f in item['facilities']]
    elif kind=='facility':
        item=facility(facility_db,entity_id)
        if not item:raise ValueError('시설 자료가 없습니다.')
        title=item['name'] or entity_id;urls=[item.get('source_url')]
    elif kind=='issuer':
        item=issuer(facility_db,entity_id)
        if not item:raise ValueError('발행인 자료가 없습니다.')
        title=item['profile'].get('name') or 'SEC 발행인';urls=[item['source_url']]+[b['filing_url'] for b in item['business']]
    elif kind=='official_event':
        from .workspace_events import detail as event_detail
        item=event_detail(Path(core_db).resolve().parent/'events_v6.sqlite',entity_id)
        if not item:raise ValueError('사건 자료가 없습니다.')
        title=item['title'];urls=[item['source_url']]
    elif kind=='event':
        with closing(open_readonly(core_db)) as db:
            row=db.execute('SELECT * FROM events WHERE event_id=?',(entity_id,)).fetchone()
            if not row:raise ValueError('사건 자료가 없습니다.')
            item=dict(row);title=item['title']
            urls=[r[0] for r in db.execute("SELECT DISTINCT s.url FROM evidence e JOIN sources s ON s.source_id=e.source_id WHERE e.record_type IN ('events','event') AND e.record_id=?",(entity_id,))]
    else:raise ValueError('지원하지 않는 저장 유형입니다.')
    return title,item,sorted({u for u in urls if isinstance(u,str) and u.startswith('https://')})


def save(path, facility_db, core_db, data):
    kind,entity_id=data.get('kind'),data.get('entity_id')
    if not isinstance(entity_id,str) or len(entity_id)>100:raise ValueError('저장 대상 오류')
    title,snapshot,urls=snapshot_item(facility_db,core_db,kind,entity_id)
    with closing(connect(path)) as db, db:
        row=db.execute('SELECT id,deleted FROM research_items WHERE kind=? AND entity_id=?',(kind,entity_id)).fetchone()
        if row:
            if row['deleted']:db.execute('UPDATE research_items SET deleted=0,version=version+1 WHERE id=?',(row['id'],))
            return {'id':row['id'],'existing':True}
        key=uuid.uuid4().hex
        db.execute('INSERT INTO research_items(id,kind,entity_id,title,snapshot_json,source_urls_json,created_at) VALUES(?,?,?,?,?,?,?)',
                   (key,kind,entity_id,title,json.dumps(snapshot,ensure_ascii=False),json.dumps(urls),now()))
        return {'id':key,'existing':False}


def edit_item(path, item_id, data):
    with closing(connect(path)) as db, db:
        db.execute('BEGIN IMMEDIATE')
        row=db.execute('SELECT * FROM research_items WHERE id=?',(item_id,)).fetchone()
        if not row:raise ValueError('저장 자료가 없습니다.')
        if data.get('version')!=row['version']:raise Conflict('다른 변경이 있습니다. 목록을 다시 불러오세요.')
        note,tags=data.get('note',row['note']),data.get('tags',row['tags'])
        if not isinstance(note,str) or len(note)>30000 or not isinstance(tags,str) or len(tags)>500:raise ValueError('메모/태그 길이 오류')
        deleted=data.get('deleted',row['deleted'])
        if deleted not in (0,1):raise ValueError('복구 상태 오류')
        db.execute('UPDATE research_items SET note=?,tags=?,deleted=?,version=version+1 WHERE id=?',(note,tags,deleted,item_id))
        return {'id':item_id,'version':row['version']+1}


def saved_detail(kind, snap):
    """Summarize only the stored record, without consulting today's catalog."""
    if kind == 'ai':
        return ('AI inference · Verify sources' if snap['language']=='en' else 'AI 추론 · 원문 확인 필요') + '\n' + '\n'.join(
            part['heading']+' · '+part['text']+'\n'+part['issue']+' '+part['sources'][0]['url'] for part in snap['sections'])
    if kind == 'facility':
        address = ', '.join(filter(None, (snap.get(k) for k in ('street','city','state','postal'))))
        codes = ', '.join(map(str, snap.get('industry_codes') or []))
        lines = ['EPA FRS · '+str(snap.get('registry_id', '')), address, snap.get('site_type')]
        if codes:
            lines.append('NAICS · '+codes)
        point = snap.get('coordinates')
        if point:
            lines.append(f"EPA · {point['latitude']}, {point['longitude']}")
        return '\n'.join(filter(None, lines))
    if kind == 'sc_issue':
        return snap.get('summary', '')
    if kind not in ('sc_product', 'sc_company', 'sc_relationship', 'sc_network', 'sc_ecosystem'):
        return snap.get('description', '') if kind in ('event', 'official_event') else ''
    lines = []
    overview = (snap.get('profile') or {}).get('overview') or snap.get('role') or snap.get('description')
    if overview:
        lines.append(str(overview))
    if snap.get('related_hs6'):
        lines.append('관련 통계 HS ' + str(snap['related_hs6']))
    edges = [snap] if kind == 'sc_relationship' else snap.get('relationships', [])
    names = snap.get('company_names', {})
    lines.append(f'저장된 관계 {len(edges)}건')
    for edge in edges[:3]:
        pair = ' → '.join(names.get(edge[k], edge[k]) for k in ('from', 'to'))
        lines.append(' · '.join(filter(None, [pair, edge.get('type_name'), edge.get('product')])))
    if snap.get('scope_note'):
        lines.append(snap['scope_note'])
    return '\n'.join(lines)


def create_report(path, data):
    kind=data.get('report_type','desk_briefing');title=data.get('title','조사 보고서');ids=data.get('item_ids',[])
    if kind not in TYPES or not isinstance(title,str) or not 1<=len(title.strip())<=200:raise ValueError('보고서 종류/제목 오류')
    if not isinstance(ids,list) or not 1<=len(ids)<=50 or any(not isinstance(i,str) or len(i)!=32 for i in ids):raise ValueError('저장 자료를 1–50개 선택하세요.')
    with closing(connect(path)) as db, db:
        rows=db.execute('SELECT * FROM research_items WHERE deleted=0 AND id IN ('+','.join('?' for _ in ids)+')',ids).fetchall()
        if len(rows)!=len(set(ids)):raise ValueError('선택 자료가 변경되었습니다.')
        sections=[];citations=[];snapshots=[];tables=[]
        for row in rows:
            snap=json.loads(row['snapshot_json']);snapshots.append(snap)
            body=('조사 대상: '+row['title']+
                  '\n\n조사 메모 (사용자 작성)\n'+(row['note'] or '작성된 메모 없음'))
            if row['kind']in('event','official_event'):body+='\n\n사건 원문 설명\n'+str(snap.get('description') or '')
            if row['kind']=='company':
                body+='\n\n자료 해석\nFRS 조직명 그룹과 시설 연관 기록. 동일 법인·실제 납품 확정과 구분.'
                tables.append({'heading':row['title']+' 관련 시설 (저장 범위)', 'columns':['시설명','도시','주'],
                               'rows':[[f['name'],f['city'],f['state']] for f in snap.get('facilities',[])]})
            if row['kind']=='comparison':
                units={'establishments':'사업체 수','employment':'고용 인원','annual_payroll_thousands':'급여 (천 USD)'}
                metric=snap['metric'];body+='\n\nCBP 고용주 사업체 · 2017 NAICS · 공개 카운티 범위. 결측은 0이 아님.'
                tables.append({'heading':row['title']+' · '+units[metric],'columns':['권역',units[metric],'공개 카운티'],
                               'rows':[[r['region_id'],'미확인'if r[metric]is None else str(r[metric]),str(r['matched_counties'])+' / '+str(r['published_counties'])]for r in snap['rows']]})
            if row['kind']=='facility':
                body+='\n\n등록 주소 및 시설 정보\n'+saved_detail('facility',snap)
                tables.append({'heading':row['title']+' 등록 산업','columns':['산업명'],
                               'rows':[[name] for name in snap.get('industry_titles',[])]})
            if row['kind']=='issuer':
                body+='\n\n보고 사업 분류\n'+str(snap.get('profile',{}).get('sic_description') or '미확인')
                for candidate in snap.get('business',[])[:1]:
                    body+='\n\n공시 사업 원문 발췌 (추출 검토 중)\n'+candidate['excerpt'][:1800]
            if row['kind']=='ai':body+='\n\n'+saved_detail('ai',snap)
            if row['kind']=='sc_issue':
                if snap.get('summary'):
                    body+='\n\n핵심 요약\n'+snap['summary']
                if snap.get('status') in ('historical','resolved'):
                    body+='\n과거·종료 사례입니다. 현재 경보에 해당하지 않습니다.'
                body+='\n\n원문에서 확인한 사실\n'+'\n'.join(f['text'] for f in snap['facts'])
                for label, field in [('과거 영향','documented_historical_impacts'),('확인할 사항','actions')]:
                    entries = [entry['text'] for entry in snap.get(field, []) if entry.get('sources')]
                    if entries:
                        body += '\n\n' + label + '\n' + '\n'.join(entries)
                body+='\n\n시간·적용 범위\n'+snap['scope_note']
                tables.append({'heading':row['title']+' 시간 흐름','columns':['날짜','구분','공식 기록'],
                               'rows':[[t['date'],t['kind'],t['title']] for t in snap['timeline']]})
            if row['kind'].startswith('sc_') and row['kind']!='sc_issue':
                detail = saved_detail(row['kind'], snap)
                if detail:
                    body = detail + '\n\n' + body
                edges=snap.get('relationships',[]) if row['kind']!='sc_relationship' else [snap]
                names=snap.get('company_names',{})
                body+='\n\n공식 공개자료의 기업 관계를 조사한 스냅샷입니다. 동일 제품·물량의 연속 이동을 뜻하지 않습니다.'
                tables.append({'heading':row['title']+' 관계와 제품','columns':['공급·연결 기업','상대 기업','관계','제품'],
                               'rows':[[names.get(e['from'],e['from']),names.get(e['to'],e['to']),e.get('type_name',e['type']),e.get('product','')] for e in edges]})
                if edges:
                    node_ids=list(dict.fromkeys(v for e in edges for v in (e['from'],e['to'])))
                    degree={i:sum(i in (e['from'],e['to']) for e in edges) for i in node_ids}
                    node_ids.sort(key=lambda i:(i!=snap.get('root'),-degree[i],i))
                    graph_heading=row['title']+' 기업 관계도'
                    if len(node_ids)>12:
                        graph_heading+=' · 주요 연결 12개 기업 (전체 관계는 표 참조)'
                    snap['report_graph']={'heading':graph_heading,'kind':'network','labels':[names.get(i,i)for i in node_ids[:12]],'values':[None]*min(12,len(node_ids)),
                                          'node_ids':node_ids[:12],'edges':[{'from':e['from'],'to':e['to'],'label':e.get('type_name',e['type'])}for e in edges if e['from']in node_ids[:12]and e['to']in node_ids[:12]]}
            if kind=='kakao_insight':
                body=body[:800]+'\n\n추가 검토: 원문에서 범위와 관계 의미 확인.'
            if kind=='ews_monthly':
                body+='\n\n관찰 항목\n확인된 영향·관련 후보·미확인 범위를 원문과 구분해 검토. 저장 자료만으로 현재 경보 등급을 확정하지 않음.'
            sections.append({'heading':row['title'],'text':body})
            citations.extend({'title':row['title'],'url':url,'saved_at':row['created_at']} for url in json.loads(row['source_urls_json']))
        stamp=now();key=uuid.uuid4().hex
        charts=[{'heading':r['title']+' · '+s['metric'],'labels':[v['region_id']for v in s['rows']],
                 'values':[v[s['metric']]for v in s['rows']]}for r,s in zip(rows,snapshots)if r['kind']=='comparison']
        charts += [s['report_graph']for s in snapshots if s.get('report_graph')]
        sites=[{'name':r['title'],**s['coordinates']} for r,s in zip(rows,snapshots)
               if r['kind']=='facility' and s.get('coordinates')]
        if sites:
            charts.append({'kind':'map','heading':'EPA FRS · 선택 시설 위치','points':sites,
                           'labels':[p['name'] for p in sites],'values':[None]*len(sites)})
        for snap in snapshots:
            points=[{'name':f.get('facility_name',f.get('name','시설')),**f['coordinates']}for f in snap.get('facilities',[])if f.get('coordinates')]
            if points:charts.append({'kind':'map','heading':'저장 좌표의 시설 위치 (위·경도)','points':points,'labels':[p['name']for p in points],'values':[None]*len(points)})
        for snap in snapshots:
            trade=snap.get('trade',{})
            if trade.get('ready')and trade.get('rows'):
                flows=trade['rows'][:6];other=sum(r['value']for r in trade['rows'][6:])
                labels=[r['country']for r in flows];values=[r['value']for r in flows]
                if other:labels.append('기타 국가');values.append(other)
                charts.append({'kind':'flow','heading':trade['period']+' 미국 HS '+trade['hs6']+' 수출 상대국 (USD)','labels':labels,'values':values})
                tables.append({'heading':'품목 수출 금액 상위 6개국과 기타 · '+trade['period'],'columns':['국가','USD'], 'rows':[[label,str(value)]for label,value in zip(labels,values)]})
        doc={'title':title.strip(),'report_type':kind,'as_of':stamp,'sections':sections,'citations':citations,'charts':charts,
             'tables':tables,'source_snapshots':snapshots,'dataset_snapshot_sha256':hashlib.sha256(json.dumps(snapshots,sort_keys=True,ensure_ascii=False).encode()).hexdigest(),
             'limitations':['저장된 자료와 조사 메모를 구성한 보고서입니다. 자동 위험 예측·법적 적용성·거래 확인 결과가 아닙니다.','원문 출처의 시점·관계 의미·공간 범위를 함께 확인해야 합니다.'],
             'engine':'snapshot-template-v1','version':1}
        raw=json.dumps(doc,ensure_ascii=False)
        db.execute('INSERT INTO research_reports VALUES(?,?,?,?,?,?,?)',(key,title.strip(),kind,1,raw,stamp,stamp))
        db.execute('INSERT INTO research_report_versions VALUES(?,?,?,?)',(key,1,raw,stamp))
        return {'id':key,'version':1}


def edit_report(path, key, data):
    with closing(connect(path)) as db, db:
        db.execute('BEGIN IMMEDIATE')
        row=db.execute('SELECT * FROM research_reports WHERE id=?',(key,)).fetchone()
        if not row:raise ValueError('보고서가 없습니다.')
        if data.get('version')!=row['version']:raise Conflict('보고서가 변경되었습니다. 다시 불러오세요.')
        sections=data.get('sections');title=data.get('title',row['title'])
        if not isinstance(title,str) or not 1<=len(title.strip())<=200:raise ValueError('제목 오류')
        if not isinstance(sections,list) or not 1<=len(sections)<=100:raise ValueError('섹션 오류')
        if any(not isinstance(s,dict) or not isinstance(s.get('heading'),str) or not isinstance(s.get('text'),str)
               or len(s['heading'])>200 or len(s['text'])>100000 for s in sections):raise ValueError('본문 길이/형식 오류')
        doc=json.loads(row['document_json']);version=row['version']+1
        selected=data.get('chart_indices')
        if selected is not None:
            if not isinstance(selected,list) or any(type(i)is not int or i<0 or i>=len(doc.get('charts',[]))for i in selected):raise ValueError('차트 선택 오류')
            for index,chart in enumerate(doc.get('charts',[])):chart['hidden']=index not in selected
        doc.update(title=title.strip(),sections=sections,version=version)
        raw=json.dumps(doc,ensure_ascii=False);stamp=now()
        db.execute('UPDATE research_reports SET title=?,version=?,document_json=?,updated_at=? WHERE id=?',(title.strip(),version,raw,stamp,key))
        db.execute('INSERT INTO research_report_versions VALUES(?,?,?,?)',(key,version,raw,stamp))
        return {'id':key,'version':version}
