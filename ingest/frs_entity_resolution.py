"""Build conservative, source-traceable FRS organization name groups.

No group is asserted to be a legal entity or verified operator. All source
organization rows are retained by row hash. Run --apply only after dry-run.
"""
import argparse
import hashlib
import json
import re
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path

DDL = '''
CREATE TABLE IF NOT EXISTS frs_organization_name_groups (
 group_id TEXT PRIMARY KEY, normalized_name TEXT NOT NULL, display_name TEXT NOT NULL,
 distinct_facilities INTEGER NOT NULL, source_rows INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS frs_organization_links (
 registry_id TEXT NOT NULL, row_hash TEXT NOT NULL, group_id TEXT NOT NULL,
 original_name TEXT NOT NULL, affiliation_type TEXT NOT NULL,
 program_system TEXT NOT NULL, source_archive_sha256 TEXT NOT NULL,
 PRIMARY KEY(registry_id,row_hash),
 FOREIGN KEY(group_id) REFERENCES frs_organization_name_groups(group_id));
CREATE INDEX IF NOT EXISTS idx_frs_org_links_group ON frs_organization_links(group_id);
CREATE INDEX IF NOT EXISTS idx_frs_org_links_registry ON frs_organization_links(registry_id);
'''


def normalize_name(value):
    # Keep legal suffixes: removing INC/LLC can merge distinct legal entities.
    return ' '.join(re.findall(r'[A-Z0-9]+', (value or '').upper()))


def _open(path, readonly=False):
    path = Path(path).resolve()
    if not path.is_file():
        raise FileNotFoundError(str(path))
    return sqlite3.connect(path.as_uri() + ('?mode=ro' if readonly else '?mode=rw'), uri=True)


def _load(db):
    required = {'frs_national_related', 'frs_national_facility', 'frs_national_import_log'}
    present = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if not required <= present:
        raise ValueError('FRS national import tables missing')
    if not db.execute('SELECT 1 FROM frs_national_import_log LIMIT 1').fetchone():
        raise ValueError('FRS national import not completed')
    known = {r[0] for r in db.execute('SELECT registry_id FROM frs_national_facility')}
    groups = {}
    links = []
    skipped = Counter()
    for rid, rowhash, payload, digest in db.execute("SELECT registry_id,row_hash,payload_json,source_archive_sha256 FROM frs_national_related WHERE kind='organization' ORDER BY registry_id,row_hash"):
        if rid not in known:
            skipped['orphan'] += 1
            continue
        obj = json.loads(payload)
        name = str(obj.get('ORG_NAME') or '').strip()
        normalized = normalize_name(name)
        if not normalized:
            skipped['empty_name'] += 1
            continue
        gid = 'FRS-NAME-' + hashlib.sha256(normalized.encode()).hexdigest()[:20]
        entry = groups.setdefault(gid, {'normalized': normalized, 'names': Counter(), 'facilities': set(), 'rows': 0})
        entry['names'][name] += 1
        entry['facilities'].add(rid)
        entry['rows'] += 1
        links.append((rid,rowhash,gid,name,str(obj.get('AFFILIATION_TYPE') or ''),str(obj.get('PGM_SYS_ACRNM') or ''),digest))
    return groups, links, dict(skipped)


def run(database, apply=False):
    with closing(_open(database, readonly=not apply)) as db:
        groups, links, skipped = _load(db)
        report = {'source_organization_rows': len(links) + sum(skipped.values()),
                  'name_groups': len(groups), 'linked_rows': len(links),
                  'groups_with_multiple_facilities': sum(len(g['facilities']) > 1 for g in groups.values()),
                  'skipped': skipped, 'mode': 'apply' if apply else 'dry-run',
                  'note': 'Name groups are search candidates, not verified legal entities or operators.'}
        if apply:
            with db:
                db.executescript(DDL)
                db.execute('DELETE FROM frs_organization_links')
                db.execute('DELETE FROM frs_organization_name_groups')
                db.executemany('INSERT INTO frs_organization_name_groups VALUES (?,?,?,?,?)',
                    ((gid, g['normalized'], sorted(g['names'].items(),key=lambda p:(-p[1],p[0]))[0][0],len(g['facilities']),g['rows']) for gid,g in groups.items()))
                db.executemany('INSERT INTO frs_organization_links VALUES (?,?,?,?,?,?,?)', links)
            report['status'] = 'imported'
        else:
            report['status'] = 'ready'
        return report


def lookup(database, query, limit=30):
    if not isinstance(limit,int) or isinstance(limit,bool) or not 1 <= limit <= 200:
        raise ValueError('limit must be 1..200')
    term = normalize_name(query)
    if not term:
        raise ValueError('query required')
    with closing(_open(database, readonly=True)) as db:
        rows = db.execute('''SELECT group_id,display_name,distinct_facilities,source_rows
            FROM frs_organization_name_groups WHERE instr(normalized_name,?)>0
            ORDER BY CASE WHEN normalized_name=? THEN 0 WHEN normalized_name LIKE ? THEN 1 ELSE 2 END,
            distinct_facilities DESC,display_name LIMIT ?''', (term,term,term+'%',limit)).fetchall()
        return {'rows':[dict(zip(('group_id','name','facilities','source_rows'),r)) for r in rows],
                'note':'Name matches do not establish common ownership or operation.'}


def facilities(database, group_id, limit=100):
    if not group_id.startswith('FRS-NAME-') or not isinstance(limit,int) or not 1 <= limit <= 500:
        raise ValueError('Invalid group or limit')
    with closing(_open(database, readonly=True)) as db:
        rows = db.execute('''SELECT DISTINCT f.registry_id,f.primary_name,f.city,f.state,f.site_type,f.detail_url
            FROM frs_organization_links l JOIN frs_national_facility f ON f.registry_id=l.registry_id
            WHERE l.group_id=? ORDER BY f.primary_name,f.registry_id LIMIT ?''',(group_id,limit)).fetchall()
        return {'rows':[dict(zip(('registry_id','facility','city','state','site_type','source_url'),r)) for r in rows]}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--database',type=Path,default=Path('runtime/epa_facility_candidates.sqlite'))
    p.add_argument('--apply',action='store_true')
    p.add_argument('--query')
    p.add_argument('--group-id')
    p.add_argument('--limit',type=int,default=30)
    p.add_argument('--output',type=Path)
    a=p.parse_args()
    if a.apply and (a.query or a.group_id):
        p.error('--apply cannot be combined with lookup')
    result = lookup(a.database,a.query,a.limit) if a.query else facilities(a.database,a.group_id,a.limit) if a.group_id else run(a.database,a.apply)
    value=json.dumps(result,ensure_ascii=False,indent=2)
    if a.output:
        a.output.parent.mkdir(parents=True,exist_ok=True)
        a.output.write_text(value+'\n',encoding='utf-8')
    print(value)

if __name__=='__main__':
    main()
