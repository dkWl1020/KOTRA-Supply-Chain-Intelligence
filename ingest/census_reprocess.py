"""Reprocess previously archived ACS5 API JSON using current region definitions.

Only verified-by-hash raw objects are read. Outputs are versioned, unverified
normalized raw objects; the production database is never modified.
"""
import argparse
import csv
import hashlib
import json
import re
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path
from urllib.parse import urlparse

from ingest.census_acs import STATES, VARIABLES, parse_response
from ingest.raw_import import ingest_file

PATTERN = re.compile(r"^acs5_(\d{4})_([A-Z]{2})\.json$")


def _digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def reprocess(*, root, dry_run=True):
    root = Path(root).resolve()
    manifest = root / 'runtime' / 'raw_imports.sqlite'
    if not manifest.is_file():
        return {'mode': 'dry-run' if dry_run else 'apply', 'status': 'no_data',
                'sources': 0, 'results': [], 'message': 'No archived Census ACS raw data to reprocess'}
    with closing(sqlite3.connect(manifest)) as db:
        rows = db.execute("""SELECT r.sha256, r.original_filename, r.stored_path,
                            r.first_source_url FROM raw_imports r
                            WHERE r.first_source_id='CENSUS-ACS5'
                            ORDER BY r.original_filename, r.sha256""").fetchall()
    results = []
    for digest, name, relative, url in rows:
        match = PATTERN.fullmatch(name)
        if not match or match.group(2) not in STATES:
            results.append({'sha256': digest, 'status': 'skipped', 'reason': 'unknown ACS file name'})
            continue
        year, state = int(match.group(1)), match.group(2)
        # Check source provenance, not merely a plausible file name.
        expected_prefix = f'/data/{year}/acs/acs5'
        parsed_url = urlparse(url or '')
        if parsed_url.scheme != 'https' or parsed_url.hostname != 'api.census.gov' or parsed_url.path != expected_prefix:
            results.append({'sha256': digest, 'status': 'skipped', 'reason': 'unexpected source URL'})
            continue
        path = (root / relative).resolve()
        objects = (root / 'data' / 'raw' / 'objects').resolve()
        if not path.is_relative_to(objects) or path.is_symlink() or not path.is_file() or _digest(path) != digest:
            raise ValueError(f'Raw provenance integrity failure: {digest}')
        records = parse_response(path.read_bytes(), state, year)
        if not records:
            results.append({'sha256': digest, 'status': 'skipped', 'reason': 'no matching counties'})
            continue
        outcome = {'sha256': digest, 'year': year, 'state': state,
                   'county_count': len(records), 'status': 'dry-run' if dry_run else 'processed'}
        if not dry_run:
            with tempfile.TemporaryDirectory() as temp:
                output = Path(temp) / f'acs5_{year}_{state}_counties_reclassified.csv'
                with output.open('w', encoding='utf-8', newline='') as f:
                    writer = csv.DictWriter(f, fieldnames=['year','county_fips','county_name','region_id',*VARIABLES])
                    writer.writeheader()
                    writer.writerows(records)
                stored = ingest_file(output, root=root, source_id='CENSUS-ACS5-RECLASSIFIED', source_url=url)
            outcome['normalized_sha256'] = stored['sha256']
            outcome['import_status'] = stored['status']
        results.append(outcome)
    return {'mode': 'dry-run' if dry_run else 'apply', 'sources': len(rows), 'results': results}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    p.add_argument('--apply', action='store_true', help='Store reclassified normalized objects')
    args = p.parse_args()
    print(json.dumps(reprocess(root=args.root, dry_run=not args.apply), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
