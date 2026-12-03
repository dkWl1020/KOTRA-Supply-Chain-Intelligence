"""Build a non-authoritative, deduplicated company/facility reporting mart.

FRS reported relationships are evidence, not proof of current ownership.
The source tables remain untouched. Run --apply to atomically replace the mart.
"""
import argparse
import json
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path

DEFAULT_DB = Path('runtime/epa_facility_candidates.sqlite')
DDL = '''
CREATE TABLE IF NOT EXISTS company_facility_mart (
 company_id TEXT NOT NULL, group_id TEXT NOT NULL, registry_id TEXT NOT NULL,
 facility_name TEXT NOT NULL, street TEXT, city TEXT, county TEXT, state TEXT,
 postal TEXT, site_type TEXT, source_url TEXT, match_status TEXT NOT NULL,
 match_basis TEXT NOT NULL, relationship_rows INTEGER NOT NULL,
 reported_roles_json TEXT NOT NULL, program_systems_json TEXT NOT NULL,
 PRIMARY KEY(company_id,group_id,registry_id)
);
CREATE INDEX IF NOT EXISTS idx_cfm_company ON company_facility_mart(company_id);
CREATE INDEX IF NOT EXISTS idx_cfm_region ON company_facility_mart(state);
CREATE INDEX IF NOT EXISTS idx_cfm_registry ON company_facility_mart(registry_id);
'''
REQUIRED = {'curated_frs_match_candidates', 'frs_organization_links', 'frs_national_facility'}


def connect(database, readonly=True):
    path = Path(database).resolve()
    if not path.is_file():
        raise FileNotFoundError(str(path))
    return sqlite3.connect(path.as_uri() + ('?mode=ro' if readonly else '?mode=rw'), uri=True, timeout=30)


def check_schema(db):
    tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if not REQUIRED <= tables:
        raise ValueError('Missing prerequisite tables: ' + ', '.join(sorted(REQUIRED - tables)))


def _role(value):
    value = (value or '').strip().upper()
    if value == 'FORMER OWNER':
        return 'former_owner_reported'
    if value == 'OWNER/OPERATOR':
        return 'owner_operator_reported'
    if value in ('OPERATOR', 'OP'):
        return 'operator_reported'
    if value in ('OWNER', 'LAND OWNER'):
        return 'owner_reported'
    if 'PARENT' in value:
        return 'parent_reported'
    return 'other_reported'


def build(db):
    """Return deduplicated display rows; never alter original evidence."""
    check_schema(db)
    sql = '''SELECT m.company_id,m.group_id,m.match_status,m.match_basis,
        f.registry_id,f.primary_name,f.street,f.city,f.county,f.state,f.postal,
        f.site_type,f.detail_url,l.affiliation_type,l.program_system,l.row_hash
        FROM curated_frs_match_candidates m
        JOIN frs_organization_links l ON l.group_id=m.group_id
        JOIN frs_national_facility f ON f.registry_id=l.registry_id
        ORDER BY m.company_id,m.group_id,f.registry_id,l.row_hash'''
    grouped = {}
    for r in db.execute(sql):
        (cid,gid,status,basis,rid,name,street,city,county,state,postal,
         site_type,url,affiliation,program,row_hash) = r
        key = (cid,gid,rid)
        item = grouped.get(key)
        if item is None:
            item = {'company_id':cid,'group_id':gid,'registry_id':rid,
                    'facility_name':name,'street':street,'city':city,'county':county,
                    'state':state,'postal':postal,'site_type':site_type,
                    'source_url':url,'match_status':status,'match_basis':basis,
                    '_evidence':set(),'_roles':Counter(),'_programs':set()}
            grouped[key] = item
        # Deduplicate the same raw relationship by its immutable source hash.
        evidence_key = row_hash or (affiliation,program)
        if evidence_key in item['_evidence']:
            continue
        item['_evidence'].add(evidence_key)
        item['_roles'][_role(affiliation)] += 1
        if program:
            item['_programs'].add(program)
    result = []
    for item in grouped.values():
        count = len(item.pop('_evidence'))
        roles = dict(sorted(item.pop('_roles').items()))
        programs = sorted(item.pop('_programs'))
        result.append((*[item[k] for k in ('company_id','group_id','registry_id',
            'facility_name','street','city','county','state','postal','site_type',
            'source_url','match_status','match_basis')],count,
            json.dumps(roles,sort_keys=True),json.dumps(programs)))
    return result


def audit(database):
    with closing(connect(database)) as db:
        check_schema(db)
        matches = db.execute('SELECT COUNT(*),COUNT(DISTINCT company_id) FROM curated_frs_match_candidates').fetchone()
        rows = build(db)
        unique_facilities = len({r[2] for r in rows})
        return {'status':'ready','candidate_links':matches[0],
                'companies_with_candidates':matches[1],
                'company_group_facility_rows':len(rows),
                'distinct_registry_ids':unique_facilities,
                'reported_relationship_rows':sum(r[13] for r in rows),
                'regions':dict(sorted(Counter(r[7] for r in rows).items())),
                'note':'Counts describe FRS-reported candidate links, not verified current ownership.'}


def apply(database):
    # Build before writes; avoid partial replacement on failure.
    with closing(connect(database,readonly=False)) as db:
        rows = build(db)
        with db:
            db.executescript(DDL)
            db.execute('DELETE FROM company_facility_mart')
            db.executemany('INSERT INTO company_facility_mart VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',rows)
        return {'status':'imported','rows':len(rows),
                'distinct_registry_ids':len({r[2] for r in rows}),
                'note':'Mart is candidate-only; source tables were not modified.'}


def query(database, company_id, limit=100, offset=0):
    if not isinstance(limit,int) or isinstance(limit,bool) or not 1 <= limit <= 500:
        raise ValueError('limit must be 1..500')
    if not isinstance(offset,int) or isinstance(offset,bool) or offset < 0:
        raise ValueError('offset must be nonnegative')
    with closing(connect(database)) as db:
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if 'company_facility_mart' not in tables:
            raise ValueError('Run --apply before querying')
        total = db.execute('SELECT COUNT(*) FROM company_facility_mart WHERE company_id=?',(company_id,)).fetchone()[0]
        db.row_factory = sqlite3.Row
        rows = [dict(r) for r in db.execute('''SELECT * FROM company_facility_mart
            WHERE company_id=? ORDER BY state,city,facility_name,registry_id
            LIMIT ? OFFSET ?''',(company_id,limit,offset))]
        for row in rows:
            row['reported_roles'] = json.loads(row.pop('reported_roles_json'))
            row['program_systems'] = json.loads(row.pop('program_systems_json'))
        return {'company_id':company_id,'total':total,'limit':limit,'offset':offset,
                'rows':rows,'note':'Candidate affiliations; not verified legal ownership.'}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--database',type=Path,default=DEFAULT_DB)
    mode=p.add_mutually_exclusive_group(required=True)
    mode.add_argument('--audit',action='store_true')
    mode.add_argument('--apply',action='store_true')
    mode.add_argument('--company-id')
    p.add_argument('--limit',type=int,default=100)
    p.add_argument('--offset',type=int,default=0)
    p.add_argument('--output',type=Path)
    args=p.parse_args()
    result = audit(args.database) if args.audit else apply(args.database) if args.apply else query(args.database,args.company_id,args.limit,args.offset)
    content=json.dumps(result,ensure_ascii=False,indent=2)+'\n'
    if args.output:
        args.output.parent.mkdir(parents=True,exist_ok=True)
        args.output.write_text(content,encoding='utf-8')
        print('Report saved:',args.output)
    else:
        print(content,end='')

if __name__=='__main__':
    main()
