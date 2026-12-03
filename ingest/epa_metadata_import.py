"""Merge complete EPA collection metadata into a separate table, without replacing curated facts.

Use --input-dir on newly refreshed seven-region manufacturing CSVs. Dry-run is default.
"""
import argparse
import csv
import hashlib
import json
import re
import sqlite3
from contextlib import closing
from pathlib import Path
from ingest.epa_auto_validation_import import inputs, REGIONS

DDL = '''CREATE TABLE IF NOT EXISTS epa_facility_metadata (
 candidate_id TEXT PRIMARY KEY REFERENCES epa_facility_candidates(candidate_id),
 registry_id TEXT, county_fips TEXT, naics_codes TEXT, epa_object_id TEXT,
 address TEXT, source_sha256 TEXT NOT NULL, source_file TEXT NOT NULL
)'''


def prepare(directory):
    directory = Path(directory)
    rows = {}
    for path in inputs(directory):
        if not path.is_file():
            raise FileNotFoundError(path)
        if path.name != 'epa_ca_manufacturing_complete.csv':
            meta = json.loads(path.with_suffix('.json').read_text(encoding='utf-8'))
            if meta.get('truncated') is not False or meta.get('manufacturing_only') is not True:
                raise ValueError(f'Incomplete source: {path}')
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        with path.open(encoding='utf-8-sig', newline='') as stream:
            reader = csv.DictReader(stream)
            required = {'candidate_id','region_id','epa_registry_id','county_fips','naics_codes','epa_object_id','address'}
            if not required <= set(reader.fieldnames or []):
                raise ValueError(f'Metadata not collected; refresh source: {path}')
            for row in reader:
                if None in row or any(v is None for v in row.values()):
                    raise ValueError(f'Malformed row: {path}')
                cid = row['candidate_id']
                county = row['county_fips'].strip()
                if not re.fullmatch(r'EPA-[0-9a-f]{16}', cid) or row['region_id'] not in REGIONS:
                    raise ValueError(f'Invalid candidate: {cid}')
                if county and (not re.fullmatch(r'\d{5}', county) or
                               (row['region_id'] == 'US-CA-NORTH' and county[:2] != '06')):
                    raise ValueError(f'Invalid county FIPS: {cid}')
                value = (cid, row['epa_registry_id'].strip() or None, county or None,
                         row['naics_codes'].strip() or None, row['epa_object_id'].strip() or None,
                         row['address'].strip() or None, digest, path.name)
                if cid in rows and rows[cid][:6] != value[:6]:
                    raise ValueError(f'Conflicting EPA candidate: {cid}')
                rows[cid] = value
    return rows


def run(directory, database, apply=False):
    records = prepare(directory)
    database = Path(database)
    if not database.is_file():
        raise FileNotFoundError(database)
    with closing(sqlite3.connect(database.resolve().as_uri() + '?mode=ro', uri=True)) as db:
        existing = {r[0] for r in db.execute('SELECT candidate_id FROM epa_facility_candidates')}
    unknown = set(records) - existing
    if unknown:
        raise ValueError(f'{len(unknown)} candidate IDs absent from base EPA DB; do not guess matches')
    result = {'mode': 'apply' if apply else 'dry-run', 'candidates': len(records),
              'with_address': sum(bool(r[5]) for r in records.values()),
              'with_naics': sum(bool(r[3]) for r in records.values()),
              'with_registry_id': sum(bool(r[1]) for r in records.values()),
              'status': 'ready'}
    if apply:
        with closing(sqlite3.connect(database)) as db:
            with db:
                db.execute(DDL)
                db.executemany('''INSERT INTO epa_facility_metadata VALUES (?,?,?,?,?,?,?,?)
                    ON CONFLICT(candidate_id) DO UPDATE SET
                    registry_id=excluded.registry_id,county_fips=excluded.county_fips,
                    naics_codes=excluded.naics_codes,epa_object_id=excluded.epa_object_id,
                    address=excluded.address,source_sha256=excluded.source_sha256,
                    source_file=excluded.source_file''', records.values())
        result['status'] = 'imported'
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input-dir', type=Path, default=Path('runtime/epa_enriched'))
    parser.add_argument('--database', type=Path, default=Path('runtime/epa_facility_candidates.sqlite'))
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    print(json.dumps(run(args.input_dir,args.database,args.apply),ensure_ascii=False,indent=2))

if __name__ == '__main__':
    main()
