"""Read-only EPA classification audit and optional derived SQLite classification table.

Never changes the source facility or metadata tables. A NAICS manufacturing
classification is not proof that the individual facility manufactures goods.
"""
import argparse
import json
import re
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path

DDL = '''CREATE TABLE IF NOT EXISTS epa_facility_classification (
 candidate_id TEXT PRIMARY KEY, naics_primary TEXT, naics_all TEXT NOT NULL,
 sector TEXT NOT NULL, classification_status TEXT NOT NULL,
 registry_id TEXT, duplicate_registry_count INTEGER NOT NULL,
 source_basis TEXT NOT NULL
)'''


def codes(raw):
    """Extract complete 2-6 digit NAICS tokens, never substring matches."""
    if not raw:
        return []
    found = []
    for token in re.split(r'[,;|\s]+', str(raw).strip()):
        token = token.strip()
        if re.fullmatch(r'\d{2,6}', token) and token not in found:
            found.append(token)
    return found


def classify(raw):
    values = codes(raw)
    if not values:
        return None, [], 'unknown', 'missing_or_invalid_naics'
    sectors = {'manufacturing' if 31 <= int(x[:2]) <= 33 else 'non_manufacturing' for x in values}
    if len(sectors) > 1:
        return values[0], values, 'mixed', 'multiple_sectors'
    sector = sectors.pop()
    return values[0], values, sector, 'classified'


def inspect(database):
    path = Path(database).resolve()
    if not path.is_file():
        raise FileNotFoundError(path)
    with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)) as db:
        db.row_factory = sqlite3.Row
        required = {'epa_facility_candidates', 'epa_facility_metadata'}
        existing = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not required <= existing:
            raise ValueError('Missing EPA candidate or metadata table')
        rows = [dict(r) for r in db.execute('''SELECT c.candidate_id,c.name,c.region_id,
                m.naics_codes,m.registry_id FROM epa_facility_candidates c
                LEFT JOIN epa_facility_metadata m ON c.candidate_id=m.candidate_id
                ORDER BY c.candidate_id''')]
    registry = Counter(str(r['registry_id']).strip() for r in rows if r['registry_id'] and str(r['registry_id']).strip())
    out = []
    stats = Counter()
    by_region = defaultdict(Counter)
    for row in rows:
        primary, all_codes, sector, status = classify(row['naics_codes'])
        rid = str(row['registry_id']).strip() if row['registry_id'] else None
        dup = registry[rid] if rid else 0
        stats[sector] += 1
        by_region[row['region_id']][sector] += 1
        if dup > 1:
            stats['registry_id_collision_rows'] += 1
        out.append((row['candidate_id'], primary, ','.join(all_codes), sector,
                    status, rid, dup, 'epa_facility_metadata.naics_codes'))
    return out, {'total':len(rows),'sectors':dict(stats),
                 'regions':{k:dict(v) for k,v in sorted(by_region.items())},
                 'registry_ids_shared_by_multiple_candidates':sum(v>1 for v in registry.values()),
                 'note':'NAICS classifies registration metadata, not proven site activity. No source records modified.'}


def run(database, apply=False):
    rows, report = inspect(database)
    report['mode'] = 'apply' if apply else 'dry-run'
    if apply:
        path = Path(database).resolve()
        with closing(sqlite3.connect(path)) as db:
            with db:
                db.execute(DDL)
                db.executemany('''INSERT INTO epa_facility_classification VALUES (?,?,?,?,?,?,?,?)
                    ON CONFLICT(candidate_id) DO UPDATE SET
                    naics_primary=excluded.naics_primary,naics_all=excluded.naics_all,
                    sector=excluded.sector,classification_status=excluded.classification_status,
                    registry_id=excluded.registry_id,
                    duplicate_registry_count=excluded.duplicate_registry_count,
                    source_basis=excluded.source_basis''', rows)
        report['status']='imported'
    else:
        report['status']='ready'
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database',type=Path,default=Path('runtime/epa_facility_candidates.sqlite'))
    parser.add_argument('--apply',action='store_true')
    parser.add_argument('--output',type=Path)
    args=parser.parse_args()
    result=run(args.database,args.apply)
    payload=json.dumps(result,ensure_ascii=False,indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True,exist_ok=True)
        args.output.write_text(payload+'\n',encoding='utf-8')
    print(payload)

if __name__=='__main__':
    main()
