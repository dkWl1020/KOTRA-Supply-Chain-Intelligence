"""Read-only regional dashboard; published employer statistics, never catalog counts."""
from functools import lru_cache
from pathlib import Path
from .phase12_economy import series
import sqlite3
import math
from contextlib import closing
from .industry_scope import catalog

@lru_cache(maxsize=8)
def _matrix(path,stamp,year,metric):
    with closing(sqlite3.connect(Path(path).as_uri()+'?mode=ro',uri=True)) as db:
        counts=dict(db.execute("SELECT region_id,COUNT(*) FROM phase12_cbp_county WHERE year=? AND naics_code='00' GROUP BY region_id",(year,)))
        values={(r,c):(n,v)for r,c,n,v in db.execute('SELECT region_id,naics_code,COUNT('+metric+'),SUM('+metric+') FROM phase12_cbp_county WHERE year=? AND length(naics_code)=6 GROUP BY region_id,naics_code',(year,))}
        observations={}
        for y,r,county,c,v in db.execute('SELECT year,region_id,county_fips,naics_code,'+metric+' FROM phase12_cbp_county WHERE year IN (?,?) AND length(naics_code)=6 AND '+metric+' IS NOT NULL',(year-1,year)):
            observations.setdefault((y,r),{})[(county,c)]=v
    result=[]
    for industry in catalog()['rows']:
        cells=[]
        for region in REGIONS:
            records=[values.get((region,c),(0,None)) for c in industry['codes']]
            expected=counts.get(region,0)*len(records);published=sum(n for n,v in records)
            subtotal=sum(v for n,v in records if v is not None) if published else None
            complete=bool(expected) and published==expected
            allowed=set(industry['codes']);now=observations.get((year,region),{});old=observations.get((year-1,region),{})
            cohort={k for k in now.keys()&old.keys() if k[1]in allowed}
            current=sum(now[k]for k in cohort) if cohort else None
            previous=sum(old[k]for k in cohort) if cohort else None
            cells.append({'region':region,'value':subtotal if complete else None,'reported_subtotal':subtotal,
                          'change':delta(current,previous),'cohort_current':current,'cohort_previous':previous,'cohort_count':len(cohort),
                          'published':published,'expected':expected,'status':'complete'if complete else'partial'if published else'missing'})
        result.append({'id':industry['id'],'name':industry['name'],'codes':industry['codes'],'note':industry['scope_note'],'cells':cells})
    return result

REGIONS=('US-CA-NORTH','US-WA','US-OR','US-ID','US-WY','US-MT','US-AK')
METRICS=('employment','establishments','annual_payroll_thousands')

def delta(current,previous):
    return (current/previous-1)*100 if all(type(v)in(int,float) and math.isfinite(v)for v in (current,previous)) and previous>0 else None

@lru_cache(maxsize=12)
def _series(path,stamp,code):
    return series(path,code)

def summary(path,params):
    region=params.get('region','US-CA-NORTH');code=params.get('naics','00')
    metric=params.get('metric','employment');year=int(params.get('year',2023))
    if region not in REGIONS or metric not in METRICS or not 2017<=year<=2023:
        raise ValueError('지역·지표·기간을 확인하세요.')
    p=Path(path).resolve()
    data=_series(str(p),p.stat().st_mtime_ns,code)
    rows=data['rows'];current=next((r for r in rows if r['region_id']==region and r['year']==year),None)
    previous=next((r for r in rows if r['region_id']==region and r['year']==year-1),None)
    cards=[{'metric':m,'value':current.get(m) if current else None,
            'reported_subtotal':current.get(m+'_reported_subtotal') if current else None,
            'change':delta(current.get(m),previous.get(m)) if current and previous else None}
           for m in METRICS]
    from .dashboard_sources import supplemental
    return {'region':region,'naics':code,'year':year,'metric':metric,'cards':cards,
            'supplemental':supplemental(p,region),
            'matrix':_matrix(str(p),p.stat().st_mtime_ns,year,metric),
            'comparison':[dict(r,change=delta(r[metric],next((a[metric] for a in rows if a['region_id']==r['region_id'] and a['year']==year-1),None))) for r in rows if r['year']==year],
            'trend':[r for r in rows if r['region_id']==region],
            'source_url':current.get('source_url') if current else None,
            'note':'CBP 고용주 사업체 · 2017 NAICS · North48 운영 정의 · 공개 억제/결측은 0이 아닙니다. 사업체 수는 등록 시설 수와 다릅니다.'}
