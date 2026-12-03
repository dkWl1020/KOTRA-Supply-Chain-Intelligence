"""Read-only FRS organization gap audit; optionally persist evidence-only candidates.

Never modifies existing FRS organization links or asserts legal ownership.
"""
import argparse
import json
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path
from ingest.frs_entity_resolution import normalize_name

DDL = '''CREATE TABLE IF NOT EXISTS frs_relationship_review_candidates (
 registry_id TEXT NOT NULL, row_hash TEXT NOT NULL, group_id TEXT NOT NULL,
 original_name TEXT NOT NULL, affiliation_type TEXT NOT NULL,
 program_system TEXT NOT NULL, source_archive_sha256 TEXT NOT NULL,
 review_status TEXT NOT NULL DEFAULT 'pending',
 PRIMARY KEY(registry_id,row_hash,group_id))'''


def run(database, apply=False):
    path = Path(database).resolve()
    if not path.is_file():
        raise FileNotFoundError(path)
    with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)) as db:
        required = {'frs_national_facility','frs_national_related',
                    'frs_organization_links','frs_organization_name_groups'}
        existing = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not required <= existing:
            raise ValueError('Missing FRS source or organization group tables')
        groups = {}
        ambiguous = set()
        for gid, norm in db.execute('SELECT group_id,normalized_name FROM frs_organization_name_groups'):
            if norm in groups and groups[norm] != gid:
                ambiguous.add(norm)
            groups[norm] = gid
        missing = [r[0] for r in db.execute('''SELECT f.registry_id FROM frs_national_facility f
            WHERE NOT EXISTS (SELECT 1 FROM frs_organization_links l WHERE l.registry_id=f.registry_id)
            ORDER BY f.registry_id''')]
        stats = Counter()
        candidates = []
        for rid in missing:
            rows = db.execute('''SELECT row_hash,payload_json,source_archive_sha256
                FROM frs_national_related WHERE registry_id=? AND kind='organization' ORDER BY row_hash''',(rid,)).fetchall()
            if not rows:
                stats['without_raw_organization'] += 1
                continue
            stats['with_raw_organization'] += 1
            for rowhash, raw, digest in rows:
                obj = json.loads(raw)
                name = str(obj.get('ORG_NAME') or '').strip()
                norm = normalize_name(name)
                if not norm:
                    stats['empty_name_rows'] += 1
                elif norm in ambiguous:
                    stats['ambiguous_group_rows'] += 1
                elif norm not in groups:
                    stats['no_exact_group_rows'] += 1
                else:
                    candidates.append((rid,rowhash,groups[norm],name,
                        str(obj.get('AFFILIATION_TYPE') or ''),
                        str(obj.get('PGM_SYS_ACRNM') or ''),digest))
        report = {'mode':'apply' if apply else 'dry_run','unlinked_facilities':len(missing),
                  'with_raw_organization':stats['with_raw_organization'],
                  'without_raw_organization':stats['without_raw_organization'],
                  'candidate_rows':len(candidates),
                  'candidate_facilities':len({r[0] for r in candidates}),
                  'unmatched_name_rows':stats['no_exact_group_rows'],
                  'empty_name_rows':stats['empty_name_rows'],
                  'ambiguous_group_rows':stats['ambiguous_group_rows'],
                  'approved':0,'ownership_confirmed':False,
                  'note':'Exact normalized name groups are review candidates only; existing links unchanged.'}
    if apply:
        with closing(sqlite3.connect(path)) as db:
            with db:
                db.execute(DDL)
                db.executemany('''INSERT OR IGNORE INTO frs_relationship_review_candidates
                    (registry_id,row_hash,group_id,original_name,affiliation_type,program_system,source_archive_sha256)
                    VALUES (?,?,?,?,?,?,?)''',candidates)
                report['stored_total'] = db.execute('SELECT COUNT(*) FROM frs_relationship_review_candidates').fetchone()[0]
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db',default='runtime/epa_facility_candidates.sqlite')
    parser.add_argument('--apply',action='store_true')
    parser.add_argument('--out')
    args = parser.parse_args()
    result = run(args.db,args.apply)
    data = json.dumps(result,ensure_ascii=False,indent=2)
    if args.out:
        p=Path(args.out)
        p.parent.mkdir(parents=True,exist_ok=True)
        p.write_text(data+'\n',encoding='utf-8')
    print(data)

if __name__ == '__main__':
    main()
