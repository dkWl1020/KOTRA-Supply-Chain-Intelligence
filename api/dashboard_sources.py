"""Source-checked supplementary observations and deterministic factual briefings."""
import json,hashlib,sqlite3
from pathlib import Path
from contextlib import closing

def trend_change(rows):
    if not rows:return None
    last=rows[-1];period=last['period'];previous=next((r for r in rows if r['period']==str(int(period[:4])-1)+period[4:]),None)
    return (last['value']/previous['value']-1)*100 if previous and previous['value']>0 else None

def supplemental(core,region):
    root=Path(core).resolve().parents[1];folder=root/'runtime/dashboard_sources';out={'trade':[],'ports':None,'gdp':[],'briefings':[],'errors':[]}
    # CA statewide benchmark is never substituted for North48 trade.
    if region!='US-CA-NORTH':
        state=region.removeprefix('US-')
        for country in ('0000','5800'):
            p=folder/'trade'/(state+'_'+country+'.json');m=p.with_suffix('.meta.json')
            if not p.exists() or not m.exists():continue
            try:
                meta=json.loads(m.read_text());raw=p.read_bytes()
                if hashlib.sha256(raw).hexdigest()!=meta['sha256']:raise ValueError('Trade source hash mismatch')
                data=json.loads(raw);rows=[]
                for v in data[1:]:
                    r=dict(zip(data[0],v))
                    if r.get('STATE')!=state:raise ValueError('Trade geography mismatch')
                    if country=='5800' and r.get('CTY_CODE')!='5800':raise ValueError('Trade country mismatch')
                    if country=='0000' and r.get('CTY_NAME')!='TOTAL FOR ALL COUNTRIES':raise ValueError('Trade total scope mismatch')
                    rows.append({'period':r['time'],'value':int(r['ALL_VAL_MO'])})
                if len({r['period']for r in rows})!=len(rows):raise ValueError('Duplicate trade period')
                rows.sort(key=lambda r:r['period']);out['trade'].append({'country':country,'rows':rows,'source_url':'https://www.census.gov/foreign-trade/statistics/historical/state.html','query_url':meta['source_url'],'unit':'USD','change':trend_change(rows)})
            except (ValueError,KeyError,TypeError) as e:out['errors'].append(str(e))
    p=folder/'ports/nwsa.json'
    if p.exists():
        try:
            port=json.loads(p.read_text())
            if not isinstance(port.get('rows'),list) or not port.get('source_url','').startswith('https://'):raise ValueError('Invalid port snapshot')
            out['ports']=port
            out['ports']['scope_note']='Seattle/Tacoma NWSA 거점 통계 · 선택 지역 전체 물동량이나 개별 기업 이용량이 아닙니다.'
        except (ValueError,KeyError,TypeError):out['errors'].append('Port snapshot unavailable')
    with closing(sqlite3.connect(Path(core).resolve().as_uri()+'?mode=ro',uri=True)) as db:
        if region!='US-CA-NORTH' and db.execute("SELECT 1 FROM sqlite_master WHERE name='economic_observations'").fetchone():
            out['gdp']=[{'period':str(y),'value':v,'unit':u,'source_url':url}for y,v,u,url in db.execute("SELECT year,value,unit,source_url FROM economic_observations WHERE source='bea' AND region_id=? AND series_key='CAGDP1:1' AND unit='thousand_chained_2017_usd' ORDER BY year",(region,))]
    for t in out['trade']:
        if t['rows']:
            latest=t['rows'][-1];out['briefings'].append({'title':'한국향 수출'if t['country']=='5800'else'세계 수출','period':latest['period'],'value':latest['value'],'change':t['change'],'unit':'USD','source_url':t['source_url'],'fact':'주 운송출발지 기준 상품 수출입니다. 해당 지역 생산액·한국 기업 매출로 해석하지 않습니다.'})
    if out['ports']:
        rows=sorted((r for r in out['ports']['rows']if r['metric']=='total_teu'),key=lambda r:r['period'])
        if rows:out['briefings'].append({'title':'NWSA 컨테이너 물동량','period':rows[-1]['period'],'value':rows[-1]['value'],'change':trend_change(rows),'unit':'TEU','source_url':out['ports']['source_url'],'fact':out['ports']['scope_note']})
    return out
