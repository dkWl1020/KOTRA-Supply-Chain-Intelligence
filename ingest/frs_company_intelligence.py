"""Read-only company/facility intelligence over imported EPA FRS tables.

Groups are name-based candidates, not legal entities, owners, or operators.
Run: python -m ingest.frs_company_intelligence --audit
Run: python -m ingest.frs_company_intelligence --query Micron
Run: python -m ingest.frs_company_intelligence --registry-id 110071279247
"""
import argparse
import json
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path

REQUIRED = {'frs_national_facility','frs_national_related',
            'frs_organization_name_groups','frs_organization_links'}


def connect(database):
    path = Path(database).resolve()
    if not path.is_file():
        raise FileNotFoundError(str(path))
    return sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)


def check(db):
    found = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    missing = REQUIRED - found
    if missing:
        raise ValueError('Missing prerequisite tables: ' + ', '.join(sorted(missing)))


def _limit(value):
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 200:
        raise ValueError('limit must be 1..200')


def search(database, query='', state=None, limit=30, offset=0, min_facilities=1):
    _limit(limit)
    if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0:
        raise ValueError('offset must be nonnegative')
    if isinstance(min_facilities, bool) or not isinstance(min_facilities,int) or min_facilities < 1:
        raise ValueError('min_facilities must be positive')
    if state and (len(state)!=2 or not state.isalpha()):
        raise ValueError('state must be two letters')
    term = ' '.join(query.upper().split())
    params = ['%' + term + '%', min_facilities]
    state_clause = ''
    if state:
        state_clause = ' AND EXISTS (SELECT 1 FROM frs_organization_links x JOIN frs_national_facility f ON f.registry_id=x.registry_id WHERE x.group_id=g.group_id AND f.state=?)'
        params.append(state.upper())
    where = ' WHERE UPPER(g.display_name) LIKE ? AND g.distinct_facilities >= ?' + state_clause
    with closing(connect(database)) as db:
        check(db)
        total = db.execute('SELECT COUNT(*) FROM frs_organization_name_groups g' + where, params).fetchone()[0]
        rows = db.execute('''SELECT g.group_id,g.display_name,g.distinct_facilities,g.source_rows
            FROM frs_organization_name_groups g''' + where + ''' ORDER BY
            CASE WHEN UPPER(g.display_name)=? THEN 0 WHEN UPPER(g.display_name) LIKE ? THEN 1 ELSE 2 END,
            g.distinct_facilities DESC,g.display_name,g.group_id LIMIT ? OFFSET ?''',
            params + [term,term+'%',limit,offset]).fetchall()
    return {'total':total,'rows':[dict(zip(('group_id','name','facilities','source_rows'),r)) for r in rows],
            'limit':limit,'offset':offset,'note':'Name groups are not verified legal entities.'}


def group(database, group_id, limit=100):
    _limit(limit)
    if not group_id.startswith('FRS-NAME-'):
        raise ValueError('Invalid group_id')
    with closing(connect(database)) as db:
        check(db)
        header = db.execute('SELECT display_name,distinct_facilities,source_rows FROM frs_organization_name_groups WHERE group_id=?',(group_id,)).fetchone()
        if not header:
            raise ValueError('Unknown group_id')
        rows = db.execute('''SELECT f.registry_id,f.primary_name,f.street,f.city,f.county,f.state,f.postal,f.site_type,f.detail_url,
            GROUP_CONCAT(DISTINCT NULLIF(l.affiliation_type,''))
            FROM frs_organization_links l JOIN frs_national_facility f ON f.registry_id=l.registry_id
            WHERE l.group_id=? GROUP BY f.registry_id ORDER BY f.state,f.primary_name,f.registry_id LIMIT ?''',(group_id,limit)).fetchall()
        keys=('registry_id','facility','street','city','county','state','postal','site_type','source_url','affiliation_types')
        return {'group_id':group_id,'name':header[0],'total_facilities':header[1],
                'source_rows':header[2],'rows':[dict(zip(keys,r)) for r in rows],
                'note':'Affiliations are reported by FRS, not independently confirmed ownership.'}


def facility(database, registry_id, related_limit=50):
    _limit(related_limit)
    with closing(connect(database)) as db:
        check(db)
        db.row_factory=sqlite3.Row
        record=db.execute('SELECT * FROM frs_national_facility WHERE registry_id=?',(registry_id,)).fetchone()
        if record is None:
            raise ValueError('Unknown registry_id')
        links=db.execute('''SELECT DISTINCT g.group_id,g.display_name,l.affiliation_type,l.program_system
            FROM frs_organization_links l JOIN frs_organization_name_groups g ON g.group_id=l.group_id
            WHERE l.registry_id=? ORDER BY g.display_name,l.affiliation_type LIMIT ?''',(registry_id,related_limit)).fetchall()
        codes={}
        for kind,field in [('naics','NAICS_CODE'),('sic','SIC_CODE'),('program','PGM_SYS_ACRNM'),('interest','INTEREST_TYPE')]:
            items=[]
            for (payload,) in db.execute('SELECT payload_json FROM frs_national_related WHERE registry_id=? AND kind=? ORDER BY row_hash LIMIT ?', (registry_id,kind,related_limit)):
                value=json.loads(payload).get(field)
                if value and value not in items:
                    items.append(value)
            codes[kind]=items
        return {'facility':dict(record),'organizations':[dict(r) for r in links],
                'registrations':codes,'note':'FRS organizations are associations; do not infer legal ownership.'}


def audit(database):
    with closing(connect(database)) as db:
        check(db)
        counts={key:db.execute('SELECT COUNT(*) FROM '+table).fetchone()[0] for key,table in
                [('facilities','frs_national_facility'),('name_groups','frs_organization_name_groups'),('organization_links','frs_organization_links')]}
        counts['with_address']=db.execute("SELECT COUNT(*) FROM frs_national_facility WHERE TRIM(COALESCE(street,''))<>''").fetchone()[0]
        counts['orphan_links']=db.execute('''SELECT COUNT(*) FROM frs_organization_links l
            LEFT JOIN frs_national_facility f ON f.registry_id=l.registry_id
            LEFT JOIN frs_organization_name_groups g ON g.group_id=l.group_id
            WHERE f.registry_id IS NULL OR g.group_id IS NULL''').fetchone()[0]
        counts['multi_facility_groups']=db.execute('SELECT COUNT(*) FROM frs_organization_name_groups WHERE distinct_facilities>1').fetchone()[0]
        counts['affiliation_types']={k or '(blank)':v for k,v in db.execute('SELECT affiliation_type,COUNT(*) FROM frs_organization_links GROUP BY affiliation_type')}
        return {'status':'ok' if counts['orphan_links']==0 else 'issues_found',**counts,
                'note':'Affiliation counts are source records, not distinct legal companies.'}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--database',type=Path,default=Path('runtime/epa_facility_candidates.sqlite'))
    mode=p.add_mutually_exclusive_group(required=True)
    mode.add_argument('--audit',action='store_true')
    mode.add_argument('--query')
    mode.add_argument('--group-id')
    mode.add_argument('--registry-id')
    p.add_argument('--state')
    p.add_argument('--limit',type=int,default=30)
    p.add_argument('--offset',type=int,default=0)
    p.add_argument('--min-facilities',type=int,default=1)
    p.add_argument('--output',type=Path)
    a=p.parse_args()
    result=(audit(a.database) if a.audit else
            search(a.database,a.query,a.state,a.limit,a.offset,a.min_facilities) if a.query is not None else
            group(a.database,a.group_id,a.limit) if a.group_id else facility(a.database,a.registry_id,a.limit))
    rendered=json.dumps(result,ensure_ascii=False,indent=2)
    if a.output:
        a.output.parent.mkdir(parents=True,exist_ok=True)
        a.output.write_text(rendered+'\n',encoding='utf-8')
    print(rendered)

if __name__=='__main__':
    main()
