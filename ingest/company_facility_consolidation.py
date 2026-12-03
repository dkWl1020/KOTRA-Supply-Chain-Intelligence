"""Read-only company/facility consolidation, preserving every FRS relationship.

One displayed facility per Registry ID. Reported affiliations are evidence records,
not current ownership assertions. No inferred operating status.
"""
import argparse
import json
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path

from ingest.frs_entity_resolution import normalize_name

DB_DEFAULT = Path('runtime/epa_facility_candidates.sqlite')
ROLES = {
    'OWNER': 'owner_reported', 'LAND OWNER': 'owner_reported',
    'OPERATOR': 'operator_reported', 'OP': 'operator_reported',
    'OWNER/OPERATOR': 'owner_operator_reported',
    'FORMER OWNER': 'former_owner_reported',
    'PARENT COMPANY': 'parent_reported', 'PARENT CORPORATION': 'parent_reported',
    'JOINT PARENT COMPANY': 'parent_reported', 'PARENT OWNER': 'parent_reported',
    'PARENT COMPANY 1': 'parent_reported', 'PARENT COMPANY 2': 'parent_reported',
    'PART PARENT OWNER': 'parent_reported',
}


def connect(path):
    path = Path(path).resolve()
    if not path.is_file():
        raise FileNotFoundError(str(path))
    return sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)


def _require(db):
    tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    required = {'curated_frs_match_candidates', 'frs_organization_links',
                'frs_organization_name_groups', 'frs_national_facility'}
    if not required <= tables:
        raise ValueError('Missing prerequisite tables: ' + ', '.join(sorted(required - tables)))


def _rows(db, group_ids):
    if not group_ids:
        return []
    placeholders = ','.join('?' for _ in group_ids)
    return db.execute(f'''SELECT l.group_id,l.registry_id,l.row_hash,l.original_name,
        l.affiliation_type,l.program_system,f.primary_name,f.street,f.city,
        f.county,f.state,f.postal,f.site_type,f.detail_url
        FROM frs_organization_links l JOIN frs_national_facility f
        ON f.registry_id=l.registry_id WHERE l.group_id IN ({placeholders})
        ORDER BY f.state,f.city,f.primary_name,l.registry_id,l.row_hash''', group_ids).fetchall()


def consolidate(rows):
    """Aggregate relationship rows into distinct facilities without erasing evidence."""
    facilities = {}
    raw_count = 0
    for r in rows:
        (gid,rid,row_hash,org,affiliation,program,name,street,city,county,state,
         postal,site_type,url) = r
        raw_count += 1
        item = facilities.setdefault(rid, {
            'registry_id': rid, 'name': name, 'address': street,
            'city': city, 'county': county, 'state': state, 'postal': postal,
            'site_type': site_type, 'source_url': url,
            '_evidence': {}, '_groups': set()})
        item['_groups'].add(gid)
        # A repeated relationship from a source may be distinct by row hash;
        # preserve distinct evidence rows while merging display-level roles.
        key = (gid, row_hash)
        item['_evidence'][key] = {
            'group_id': gid, 'reported_organization': org,
            'affiliation_type': affiliation,
            'role': ROLES.get((affiliation or '').strip().upper(), 'other_reported'),
            'program_system': program, 'row_hash': row_hash}
    output = []
    for item in facilities.values():
        evidence = sorted(item.pop('_evidence').values(), key=lambda x:(x['role'],x['program_system'],x['row_hash']))
        groups = sorted(item.pop('_groups'))
        item['matched_group_ids'] = groups
        item['reported_roles'] = dict(sorted(Counter(e['role'] for e in evidence).items()))
        item['relationship_rows'] = len(evidence)
        item['relationships'] = evidence
        item['operating_status'] = None
        output.append(item)
    return {'distinct_facilities': len(output), 'relationship_rows': raw_count,
            'facilities': output,
            'note': 'Facility counts are distinct Registry IDs; affiliations do not establish current ownership or operation.'}


def company_profile(database, company_id, include_suggestions=False):
    with closing(connect(database)) as db:
        _require(db)
        matches = db.execute('''SELECT group_id,match_basis,match_status,curated_name,frs_name
            FROM curated_frs_match_candidates WHERE company_id=? ORDER BY group_id''', (company_id,)).fetchall()
        if not matches:
            return {'company_id': company_id, 'matched_groups': [],
                    'distinct_facilities': 0, 'relationship_rows': 0, 'facilities': [],
                    'note': 'No curated-to-FRS name candidates stored; this does not mean the company has no facilities.'}
        group_ids = [r[0] for r in matches]
        result = consolidate(_rows(db, group_ids))
        result['company_id'] = company_id
        result['matched_groups'] = [dict(zip(('group_id','match_basis','match_status','curated_name','frs_name'),r)) for r in matches]
        result['regions'] = dict(sorted(Counter(f['state'] for f in result['facilities']).items()))
        return result


def group_profile(database, group_id):
    if not group_id.startswith('FRS-NAME-'):
        raise ValueError('Invalid FRS group ID')
    with closing(connect(database)) as db:
        _require(db)
        row = db.execute('SELECT display_name FROM frs_organization_name_groups WHERE group_id=?',(group_id,)).fetchone()
        if row is None:
            raise ValueError('Unknown FRS group ID')
        result = consolidate(_rows(db,[group_id]))
        result.update({'group_id':group_id,'name':row[0]})
        return result


def audit(database):
    with closing(connect(database)) as db:
        _require(db)
        source = db.execute('SELECT COUNT(*) FROM frs_organization_links').fetchone()[0]
        orphans = db.execute('''SELECT COUNT(*) FROM frs_organization_links l
            LEFT JOIN frs_national_facility f ON f.registry_id=l.registry_id
            WHERE f.registry_id IS NULL''').fetchone()[0]
        candidates = db.execute('SELECT COUNT(*),COUNT(DISTINCT company_id) FROM curated_frs_match_candidates').fetchone()
        duplicated = db.execute('''SELECT COUNT(*) FROM (
            SELECT registry_id FROM frs_organization_links GROUP BY registry_id HAVING COUNT(*)>1)''').fetchone()[0]
        return {'status':'ok' if not orphans else 'issues_found',
                'source_relationship_rows':source,'orphan_relationship_rows':orphans,
                'curated_candidate_links':candidates[0], 'curated_companies_with_candidates':candidates[1],
                'facilities_with_multiple_relationship_rows':duplicated,
                'note':'Repeated source relationships are retained; display counts must use distinct Registry IDs.'}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--database',type=Path,default=DB_DEFAULT)
    mode=p.add_mutually_exclusive_group(required=True)
    mode.add_argument('--company-id')
    mode.add_argument('--group-id')
    mode.add_argument('--audit',action='store_true')
    p.add_argument('--output',type=Path)
    args=p.parse_args()
    result = audit(args.database) if args.audit else company_profile(args.database,args.company_id) if args.company_id else group_profile(args.database,args.group_id)
    content=json.dumps(result,ensure_ascii=False,indent=2)+'\n'
    if args.output:
        args.output.parent.mkdir(parents=True,exist_ok=True)
        args.output.write_text(content,encoding='utf-8')
        print('Report saved:',args.output)
    else:
        print(content,end='')

if __name__=='__main__':
    main()
