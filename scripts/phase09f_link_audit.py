"""Read-only local HTTP/SQLite cross-check. Does not infer corporate ownership."""
import argparse
import json
import sqlite3
import time
import urllib.error
import urllib.parse
import urllib.request
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path


def get_json(base, path, timeout=12):
    url = base + path
    start = time.perf_counter()
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={'Accept':'application/json'}, method='GET'), timeout=timeout) as r:
            data = r.read(2_000_001)
            if len(data) > 2_000_000:
                return {'http':r.status,'error':'response_over_2MB','ms':round((time.perf_counter()-start)*1000,1)}
            return {'http':r.status,'data':json.loads(data),'ms':round((time.perf_counter()-start)*1000,1)}
    except urllib.error.HTTPError as e:
        return {'http':e.code,'error':'http_error','ms':round((time.perf_counter()-start)*1000,1)}
    except (OSError, ValueError, TimeoutError) as e:
        return {'error':type(e).__name__,'ms':round((time.perf_counter()-start)*1000,1)}


def check(base, db_path, sample=8):
    parsed = urllib.parse.urlsplit(base)
    if parsed.scheme != 'http' or parsed.hostname not in ('127.0.0.1','localhost','::1') or parsed.username or parsed.password or parsed.path not in ('','/') or parsed.query or parsed.fragment:
        raise ValueError('Local HTTP origin required')
    path = Path(db_path).resolve()
    if not path.is_file():
        raise FileNotFoundError(path)
    origin = base.rstrip('/')
    checks=[]
    def record(name, ok, detail):
        checks.append({'name':name,'status':'pass' if ok else 'fail','detail':detail})
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as db:
        expected_org=db.execute('SELECT COUNT(*) FROM company_candidate_catalog').fetchone()[0]
        expected_fac=db.execute('SELECT COUNT(*) FROM epa_facility_candidates').fetchone()[0]
        org=get_json(origin,'/api/companies/search?limit='+str(sample))
        rows=org.get('data',{}).get('rows',[]) if isinstance(org.get('data'),dict) else []
        record('organization_total',org.get('http')==200 and org['data'].get('total')==expected_org,{'http':org.get('http'),'api_total':org.get('data',{}).get('total'),'db_total':expected_org})
        for row in rows[:sample]:
            gid=row.get('group_id','')
            detail=get_json(origin,'/api/companies/detail?'+urllib.parse.urlencode({'group_id':gid,'limit':10}))
            data=detail.get('data',{})
            match=db.execute('SELECT display_name,facility_count FROM company_candidate_catalog WHERE group_id=?',(gid,)).fetchone()
            valid=detail.get('http')==200 and match is not None and data.get('group_id')==gid and data.get('name')==match[0] and data.get('facility_count')==match[1]
            record('organization_detail_'+gid,valid,{'http':detail.get('http'),'name_match':data.get('name')==match[0] if match else False,'facility_count_match':data.get('facility_count')==match[1] if match else False})
            for fac in data.get('facilities',[])[:5]:
                rid=fac.get('registry_id')
                exists=db.execute('SELECT 1 FROM frs_organization_links WHERE group_id=? AND registry_id=?',(gid,rid)).fetchone() is not None
                record('reported_frs_link_'+str(rid),exists,{'group_id':gid,'registry_id':rid,'reported_association_only':True})
        fac=get_json(origin,'/api/epa/facilities?limit='+str(sample))
        frows=fac.get('data',{}).get('rows',[]) if isinstance(fac.get('data'),dict) else []
        record('facility_total',fac.get('http')==200 and fac['data'].get('total')==expected_fac,{'http':fac.get('http'),'api_total':fac.get('data',{}).get('total'),'db_total':expected_fac})
        for row in frows[:sample]:
            cid=row.get('candidate_id','')
            detail=get_json(origin,'/api/epa/detail?'+urllib.parse.urlencode({'id':cid}))
            data=detail.get('data',{})
            match=db.execute('SELECT name,region_id FROM epa_facility_candidates WHERE candidate_id=?',(cid,)).fetchone()
            valid=detail.get('http')==200 and match is not None and data.get('candidate_id')==cid and data.get('name')==match[0] and data.get('region_id')==match[1]
            record('facility_detail_'+cid,valid,{'http':detail.get('http'),'name_match':data.get('name')==match[0] if match else False,'region_match':data.get('region_id')==match[1] if match else False,'source_url_present':bool(data.get('source_url'))})
        # Bounded map: one region and a name filter, never fetch 20k points for an audit.
        map_result=get_json(origin,'/api/epa/map-points?'+urllib.parse.urlencode({'region':'US-AK','q':'zzzz_nonexistent_audit_name'}))
        md=map_result.get('data',{})
        record('bounded_map',map_result.get('http')==200 and isinstance(md.get('rows'),list) and md.get('total_geocoded_matches')==0,{'http':map_result.get('http'),'rows':len(md.get('rows',[])) if isinstance(md.get('rows'),list) else None})
        # SEC tables exist but no verified CIK mapping to organization group is assumed.
        sec_count=db.execute('SELECT COUNT(*) FROM company_sec_profiles').fetchone()[0]
        record('sec_inventory_only',True,{'sec_profiles':sec_count,'identity_validation':'not_performed; requires source evidence'})
    return {'generated_at_utc':datetime.now(timezone.utc).isoformat(),'base_url':origin,'db_file':path.name,'sample_limit':sample,'read_only':True,'checks':checks,'summary':{'pass':sum(x['status']=='pass' for x in checks),'fail':sum(x['status']=='fail' for x in checks)},'limitations':['FRS links are reported associations, not ownership or supply relationships.','SEC CIK identity and source URL validity are not proven.','Map check uses a narrow empty-result query; full map performance is not measured.']}


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--base-url',default='http://127.0.0.1:8001')
    p.add_argument('--db',default='runtime/epa_facility_candidates.sqlite')
    p.add_argument('--out',default='runtime/audits/phase_09f_link_audit.json')
    p.add_argument('--sample',type=int,default=8)
    a=p.parse_args()
    if not 1<=a.sample<=20: p.error('sample must be 1..20')
    report=check(a.base_url,a.db,a.sample)
    out=Path(a.out);out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(report['summary']))
    if report['summary']['fail']:raise SystemExit(1)

if __name__=='__main__':main()
