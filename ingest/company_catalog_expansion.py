"""Build a searchable FRS organization candidate catalog without promoting legal identity.

The existing curated companies table is deliberately not modified.
"""
import argparse
from collections import Counter, defaultdict
from contextlib import closing
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3

DEFAULT_DB = Path('runtime/epa_facility_candidates.sqlite')


def connect(path, readonly=False):
    path = Path(path).resolve()
    if not path.exists():
        raise FileNotFoundError(path)
    if readonly:
        return sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)
    return sqlite3.connect(path)


def require(db):
    names = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    required = {'frs_organization_name_groups', 'frs_organization_links', 'frs_national_facility'}
    missing = required - names
    if missing:
        raise ValueError('Missing prerequisite tables: ' + ', '.join(sorted(missing)))
    return names


def _data(db):
    names = require(db)
    groups = db.execute('SELECT group_id,display_name FROM frs_organization_name_groups ORDER BY group_id').fetchall()
    linked = defaultdict(dict)
    roles = defaultdict(Counter)
    for gid, rid, role in db.execute('SELECT group_id,registry_id,affiliation_type FROM frs_organization_links'):
        if not gid or not rid:
            continue
        linked[gid][rid] = True
        if role:
            roles[gid][role] += 1
    locations = {}
    for rid, state, city in db.execute('SELECT registry_id,state,city FROM frs_national_facility'):
        locations[rid] = (state or '', city or '')
    industry = defaultdict(set)
    if 'unified_search_facility' in names:
        for rid, raw in db.execute('SELECT registry_id,industry_codes_json FROM unified_search_facility'):
            try:
                codes = json.loads(raw or '[]')
            except (ValueError, TypeError):
                codes = []
            if isinstance(codes, list):
                industry[rid].update(str(x) for x in codes if x)
    curated = defaultdict(set)
    if 'curated_frs_match_candidates' in names:
        for company_id, gid in db.execute('SELECT company_id,group_id FROM curated_frs_match_candidates'):
            curated[gid].add(company_id)
    result = []
    for gid, name in groups:
        rids = linked.get(gid, {})
        states = sorted({locations[r][0] for r in rids if r in locations and locations[r][0]})
        codes = sorted({c for r in rids for c in industry[r]})
        result.append((gid, name, len(rids), json.dumps(states), json.dumps(codes),
                       json.dumps(dict(sorted(roles[gid].items()))),
                       json.dumps(sorted(curated[gid])), 'frs_name_group_candidate'))
    return result


def build(database=DEFAULT_DB, apply=False):
    with closing(connect(database, readonly=not apply)) as db:
        records = _data(db)
        report = {'mode': 'apply' if apply else 'dry-run', 'organization_candidates': len(records),
                  'with_facilities': sum(r[2] > 0 for r in records),
                  'facility_links': sum(r[2] for r in records),
                  'with_curated_match_candidates': sum(r[6] != '[]' for r in records),
                  'note': 'FRS name groups are not verified distinct legal companies.'}
        if apply:
            db.execute('BEGIN')
            try:
                db.execute('''CREATE TABLE IF NOT EXISTS company_candidate_catalog (
                    group_id TEXT PRIMARY KEY, display_name TEXT NOT NULL,
                    facility_count INTEGER NOT NULL, states_json TEXT NOT NULL,
                    industry_codes_json TEXT NOT NULL, reported_roles_json TEXT NOT NULL,
                    curated_company_ids_json TEXT NOT NULL, identity_status TEXT NOT NULL)''')
                db.execute('CREATE INDEX IF NOT EXISTS idx_ccc_name ON company_candidate_catalog(display_name COLLATE NOCASE)')
                db.execute('DELETE FROM company_candidate_catalog')
                db.executemany('INSERT INTO company_candidate_catalog VALUES (?,?,?,?,?,?,?,?)', records)
                db.commit()
            except Exception:
                db.rollback()
                raise
        report['status'] = 'imported' if apply else 'ready'
        return report


def search(database=DEFAULT_DB, query='', state='', naics='', limit=30, offset=0):
    limit, offset = max(1, min(200, int(limit))), max(0, int(offset))
    with closing(connect(database, readonly=True)) as db:
        if 'company_candidate_catalog' not in require(db):
            raise ValueError('Run --apply first')
        sql = ' FROM company_candidate_catalog WHERE 1=1'
        args = []
        if query:
            sql += " AND display_name LIKE ? ESCAPE '\\' COLLATE NOCASE"
            args.append('%' + query.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_') + '%')
        if state:
            sql += ' AND EXISTS (SELECT 1 FROM json_each(states_json) WHERE value=?)'
            args.append(state.upper())
        if naics:
            sql += ' AND EXISTS (SELECT 1 FROM json_each(industry_codes_json) WHERE value LIKE ?)'
            args.append(naics + '%')
        total = db.execute('SELECT count(*)' + sql, args).fetchone()[0]
        rows = db.execute('SELECT group_id,display_name,facility_count,states_json,industry_codes_json,reported_roles_json,curated_company_ids_json,identity_status' + sql + ' ORDER BY facility_count DESC,display_name COLLATE NOCASE,group_id LIMIT ? OFFSET ?', args + [limit,offset]).fetchall()
        return {'total': total, 'limit': limit, 'offset': offset, 'rows': [dict(group_id=r[0], name=r[1], facilities=r[2], states=json.loads(r[3]), naics=json.loads(r[4]), reported_roles=json.loads(r[5]), curated_company_candidates=json.loads(r[6]), identity_status=r[7]) for r in rows], 'note':'Candidate organization names; no legal identity or ownership inference.'}


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--database', default=str(DEFAULT_DB))
    p.add_argument('--apply', action='store_true')
    p.add_argument('--query', default=None)
    p.add_argument('--state', default='')
    p.add_argument('--naics', default='')
    p.add_argument('--limit', type=int, default=30)
    p.add_argument('--offset', type=int, default=0)
    p.add_argument('--output')
    args = p.parse_args()
    result = search(args.database, args.query, args.state, args.naics, args.limit, args.offset) if args.query is not None or args.state or args.naics else build(args.database,args.apply)
    payload = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output:
        dest = Path(args.output)
        dest.parent.mkdir(parents=True,exist_ok=True)
        dest.write_text(payload+'\n',encoding='utf-8')
    print(payload)

if __name__ == '__main__':
    main()
