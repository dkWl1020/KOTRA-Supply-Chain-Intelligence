"""Stage EPA candidate facilities in a separate SQLite database (never curated CSVs).

A schema-valid EPA listing is NOT a confirmed operating manufacturing facility.
Usage: python -m ingest.epa_auto_validation_import [--apply]
"""
import argparse
import csv
import hashlib
import json
import math
import re
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path
from urllib.parse import urlsplit

STATES = ('wa', 'or', 'id', 'wy', 'mt', 'ak')
REGIONS = {'US-' + x.upper() for x in STATES} | {'US-CA-NORTH'}
REQUIRED = {'candidate_id', 'record_type', 'name', 'region_id', 'source_url', 'source_title', 'source_publisher', 'evidence_excerpt'}
DDL = '''CREATE TABLE IF NOT EXISTS epa_facility_candidates (
 candidate_id TEXT PRIMARY KEY, name TEXT NOT NULL, region_id TEXT NOT NULL,
 source_url TEXT NOT NULL, source_title TEXT NOT NULL, source_publisher TEXT NOT NULL,
 evidence_excerpt TEXT NOT NULL, latitude REAL, longitude REAL,
 address TEXT, source_file TEXT NOT NULL, source_sha256 TEXT NOT NULL,
 status TEXT NOT NULL CHECK(status IN ('auto_validated','needs_review')),
 manufacturing_confirmed INTEGER NOT NULL DEFAULT 0 CHECK(manufacturing_confirmed=0)
)'''


def inputs(directory):
    directory = Path(directory)
    paths = [directory / f'epa_{s}_manufacturing.csv' for s in STATES]
    paths.append(directory / 'epa_ca_manufacturing_complete.csv')
    return paths


def _url(value):
    try:
        p = urlsplit(value)
        return p.scheme == 'https' and bool(p.hostname) and p.hostname.lower().endswith('.epa.gov')
    except ValueError:
        return False


def _normalize(row, source_file, sha):
    name = row['name'].strip()
    region = row['region_id'].strip()
    kind = row['record_type'].strip().lower()
    cid = row['candidate_id'].strip()
    errors = []
    if kind not in ('facility', 'facilities'):
        errors.append('record_type')
    if not cid.startswith('EPA-') or not re.fullmatch(r'EPA-[a-f0-9]{16}', cid):
        errors.append('candidate_id')
    if not name:
        errors.append('name')
    if region not in REGIONS:
        errors.append('region')
    if not _url(row['source_url'].strip()):
        errors.append('source_url')
    for field in ('source_title', 'source_publisher', 'evidence_excerpt'):
        if not row[field].strip():
            errors.append(field)
    lat = row.get('latitude', '').strip()
    lon = row.get('longitude', '').strip()
    coords = (None, None)
    if lat or lon:
        try:
            a, b = float(lat), float(lon)
            if not (math.isfinite(a) and math.isfinite(b) and -90 <= a <= 90 and -180 <= b <= 180):
                raise ValueError
            coords = (a, b)
        except (ValueError, TypeError):
            errors.append('coordinates')
    if errors:
        return None, errors
    return (cid, name, region, row['source_url'].strip(), row['source_title'].strip(),
            row['source_publisher'].strip(), row['evidence_excerpt'].strip(),
            *coords, row.get('address', '').strip(), str(source_file), sha,
            'auto_validated', 0), []


def prepare(directory):
    directory = Path(directory)
    prepared, rejected, source_counts = {}, Counter(), {}
    for path in inputs(directory):
        if not path.is_file():
            raise FileNotFoundError(f'Missing required complete source: {path}')
        # Batch metadata must explicitly confirm that state collection was not truncated.
        if path.name != 'epa_ca_manufacturing_complete.csv':
            meta_path = path.with_suffix('.json')
            if not meta_path.is_file():
                raise ValueError(f'Missing collection metadata: {meta_path}')
            meta = json.loads(meta_path.read_text(encoding='utf-8'))
            if meta.get('truncated') is not False or meta.get('manufacturing_only') is not True:
                raise ValueError(f'Incomplete or non-manufacturing collection: {path}')
        sha = hashlib.sha256(path.read_bytes()).hexdigest()
        count = 0
        with path.open(encoding='utf-8-sig', newline='') as stream:
            reader = csv.DictReader(stream)
            headers = reader.fieldnames or []
            if len(headers) != len(set(headers)) or not REQUIRED <= set(headers):
                raise ValueError(f'Invalid columns: {path}')
            for row in reader:
                if None in row or any(v is None for v in row.values()):
                    rejected['malformed_csv'] += 1
                    continue
                count += 1
                record, issues = _normalize(row, path, sha)
                if issues:
                    for issue in issues:
                        rejected[issue] += 1
                    continue
                cid = record[0]
                if cid in prepared:
                    if prepared[cid][:10] != record[:10]:
                        rejected['conflicting_candidate_id'] += 1
                    else:
                        rejected['duplicate_candidate_id'] += 1
                    continue
                prepared[cid] = record
        source_counts[path.name] = count
    return prepared, rejected, source_counts


def run(directory, database, apply=False):
    records, rejected, sources = prepare(directory)
    result = {'mode': 'apply' if apply else 'dry-run', 'input_rows': sum(sources.values()),
              'valid_unique_candidates': len(records), 'issues': dict(rejected),
              'source_rows': sources, 'manufacturing_confirmed': 0,
              'note': 'EPA registration and schema validation do not confirm manufacturing activity.'}
    if not apply:
        return result
    database = Path(database).resolve()
    database.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(database)) as db:
        with db:
            db.execute(DDL)
            db.execute('CREATE INDEX IF NOT EXISTS idx_epa_facility_region ON epa_facility_candidates(region_id)')
            before = db.execute('SELECT COUNT(*) FROM epa_facility_candidates').fetchone()[0]
            db.executemany('''INSERT OR IGNORE INTO epa_facility_candidates
                (candidate_id,name,region_id,source_url,source_title,source_publisher,
                 evidence_excerpt,latitude,longitude,address,source_file,source_sha256,
                 status,manufacturing_confirmed) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)''', records.values())
            after = db.execute('SELECT COUNT(*) FROM epa_facility_candidates').fetchone()[0]
    result.update(inserted=after-before, already_present=len(records)-(after-before), status='imported')
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--input-dir', type=Path, default=Path('runtime/epa_candidates'))
    p.add_argument('--database', type=Path, default=Path('runtime/epa_facility_candidates.sqlite'))
    p.add_argument('--apply', action='store_true')
    args = p.parse_args()
    print(json.dumps(run(args.input_dir, args.database, args.apply), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
