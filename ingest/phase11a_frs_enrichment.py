"""Rebuild evidence-based FRS facility enrichment for every imported registry ID.

Derived classifications are not proof of on-site manufacturing or ownership.
Source tables are never changed. Dry-run is read-only.
"""
import argparse
import json
import re
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path

DDL = '''CREATE TABLE IF NOT EXISTS frs_facility_enrichment (
 registry_id TEXT PRIMARY KEY, facility_name TEXT, street TEXT, city TEXT,
 county TEXT, state TEXT, postal TEXT, latitude REAL, longitude REAL,
 naics_json TEXT NOT NULL, sic_json TEXT NOT NULL,
 industry_status TEXT NOT NULL, address_status TEXT NOT NULL,
 organization_links INTEGER NOT NULL, reported_roles_json TEXT NOT NULL,
 source_archive_sha256 TEXT NOT NULL, classification_basis TEXT NOT NULL
)'''

def _codes(raw, key, pattern):
    try:
        payload = json.loads(raw)
    except (ValueError, TypeError):
        return None
    code = str(payload.get(key) or '').strip()
    return code if re.fullmatch(pattern, code) else None

def summarize(naics, street, city, state):
    if not naics:
        sector = 'unknown'
    elif all(31 <= int(c[:2]) <= 33 for c in naics):
        sector = 'manufacturing_naics'
    elif any(31 <= int(c[:2]) <= 33 for c in naics):
        sector = 'mixed_naics'
    else:
        sector = 'other_naics'
    address = 'complete' if street and city and state else 'partial' if any((street,city,state)) else 'missing'
    return sector, address

def inspect(database):
    path = Path(database).resolve()
    with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)) as db:
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        required = {'frs_national_facility','frs_national_related','frs_organization_links'}
        if not required <= tables:
            raise ValueError('Missing required FRS tables: '+', '.join(sorted(required-tables)))
        facilities = db.execute('''SELECT registry_id,primary_name,street,city,county,state,postal,source_archive_sha256
            FROM frs_national_facility ORDER BY registry_id''').fetchall()
        related = defaultdict(lambda: {'naics':set(),'sic':set()})
        for rid, kind, payload in db.execute("SELECT registry_id,kind,payload_json FROM frs_national_related WHERE kind IN ('naics','sic')"):
            key, pattern = ('NAICS_CODE',r'\d{2,6}') if kind=='naics' else ('SIC_CODE',r'\d{4}')
            code = _codes(payload,key,pattern)
            if code: related[rid][kind].add(code)
        org = defaultdict(lambda: {'count':0,'roles':set()})
        for rid,role in db.execute('SELECT registry_id,affiliation_type FROM frs_organization_links'):
            org[rid]['count'] += 1
            if role: org[rid]['roles'].add(role)
    stats = Counter()
    rows = []
    for rid,name,street,city,county,state,postal,sha in facilities:
        naics = sorted(related[rid]['naics'])
        sic = sorted(related[rid]['sic'])
        sector,addr = summarize(naics,street,city,state)
        stats[sector] += 1
        stats['address_'+addr] += 1
        if org[rid]['count']: stats['with_reported_organization_links'] += 1
        rows.append((rid,name,street,city,county,state,postal,None,None,
                     json.dumps(naics),json.dumps(sic),sector,addr,org[rid]['count'],
                     json.dumps(sorted(org[rid]['roles'])),sha,'frs_national_related.naics; frs_organization_links'))
    return rows, {'total_facilities':len(rows),'counts':dict(stats),
                  'note':'Derived NAICS classification is not verified on-site manufacturing. Reported affiliations do not establish ownership.'}

def run(database, apply=False):
    rows,report = inspect(database)
    report['mode'] = 'apply' if apply else 'dry_run'
    if apply:
        with closing(sqlite3.connect(Path(database).resolve())) as db:
            with db:
                db.execute(DDL)
                db.executemany('''INSERT INTO frs_facility_enrichment VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                    ON CONFLICT(registry_id) DO UPDATE SET
                    facility_name=excluded.facility_name,street=excluded.street,city=excluded.city,
                    county=excluded.county,state=excluded.state,postal=excluded.postal,
                    naics_json=excluded.naics_json,sic_json=excluded.sic_json,
                    industry_status=excluded.industry_status,address_status=excluded.address_status,
                    organization_links=excluded.organization_links,reported_roles_json=excluded.reported_roles_json,
                    source_archive_sha256=excluded.source_archive_sha256,
                    classification_basis=excluded.classification_basis''', rows)
        report['written_rows']=len(rows)
    return report

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--db',default='runtime/epa_facility_candidates.sqlite')
    p.add_argument('--apply',action='store_true')
    p.add_argument('--out',required=True)
    a=p.parse_args()
    result=run(a.db,a.apply)
    target=Path(a.out)
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'mode':result['mode'],'total_facilities':result['total_facilities'],'counts':result['counts'],'report':str(target)},ensure_ascii=False))

if __name__=='__main__': main()
