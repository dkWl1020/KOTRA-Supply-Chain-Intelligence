"""Full-coverage FRS facility mart. Source records remain unchanged.

python -m ingest.facility_unified_mart --audit
python -m ingest.facility_unified_mart --apply
python -m ingest.facility_unified_mart --query Intel --state OR
"""
import argparse
import json
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path

DEFAULT_DB = Path('runtime/epa_facility_candidates.sqlite')
DDL = '''
CREATE TABLE IF NOT EXISTS facility_unified_mart (
 registry_id TEXT PRIMARY KEY, facility_name TEXT, street TEXT, city TEXT,
 county TEXT, state TEXT, postal TEXT, site_type TEXT, source_url TEXT,
 organization_groups INTEGER NOT NULL DEFAULT 0,
 relationship_records INTEGER NOT NULL DEFAULT 0,
 reported_roles_json TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS facility_unified_organization (
 registry_id TEXT NOT NULL, group_id TEXT NOT NULL,
 relationship_records INTEGER NOT NULL,
 reported_affiliations_json TEXT NOT NULL,
 PRIMARY KEY (registry_id, group_id),
 FOREIGN KEY (registry_id) REFERENCES facility_unified_mart(registry_id)
);
CREATE INDEX IF NOT EXISTS idx_fum_state ON facility_unified_mart(state);
CREATE INDEX IF NOT EXISTS idx_fum_org_group ON facility_unified_organization(group_id);
'''


def connect(path, readonly=True):
    path = Path(path).resolve()
    if not path.is_file():
        raise FileNotFoundError(str(path))
    db = sqlite3.connect(path.as_uri() + ('?mode=ro' if readonly else '?mode=rw'), uri=True)
    db.row_factory = sqlite3.Row
    return db


def validate(db):
    tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    needed = {'frs_national_facility', 'frs_organization_links'}
    if not needed.issubset(tables):
        raise ValueError('Missing tables: ' + ', '.join(sorted(needed - tables)))
    cols = {r[1] for r in db.execute('PRAGMA table_info(frs_national_facility)')}
    expected = {'registry_id','primary_name','street','city','county','state','postal','site_type','detail_url'}
    if not expected.issubset(cols):
        raise ValueError('Missing facility columns: ' + ', '.join(sorted(expected - cols)))


def _role(value):
    value = (value or '').strip().upper()
    if value == 'FORMER OWNER': return 'former_owner_reported'
    if value == 'OWNER/OPERATOR': return 'owner_operator_reported'
    if value in ('OPERATOR','OP'): return 'operator_reported'
    if value in ('OWNER','LAND OWNER'): return 'owner_reported'
    if 'PARENT' in value: return 'parent_reported'
    return 'other_reported'


def build(db):
    validate(db)
    facility_rows = []
    associations = []
    # Preaggregate by registry and group, never join into a multiplied facility table.
    grouped = {}
    for r in db.execute('''SELECT registry_id,group_id,affiliation_type,program_system,row_hash
                           FROM frs_organization_links ORDER BY registry_id,group_id'''):
        rid, gid, aff, program, fingerprint = r
        key = (rid, gid)
        entry = grouped.setdefault(key, {'seen':set(),'types':Counter(),'roles':Counter()})
        identity = fingerprint or (aff,program)
        if identity in entry['seen']: continue
        entry['seen'].add(identity)
        entry['types'][aff or ''] += 1
        entry['roles'][_role(aff)] += 1
    by_registry = {}
    for (rid,gid), entry in grouped.items():
        count = len(entry['seen'])
        associations.append((rid,gid,count,json.dumps(dict(sorted(entry['types'].items())),ensure_ascii=False)))
        reg = by_registry.setdefault(rid, {'groups':0,'records':0,'roles':Counter()})
        reg['groups'] += 1
        reg['records'] += count
        reg['roles'].update(entry['roles'])
    for r in db.execute('''SELECT registry_id,primary_name,street,city,county,state,postal,site_type,detail_url
                           FROM frs_national_facility ORDER BY registry_id'''):
        rid = r['registry_id']
        summary = by_registry.get(rid, {'groups':0,'records':0,'roles':{}})
        facility_rows.append(tuple(r) + (summary['groups'],summary['records'],
            json.dumps(dict(sorted(summary['roles'].items())),ensure_ascii=False)))
    known = {r[0] for r in facility_rows}
    orphans = sorted({a[0] for a in associations if a[0] not in known})
    return facility_rows, associations, orphans


def audit(path=DEFAULT_DB):
    with closing(connect(path)) as db:
        facilities, links, orphans = build(db)
    return {'status':'ready' if not orphans else 'issues_found',
            'facilities':len(facilities), 'facility_organization_groups':len(links),
            'facilities_with_organizations':sum(r[9]>0 for r in facilities),
            'facilities_with_street_address':sum(bool(r[2]) for r in facilities),
            'orphan_registry_ids':orphans[:20], 'orphan_count':len(orphans),
            'states':dict(sorted(Counter(r[5] for r in facilities).items())),
            'note':'FRS affiliations are reported relationships, not verified ownership or current operations.'}


def apply(path=DEFAULT_DB):
    with closing(connect(path,False)) as db:
        facilities, links, orphans = build(db)
        if orphans: raise ValueError('Orphan relationships detected; no changes applied')
        with db:
            db.executescript(DDL)
            db.execute('DELETE FROM facility_unified_organization')
            db.execute('DELETE FROM facility_unified_mart')
            db.executemany('INSERT INTO facility_unified_mart VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',facilities)
            db.executemany('INSERT INTO facility_unified_organization VALUES (?,?,?,?)',links)
        return {'status':'imported','facilities':len(facilities),'organization_links':len(links)}


def query(path=DEFAULT_DB, text='', state='', limit=50, offset=0):
    if not isinstance(limit,int) or isinstance(limit,bool) or not 1<=limit<=500: raise ValueError('limit must be 1..500')
    if not isinstance(offset,int) or isinstance(offset,bool) or offset<0: raise ValueError('offset must be nonnegative')
    with closing(connect(path)) as db:
        where = ['1=1']; args = []
        if text:
            where.append('(facility_name LIKE ? OR city LIKE ?)')
            args += ['%'+text+'%','%'+text+'%']
        if state:
            where.append('state=?'); args.append(state.upper())
        clause = ' AND '.join(where)
        total = db.execute('SELECT COUNT(*) FROM facility_unified_mart WHERE '+clause,args).fetchone()[0]
        rows = [dict(r) for r in db.execute('SELECT * FROM facility_unified_mart WHERE '+clause+' ORDER BY facility_name,registry_id LIMIT ? OFFSET ?',args+[limit,offset])]
    for row in rows: row['reported_roles'] = json.loads(row.pop('reported_roles_json'))
    return {'total':total,'rows':rows,'limit':limit,'offset':offset}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--database',type=Path,default=DEFAULT_DB)
    p.add_argument('--audit',action='store_true'); p.add_argument('--apply',action='store_true')
    p.add_argument('--query',default=''); p.add_argument('--state',default='')
    p.add_argument('--limit',type=int,default=50); p.add_argument('--offset',type=int,default=0)
    p.add_argument('--output',type=Path)
    a=p.parse_args()
    if a.apply: result=apply(a.database)
    elif a.audit or not a.query: result=audit(a.database)
    else: result=query(a.database,a.query,a.state,a.limit,a.offset)
    output=json.dumps(result,ensure_ascii=False,indent=2)
    if a.output:
        a.output.parent.mkdir(parents=True,exist_ok=True)
        a.output.write_text(output+'\n',encoding='utf-8')
        print('Report saved:',a.output)
    else: print(output)

if __name__=='__main__': main()
