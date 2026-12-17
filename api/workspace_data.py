"""Read-only product views over existing EPA/FRS catalogs. No identity inference."""
import json
import re
import math
import sqlite3
from contextlib import closing
from pathlib import Path


def open_readonly(path):
    db = sqlite3.connect(Path(path).resolve().as_uri() + '?mode=ro', uri=True, timeout=15)
    db.row_factory = sqlite3.Row
    tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if {'unified_search_facility', 'frs_echo_industry_codes', 'frs_echo_facility_profile', 'frs_echo_external_evidence'} <= tables:
        # Connection-local overlay: original FRS classifications remain untouched.
        db.execute('''CREATE TEMP VIEW recovered_echo_naics AS
            SELECT DISTINCT c.registry_id,c.code FROM main.frs_echo_industry_codes c
            JOIN main.frs_echo_facility_profile p ON p.registry_id=c.registry_id
            JOIN main.frs_echo_external_evidence r ON r.registry_id=p.registry_id
                AND r.response_sha256=p.response_sha256
            WHERE c.scheme='NAICS' AND length(c.code)=6 AND c.code NOT GLOB '*[^0-9]*'
                AND r.fetch_status='downloaded' AND r.http_status=200
                AND r.review_status!='rejected' ''')
        fields=[]
        for row in db.execute('PRAGMA main.table_info(unified_search_facility)'):
            name=row[1]
            if name=='industry_codes_json':
                fields.append('''CASE WHEN f.industry_codes_json IS NULL OR f.industry_codes_json='[]'
                    THEN COALESCE((SELECT json_group_array(code) FROM
                        (SELECT code FROM recovered_echo_naics e WHERE e.registry_id=f.registry_id ORDER BY code)),'[]')
                    ELSE f.industry_codes_json END AS industry_codes_json''')
            else:fields.append('f."'+name.replace('"','""')+'"')
        db.execute('CREATE TEMP VIEW unified_search_facility AS SELECT '+','.join(fields)+' FROM main.unified_search_facility f')
    return db


def substring_filter(q):
    """Candidate rowids only. LIKE still verifies every user-specified term."""
    return ' AND '.join('"'+t.replace('"','""')+'"' for t in q.split()
                        if len(t)>=3 and chr(0) not in t)


def browse(path, params):
    kind = params.get('kind', 'companies')
    if kind not in ('companies', 'facilities'):
        raise ValueError('Unknown result type')
    q, state, naics = (params.get(k, '').strip() for k in ('q', 'state', 'naics'))
    if len(q) > 160 or (state and not re.fullmatch('[A-Z]{2}', state)) or (naics and not re.fullmatch(r'\d{2,6}', naics)):
        raise ValueError('Invalid filters')
    limit, offset = int(params.get('limit', 30)), int(params.get('offset', 0))
    if not 1 <= limit <= 100 or not 0 <= offset <= 1000000:
        raise ValueError('Invalid pagination')
    sorts = {'name': 'display_name COLLATE NOCASE,group_id', 'facilities': 'facility_count DESC,display_name COLLATE NOCASE,group_id'} if kind == 'companies' else {'name': 'name COLLATE NOCASE,registry_id', 'state': 'state,name COLLATE NOCASE,registry_id'}
    sort = params.get('sort') or ('facilities' if kind == 'companies' else 'name')
    if sort not in sorts:
        raise ValueError('Invalid sorting')
    table = 'company_candidate_catalog' if kind == 'companies' else 'unified_search_facility'
    name = 'display_name' if kind == 'companies' else 'name'
    clauses, args = [], []
    def like(v):
        return '%' + v.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_') + '%'
    if q:
        if kind == 'companies':
            clauses.append(f"{name} LIKE ? ESCAPE '\\'")
            args.append(like(q))
        else:
            for term in q.split():
                clauses.append("(name LIKE ? ESCAPE '\\' OR organization_names_json LIKE ? ESCAPE '\\')")
                args.extend([like(term)] * 2)
    if state:
        clauses.append('EXISTS(SELECT 1 FROM json_each(states_json) WHERE value=?)' if kind == 'companies' else 'state=?')
        args.append(state)
    if naics:
        clauses.append('EXISTS(SELECT 1 FROM json_each(industry_codes_json) WHERE value LIKE ?)')
        args.append(naics + '%')
    if params.get('industry'):
        from .industry_scope import catalog
        scope=next((r for r in catalog()['rows'] if r['id']==params['industry']),None)
        if scope is None:raise ValueError('Unknown industry')
        codes=scope['codes']
        clauses.append('EXISTS(SELECT 1 FROM json_each(industry_codes_json) WHERE value IN ('+','.join('?'for _ in codes)+'))')
        args.extend(codes)
    where = ' WHERE ' + ' AND '.join(clauses) if clauses else ''
    with closing(open_readonly(path)) as db:
        if kind=='facilities' and substring_filter(q) and db.execute(
                "SELECT 1 FROM sqlite_master WHERE name='directory_terms'").fetchone():
            where+=' AND rowid IN (SELECT rowid FROM directory_terms WHERE directory_terms MATCH ?)'
            args.append(substring_filter(q))
        total = db.execute(f'SELECT COUNT(*) FROM {table}' + where, args).fetchone()[0]
        fields = 'group_id,display_name,facility_count,states_json,industry_codes_json' if kind == 'companies' else 'registry_id,name,street,city,state,industry_codes_json,industry_titles_json,source_url'
        rows = [dict(r) for r in db.execute(f'SELECT {fields} FROM {table}' + where + ' ORDER BY ' + sorts[sort] + ' LIMIT ? OFFSET ?', args + [limit, offset])]
    for row in rows:
        row['naics'] = json.loads(row.pop('industry_codes_json'))
        if kind == 'companies':
            row['name'] = row.pop('display_name')
            row['states'] = json.loads(row.pop('states_json'))
            row['facilities'] = row.pop('facility_count')
        else:
            row['industry_titles'] = json.loads(row.pop('industry_titles_json'))
    return {'rows': rows, 'total': total, 'limit': limit, 'offset': offset, 'kind': kind, 'sort': sort,
            'scope': 'FRS organization name groups; not verified legal entities' if kind == 'companies' else 'Registered facilities; industry codes do not prove manufacturing'}


def facility(path, registry_id):
    if not re.fullmatch(r'\d{12}', registry_id):
        raise ValueError('Invalid registry ID')
    with closing(open_readonly(path)) as db:
        row = db.execute('SELECT * FROM unified_search_facility WHERE registry_id=?', (registry_id,)).fetchone()
        if row is None:
            return None
        result = dict(row)
        for name in ('industry_codes', 'industry_titles', 'organization_names', 'curated_companies'):
            result[name] = json.loads(result.pop(name + '_json'))
        result.pop('search_name', None)
        result['coordinates']=None
        if db.execute("SELECT 1 FROM sqlite_temp_master WHERE name='recovered_echo_naics'").fetchone():
            result['supplemental_naics']=[dict(r) for r in db.execute('''SELECT code,
                'EPA ECHO reported code; classification vintage unconfirmed' AS basis,
                'https://echo.epa.gov/detailed-facility-report?fid=' || registry_id AS source_url
                FROM recovered_echo_naics WHERE registry_id=? ORDER BY code''',(registry_id,))]
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='frs_facility_enrichment'").fetchone():
            point=db.execute('SELECT latitude,longitude FROM frs_facility_enrichment WHERE registry_id=?',(registry_id,)).fetchone()
            if point and all(type(v)in(int,float) and math.isfinite(v)for v in point) and -90<=point[0]<=90 and -180<=point[1]<=180:
                result['coordinates']={'latitude':point[0],'longitude':point[1],'basis':'EPA stored Registry ID coordinates'}
        result['organizations'] = [dict(r) for r in db.execute('''SELECT DISTINCT l.group_id,g.display_name AS name,l.affiliation_type
            FROM frs_organization_links l JOIN frs_organization_name_groups g ON g.group_id=l.group_id
            WHERE l.registry_id=? ORDER BY g.display_name,l.affiliation_type''', (registry_id,))]
    return result


def issuer(path, cik):
    if not re.fullmatch(r'\d{1,10}', cik):
        raise ValueError('Invalid CIK')
    cik = cik.zfill(10)
    with closing(open_readonly(path)) as db:
        record = db.execute('SELECT profile_json,source_url,imported_at FROM company_sec_profiles WHERE cik=?', (cik,)).fetchone()
        if record is None:
            return None
        profile = json.loads(record[0])
        result = {'cik': cik, 'profile': profile, 'source_url': record[1], 'imported_at': record[2],
                  'business': [], 'identity_confirmed': False,
                  'note': 'SEC issuer record only. The originating FRS organization is an identity candidate, not a verified match.'}
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if 'company_sec_business_candidates' in tables:
            result['business'] = [dict(r) for r in db.execute('''SELECT filing_url,filing_date,excerpt,source_sha256,collected_at,review_status
                FROM company_sec_business_candidates WHERE cik=? ORDER BY filing_date DESC LIMIT 5''', (cik,))]
        if 'phase13_sec_business' in tables:
            collected = db.execute('''SELECT filing_url,filing_date,excerpt,sha256 AS source_sha256,collected_at,
                'pending' AS review_status FROM phase13_sec_business WHERE cik=? AND status='text_candidate' ''', (cik,)).fetchall()
            by_url = {r['filing_url']: r for r in result['business']}
            for item in collected:
                by_url.setdefault(item['filing_url'], dict(item))
            result['business'] = sorted(by_url.values(), key=lambda r:r.get('filing_date') or '', reverse=True)[:5]
    return result


def map_data(path, params):
    zoom=int(params.get('zoom',4))
    if not 2<=zoom<=18:raise ValueError('Invalid map zoom')
    q=params.get('q','').strip();state=params.get('state','');naics=params.get('naics','')
    offset=int(params.get('offset',0))
    if len(q)>160 or not 0<=offset<=1000000:raise ValueError('Invalid map request')
    if state and not re.fullmatch('[A-Z]{2}',state):raise ValueError('Invalid state')
    if naics and not re.fullmatch(r'\d{2,6}',naics):raise ValueError('Invalid NAICS')
    clauses=['g.latitude BETWEEN -90 AND 90','g.longitude BETWEEN -180 AND 180'];args=[]
    if params.get('region'):
        from .workspace_geography import boundary
        region=params['region'];area=boundary(Path(__file__).resolve().parents[1],region)
        if not area['ready']:raise ValueError('경계 자료가 없습니다. 지도 지역 필터를 해제하세요.')
        if region in ('US-CA-NORTH','US-CA-BAY9'):
            names=[f['properties']['BASENAME'].upper()for f in area['features']]
            clauses.append("f.state='CA' AND UPPER(TRIM(f.county)) IN ("+','.join('?'for _ in names)+')');args+=names
        else:
            clauses.append('f.state=?');args.append(region.removeprefix('US-'))
    if params.get('bbox'):
        bounds=[float(v) for v in params['bbox'].split(',')]
        if len(bounds)!=4 or not all(math.isfinite(v) for v in bounds):raise ValueError('Invalid bbox')
        west,south,east,north=bounds
        if not(-180<=west<=180 and -180<=east<=180 and west!=east and -90<=south<north<=90):raise ValueError('Invalid bbox')
        if west<east:clauses.append('g.longitude BETWEEN ? AND ?')
        else:clauses.append('(g.longitude>=? OR g.longitude<=?)')
        clauses.append('g.latitude BETWEEN ? AND ?');args += [west,east,south,north]
    if q:
        for term in q.split():
            term='%'+term.replace('\\','\\\\').replace('%','\\%').replace('_','\\_')+'%'
            clauses.append("(f.name LIKE ? ESCAPE '\\' OR f.organization_names_json LIKE ? ESCAPE '\\')");args += [term,term]
    if state:clauses.append('f.state=?');args.append(state)
    if naics:clauses.append('EXISTS(SELECT 1 FROM json_each(f.industry_codes_json) WHERE value LIKE ?)');args.append(naics+'%')
    base=' FROM unified_search_facility f JOIN frs_facility_enrichment g ON g.registry_id=f.registry_id WHERE '+' AND '.join(clauses)
    with closing(open_readonly(path)) as db:
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='registry_terms'").fetchone():
            # State single files carry facility names only, never organization aliases.
            base=' FROM registry_points f WHERE '+' AND '.join(clauses).replace('g.', 'f.')
            terms=substring_filter(q)
            if terms:
                base+=' AND f.rowid IN (SELECT rowid FROM registry_terms WHERE registry_terms MATCH ?)'
                args.append(terms)
            db.execute('PRAGMA temp_store=MEMORY')
            db.execute('PRAGMA cache_size=-32768')
            cell=360/(2**zoom*4)
            rows=[dict(r) for r in db.execute("""SELECT registry_id,COALESCE(NULLIF(name,''),registry_id) AS name,
                    city,state,latitude,longitude"""+base+' ORDER BY name,registry_id LIMIT 30 OFFSET ?', args+[offset])]
            markers=[dict(r) for r in db.execute("""SELECT COUNT(*) AS count,AVG(latitude) AS latitude,
                    AVG(longitude) AS longitude,MIN(registry_id) AS registry_id,
                    MIN(COALESCE(NULLIF(name,''),registry_id)) AS name"""+base+"""
                    GROUP BY CAST((longitude+180)/? AS INTEGER),CAST((latitude+90)/? AS INTEGER)
                    LIMIT 2001""",args+[cell,cell])]
            total=sum(m['count'] for m in markers) if len(markers)<=2000 else db.execute('SELECT COUNT(*)'+base,args).fetchone()[0]
            return {'rows':rows,'markers':markers[:2000],'truncated':len(markers)>2000,'total':total,
                    'offset':offset,'source':'epa_frs_state','note':'EPA FRS site name matches only. No ownership inference.'}
        total=db.execute('SELECT COUNT(*)'+base,args).fetchone()[0]
        rows=[dict(r) for r in db.execute('SELECT f.registry_id,f.name,f.city,f.state,g.latitude,g.longitude'+base+' ORDER BY f.name,f.registry_id LIMIT 30 OFFSET ?',args+[offset])]
        cell=360/(2**zoom*4)
        markers=[dict(r) for r in db.execute('SELECT COUNT(*) AS count,AVG(g.latitude) AS latitude,AVG(g.longitude) AS longitude,MIN(f.registry_id) AS registry_id,MIN(f.name) AS name'+base+' GROUP BY CAST((g.longitude+180)/? AS INTEGER),CAST((g.latitude+90)/? AS INTEGER) LIMIT 2001',args+[cell,cell])]
    return {'rows':rows,'markers':markers[:2000],'truncated':len(markers)>2000,'total':total,'offset':offset,
            'note':'Only stored EPA coordinates matched by Registry ID; cluster centroids are display aggregates, not facilities.'}
