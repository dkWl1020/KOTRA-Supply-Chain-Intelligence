"""Conservative reuse of existing EPA coordinates for matching FRS registry IDs.

Never geocodes, infers ownership, or changes original EPA/FRS source tables.
"""
import argparse
import json
import math
import sqlite3
from collections import defaultdict
from contextlib import closing
from pathlib import Path

DDL = '''CREATE TABLE IF NOT EXISTS frs_coordinate_evidence (
 registry_id TEXT PRIMARY KEY, candidate_id TEXT NOT NULL,
 latitude REAL NOT NULL, longitude REAL NOT NULL,
 source_url TEXT NOT NULL, source_sha256 TEXT NOT NULL,
 method TEXT NOT NULL CHECK(method='exact_registry_id_existing_epa_coordinate')
)'''


def _valid(lat, lon):
    try:
        lat, lon = float(lat), float(lon)
        return math.isfinite(lat) and math.isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180 and not (lat == 0 and lon == 0)
    except (ValueError, TypeError):
        return False


def plan(database):
    path = Path(database).resolve()
    with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)) as db:
        rows = db.execute('''SELECT m.registry_id,e.candidate_id,e.latitude,e.longitude,e.source_url,e.source_sha256
            FROM epa_facility_metadata m JOIN epa_facility_candidates e ON e.candidate_id=m.candidate_id
            JOIN frs_facility_enrichment f ON f.registry_id=m.registry_id
            WHERE m.registry_id IS NOT NULL AND e.latitude IS NOT NULL AND e.longitude IS NOT NULL''').fetchall()
        current = {r[0]:(r[1],r[2]) for r in db.execute('SELECT registry_id,latitude,longitude FROM frs_facility_enrichment')}
        existing = set()
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='frs_coordinate_evidence'").fetchone():
            existing = {r[0] for r in db.execute('SELECT registry_id FROM frs_coordinate_evidence')}
    groups = defaultdict(list)
    invalid = 0
    for rid,cid,lat,lon,url,sha in rows:
        if not _valid(lat,lon) or not url or not sha:
            invalid += 1
            continue
        groups[rid].append((cid,float(lat),float(lon),url,sha))
    selected = []
    conflict = 0
    occupied = 0
    for rid, candidates in sorted(groups.items()):
        if rid in existing or any(v is not None for v in current[rid]):
            occupied += 1
            continue
        # Require identical coordinates for all candidates, to 6 decimal places.
        positions = {(round(r[1],6),round(r[2],6)) for r in candidates}
        if len(positions) != 1:
            conflict += 1
            continue
        cid,lat,lon,url,sha = sorted(candidates)[0]
        selected.append((rid,cid,lat,lon,url,sha,'exact_registry_id_existing_epa_coordinate'))
    report = {'candidate_coordinate_rows':len(rows),'registry_ids_with_valid_coordinates':len(groups),
              'eligible':len(selected),'conflicting_registry_ids':conflict,
              'already_populated_or_recorded':occupied,'invalid_coordinate_rows':invalid,
              'method':'exact_registry_id_existing_epa_coordinate',
              'note':'Existing EPA coordinates reused only on exact Registry ID matches; not independently geocoded or field-verified.'}
    return selected,report


def run(database, apply=False):
    selected, report = plan(database)
    report['mode'] = 'apply' if apply else 'dry_run'
    if apply:
        with closing(sqlite3.connect(Path(database).resolve(), timeout=30)) as db:
            with db:
                db.execute(DDL)
                for rid,cid,lat,lon,url,sha,method in selected:
                    cursor = db.execute('''UPDATE frs_facility_enrichment SET latitude=?,longitude=?
                        WHERE registry_id=? AND latitude IS NULL AND longitude IS NULL''',(lat,lon,rid))
                    if cursor.rowcount:
                        db.execute('''INSERT OR IGNORE INTO frs_coordinate_evidence
                            (registry_id,candidate_id,latitude,longitude,source_url,source_sha256,method)
                            VALUES (?,?,?,?,?,?,?)''',(rid,cid,lat,lon,url,sha,method))
                report['written_rows'] = db.execute('SELECT changes()').fetchone()[0] if False else len(selected)
    return report


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--db',default='runtime/epa_facility_candidates.sqlite')
    parser.add_argument('--out',required=True)
    parser.add_argument('--apply',action='store_true')
    args=parser.parse_args()
    result=run(args.db,args.apply)
    target=Path(args.out);target.parent.mkdir(parents=True,exist_ok=True)
    target.write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False))

if __name__=='__main__': main()
