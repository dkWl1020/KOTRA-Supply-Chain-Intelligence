"""Evidence-only backfill from existing official FRS related rows.

Never asserts ownership, converts SIC into NAICS, or overwrites facility data.
"""
import argparse
import json
import re
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path

DDL = """CREATE TABLE IF NOT EXISTS frs_facility_evidence_backfill (
 registry_id TEXT PRIMARY KEY, sic_only_codes_json TEXT NOT NULL,
 raw_organization_names_json TEXT NOT NULL,
 raw_organization_roles_json TEXT NOT NULL,
 raw_organization_count INTEGER NOT NULL,
 evidence_status TEXT NOT NULL, source_archive_sha256 TEXT NOT NULL
)"""

def _json_object(value):
    try:
        obj = json.loads(value)
        return obj if isinstance(obj, dict) else {}
    except (ValueError, TypeError):
        return {}

def inspect(db_path):
    path = Path(db_path).resolve()
    if not path.is_file():
        raise FileNotFoundError(path)
    with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)) as db:
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        required = {'frs_national_facility', 'frs_national_related', 'frs_facility_enrichment', 'frs_organization_links'}
        if not required <= tables:
            raise ValueError('Missing tables: ' + ', '.join(sorted(required - tables)))
        facilities = db.execute("""SELECT f.registry_id, f.source_archive_sha256, e.industry_status,
            e.organization_links, e.address_status FROM frs_national_facility f
            JOIN frs_facility_enrichment e ON e.registry_id=f.registry_id ORDER BY f.registry_id""").fetchall()
        related = defaultdict(lambda: {'sic':set(), 'names':set(), 'roles':set(), 'org_rows':0})
        for rid, kind, payload in db.execute("SELECT registry_id,kind,payload_json FROM frs_national_related WHERE kind IN ('sic','organization')"):
            obj = _json_object(payload)
            if kind == 'sic':
                code = str(obj.get('SIC_CODE') or '').strip()
                if re.fullmatch(r'\d{4}', code): related[rid]['sic'].add(code)
            else:
                related[rid]['org_rows'] += 1
                name = str(obj.get('ORG_NAME') or '').strip()
                role = str(obj.get('AFFILIATION_TYPE') or '').strip()
                if name: related[rid]['names'].add(name)
                if role: related[rid]['roles'].add(role)
    stats = Counter(); rows=[]
    for rid, sha, industry, linked, address in facilities:
        raw = related[rid]
        sic_only = sorted(raw['sic']) if industry == 'unknown' else []
        names = sorted(raw['names']) if not linked else []
        roles = sorted(raw['roles']) if not linked else []
        raw_count = raw['org_rows'] if not linked else 0
        if industry == 'unknown': stats['unknown_industry'] += 1
        if sic_only: stats['unknown_with_sic_evidence'] += 1
        if not linked:
            stats['without_grouped_org_links'] += 1
            if raw_count: stats['without_links_but_raw_org_rows'] += 1
        if address != 'complete': stats['incomplete_address'] += 1
        if sic_only or raw_count:
            rows.append((rid, json.dumps(sic_only),json.dumps(names),json.dumps(roles),raw_count,
                         'evidence_only_not_verified',sha))
    return rows, {'total_facilities':len(facilities),'counts':dict(stats),
                  'evidence_rows':len(rows),
                  'note':'SIC is not converted to NAICS. Raw organization names are not ownership or verified group links. Original tables unchanged.'}

def run(db_path, apply=False):
    rows, result = inspect(db_path)
    result['mode'] = 'apply' if apply else 'dry_run'
    if apply:
        with closing(sqlite3.connect(Path(db_path).resolve())) as db:
            with db:
                db.execute(DDL)
                db.executemany("""INSERT INTO frs_facility_evidence_backfill VALUES (?,?,?,?,?,?,?)
                    ON CONFLICT(registry_id) DO UPDATE SET
                    sic_only_codes_json=excluded.sic_only_codes_json,
                    raw_organization_names_json=excluded.raw_organization_names_json,
                    raw_organization_roles_json=excluded.raw_organization_roles_json,
                    raw_organization_count=excluded.raw_organization_count,
                    evidence_status=excluded.evidence_status,
                    source_archive_sha256=excluded.source_archive_sha256""", rows)
        result['written_rows'] = len(rows)
    return result

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--db',required=True)
    p.add_argument('--apply',action='store_true')
    p.add_argument('--out',required=True)
    args=p.parse_args()
    result=run(args.db,args.apply)
    output=Path(args.out);output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False))

if __name__=='__main__': main()
