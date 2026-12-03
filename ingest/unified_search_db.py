"""Full-coverage, evidence-preserving facility search index.

Build: python -m ingest.unified_search_db --apply
Audit: python -m ingest.unified_search_db --audit
Search: python -m ingest.unified_search_db --query Intel --state OR
"""
import argparse
import json
import re
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path

DEFAULT_DB = Path('runtime/epa_facility_candidates.sqlite')
DDL = '''
CREATE TABLE IF NOT EXISTS unified_search_facility (
 registry_id TEXT PRIMARY KEY, name TEXT NOT NULL, street TEXT, city TEXT,
 county TEXT, state TEXT, postal TEXT, site_type TEXT, source_url TEXT,
 search_name TEXT NOT NULL, campus_key TEXT, industry_codes_json TEXT NOT NULL,
 industry_titles_json TEXT NOT NULL, organization_names_json TEXT NOT NULL,
 curated_companies_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_usf_state ON unified_search_facility(state);
CREATE INDEX IF NOT EXISTS idx_usf_campus ON unified_search_facility(campus_key);
'''


def _normalize(value):
    return ' '.join(re.findall(r'[A-Z0-9]+', (value or '').upper()))


def _campus(street, city, state):
    # A campus *candidate* only: no Registry IDs are merged.
    s = _normalize(street)
    s = re.sub(r'\b(AVENUE|AVE|ROAD|RD|STREET|ST|BOULEVARD|BLVD|PARKWAY|PKWY)\b',
               lambda m: {'AVENUE':'AVE','ROAD':'RD','STREET':'ST','BOULEVARD':'BLVD','PARKWAY':'PKWY'}.get(m.group(),m.group()), s)
    return '|'.join((state or '', _normalize(city), s)) if s and city and state else None


def _connect(path, readonly=True):
    p = Path(path).resolve()
    if not p.is_file():
        raise FileNotFoundError(str(p))
    db = sqlite3.connect(p.as_uri() + ('?mode=ro' if readonly else '?mode=rw'), uri=True, timeout=30)
    db.row_factory = sqlite3.Row
    return db


def _tables(db):
    return {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def build(db):
    tables = _tables(db)
    required = {'facility_unified_mart','facility_unified_organization','frs_organization_name_groups'}
    if not required <= tables:
        raise ValueError('Missing prerequisite tables: '+', '.join(sorted(required-tables)))
    orgs = defaultdict(set)
    for r in db.execute('''SELECT o.registry_id,g.display_name FROM facility_unified_organization o
                            JOIN frs_organization_name_groups g ON g.group_id=o.group_id'''):
        orgs[r[0]].add(r[1])
    curated = defaultdict(set)
    if 'company_facility_mart' in tables:
        for r in db.execute('SELECT registry_id,company_id FROM company_facility_mart'):
            curated[r[0]].add(r[1])
    codes, titles = defaultdict(set), defaultdict(set)
    if {'epa_facility_metadata','epa_facility_naics_labels','naics_official_labels'} <= tables:
        for r in db.execute('''SELECT m.registry_id,n.code,l.title FROM epa_facility_metadata m
            JOIN epa_facility_naics_labels n ON n.candidate_id=m.candidate_id
            LEFT JOIN naics_official_labels l ON l.code=n.code AND l.vintage=n.vintage
            WHERE m.registry_id IS NOT NULL'''):
            codes[r[0]].add(r[1])
            if r[2]: titles[r[0]].add(r[2])
    rows = []
    for r in db.execute('''SELECT registry_id,facility_name,street,city,county,state,postal,site_type,source_url
                           FROM facility_unified_mart ORDER BY registry_id'''):
        rid = r[0]
        rows.append((rid,r[1] or '',*tuple(r)[2:],_normalize(r[1]),_campus(r[2],r[3],r[5]),
                     json.dumps(sorted(codes[rid])),json.dumps(sorted(titles[rid])),
                     json.dumps(sorted(orgs[rid])),json.dumps(sorted(curated[rid]))))
    return rows


def audit(database=DEFAULT_DB):
    with closing(_connect(database)) as db:
        rows = build(db)
    campuses = Counter(r[10] for r in rows if r[10])
    return {'status':'ready','facilities':len(rows),
            'with_industry_codes':sum(json.loads(r[11]) != [] for r in rows),
            'with_organizations':sum(json.loads(r[13]) != [] for r in rows),
            'with_curated_candidates':sum(json.loads(r[14]) != [] for r in rows),
            'campus_candidate_groups':sum(n>1 for n in campuses.values()),
            'note':'Shared addresses are campus candidates, not proven duplicate facilities.'}


def apply(database=DEFAULT_DB):
    with closing(_connect(database,False)) as db:
        rows = build(db)
        with db:
            db.executescript(DDL)
            db.execute('DELETE FROM unified_search_facility')
            db.executemany('INSERT INTO unified_search_facility VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)', rows)
        return {'status':'imported','facilities':len(rows)}


def search(database=DEFAULT_DB, query='', state='', naics='', organization='', limit=50, offset=0):
    if type(limit) is not int or not 1 <= limit <= 500: raise ValueError('limit must be 1..500')
    if type(offset) is not int or offset < 0: raise ValueError('offset must be nonnegative')
    if naics and not re.fullmatch(r'\d{2,6}',naics): raise ValueError('naics must be 2..6 digits')
    if state and not re.fullmatch(r'[A-Za-z]{2}',state): raise ValueError('state must be 2 letters')
    tokens = _normalize(query).split()
    org_tokens = _normalize(organization).split()
    with closing(_connect(database)) as db:
        if 'unified_search_facility' not in _tables(db):
            raise ValueError('Search index missing; run --apply first')
        clause, args = '1=1', []
        if state:
            clause += ' AND state=?'; args.append(state.upper())
        matched = []
        for r in db.execute('SELECT * FROM unified_search_facility WHERE '+clause,args):
            d = dict(r)
            d['industry_codes'] = json.loads(d.pop('industry_codes_json'))
            d['industry_titles'] = json.loads(d.pop('industry_titles_json'))
            d['organizations'] = json.loads(d.pop('organization_names_json'))
            d['curated_company_ids'] = json.loads(d.pop('curated_companies_json'))
            if naics and not any(c.startswith(naics) for c in d['industry_codes']): continue
            searchable = d['search_name'] + ' ' + ' '.join(_normalize(n) for n in d['organizations'])
            words = searchable.split()
            if tokens and not all(t in words for t in tokens): continue
            if org_tokens and not any(all(t in _normalize(n).split() for t in org_tokens) for n in d['organizations']): continue
            score = (3 if _normalize(d['name']) == _normalize(query) and tokens else 0) + (2 if tokens and all(t in d['search_name'].split() for t in tokens) else 0)
            d.pop('search_name',None)
            matched.append((score,d))
    matched.sort(key=lambda x:(-x[0],x[1]['name'],x[1]['registry_id']))
    return {'total':len(matched),'limit':limit,'offset':offset,'rows':[x[1] for x in matched[offset:offset+limit]],
            'note':'Industry and organization values are registered metadata; campus keys do not merge facilities.'}


def campus(database=DEFAULT_DB, registry_id=''):
    with closing(_connect(database)) as db:
        row = db.execute('SELECT campus_key FROM unified_search_facility WHERE registry_id=?',(registry_id,)).fetchone()
        if row is None: raise ValueError('Unknown registry_id')
        if not row[0]: return {'registry_id':registry_id,'rows':[]}
        rows = [dict(r) for r in db.execute('''SELECT registry_id,name,street,city,state FROM unified_search_facility
                                                WHERE campus_key=? ORDER BY registry_id''',(row[0],))]
    return {'registry_id':registry_id,'rows':rows,'candidate_only':True}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--database',type=Path,default=DEFAULT_DB)
    p.add_argument('--apply',action='store_true');p.add_argument('--audit',action='store_true')
    p.add_argument('--query',default='');p.add_argument('--state',default='');p.add_argument('--naics',default='')
    p.add_argument('--organization',default='');p.add_argument('--registry-id',default='')
    p.add_argument('--limit',type=int,default=50);p.add_argument('--offset',type=int,default=0)
    p.add_argument('--output',type=Path)
    a=p.parse_args()
    if a.apply: result=apply(a.database)
    elif a.audit: result=audit(a.database)
    elif a.registry_id: result=campus(a.database,a.registry_id)
    else: result=search(a.database,a.query,a.state,a.naics,a.organization,a.limit,a.offset)
    payload=json.dumps(result,ensure_ascii=False,indent=2)
    if a.output:
        a.output.parent.mkdir(parents=True,exist_ok=True)
        a.output.write_text(payload+'\n',encoding='utf-8')
        print('Report saved:',a.output)
    else: print(payload)

if __name__=='__main__': main()
