"""Safely import archived BEA GDP and BLS QCEW state observations.

Only six complete-state research regions are eligible. Statewide California
archives are preserved but excluded from Northern California statistics.
Raw data remain unverified and never overwrite published statistics.
"""
import argparse
import csv
import hashlib
import io
import json
import re
import sqlite3
from contextlib import closing
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from ingest.economic_history import STATES

DDL = """CREATE TABLE IF NOT EXISTS economic_observations (
 source TEXT NOT NULL CHECK(source IN ('bea','bls')),
 year INTEGER NOT NULL,
 region_id TEXT NOT NULL,
 series_key TEXT NOT NULL,
 metric TEXT NOT NULL,
 value REAL,
 unit TEXT NOT NULL,
 raw_sha256 TEXT NOT NULL,
 source_url TEXT NOT NULL,
 verification_status TEXT NOT NULL DEFAULT 'unverified'
   CHECK(verification_status IN ('unverified','verified','rejected')),
 PRIMARY KEY(source,year,region_id,series_key,metric)
)"""
FILE_RE = re.compile(r'(bea|bls)_(\d{4})_([A-Z]{2})\.(json|csv)\Z')
VALID_STATES = {s for s in STATES if s != 'CA'}

def _digest(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()

def _number(value):
    if value is None or str(value).strip() in ('', '(NA)', '(D)', '(L)', 'NA', 'N', '-'):
        return None
    try:
        return float(str(value).replace(',', '').strip())
    except (TypeError, ValueError):
        return None

def _bea_rows(payload, year, state, digest, url):
    data = json.loads(payload)
    api = data.get('BEAAPI') if isinstance(data, dict) else None
    result = api.get('Results') if isinstance(api, dict) else None
    if not isinstance(result, dict) or result.get('Error') or not isinstance(result.get('Data'), list) or not result['Data']:
        raise ValueError('Invalid archived BEA response')
    output = []
    for row in result['Data']:
        if not isinstance(row, dict) or str(row.get('TimePeriod')) != str(year) or str(row.get('GeoFIPS', row.get('GeoFips', ''))).zfill(5) != STATES[state] + '000':
            raise ValueError('BEA archived year/geography mismatch')
        # CAGDP1 line 1 can be real GDP; preserve the source's declared unit.
        if str(row.get('LineCode', '1')) != '1':
            raise ValueError('Unexpected BEA LineCode')
        val = _number(row.get('DataValue'))
        from .bea_units import unit_from_metadata
        output.append(('bea', year, 'US-'+state, 'CAGDP1:1', 'gdp', val, unit_from_metadata(result,row), digest, url))
    if len(output) != 1:
        raise ValueError('BEA GDP expected exactly one state observation')
    return output

def _bls_rows(payload, year, state, digest, url):
    reader = csv.DictReader(io.StringIO(payload.decode('utf-8-sig')))
    required = {'area_fips','year','annual_avg_emplvl','industry_code','own_code','agglvl_code'}
    if not required.issubset(reader.fieldnames or []):
        raise ValueError('Missing BLS QCEW dimensions')
    output = []
    seen = set()
    for row in reader:
        if row['area_fips'] != STATES[state]+'000' or row['year'] != str(year):
            raise ValueError('BLS archived year/geography mismatch')
        # Preserve each ownership/industry/aggregation series independently;
        # never sum across these overlapping industry hierarchies.
        series = ':'.join((row['agglvl_code'],row['own_code'],row['industry_code']))
        if series in seen:
            raise ValueError('Duplicate BLS industry/ownership/aggregation key')
        seen.add(series)
        output.append(('bls', year, 'US-'+state, series, 'annual_avg_employment',
                       _number(row['annual_avg_emplvl']), 'jobs', digest, url))
        if 'annual_avg_wkly_wage' in row:
            output.append(('bls', year, 'US-'+state, series, 'annual_avg_weekly_wage',
                           _number(row['annual_avg_wkly_wage']), 'usd_per_week', digest, url))
    if not seen:
        raise ValueError('Empty BLS archive')
    return output

def archived_rows(root, year=None):
    root = Path(root).resolve()
    manifest = root/'runtime'/'raw_imports.sqlite'
    if not manifest.is_file():
        return [], {'skipped_california_archives': 0, 'archives': 0}
    with closing(sqlite3.connect(manifest)) as conn:
        entries = conn.execute("""SELECT sha256,original_filename,stored_path,first_source_id,first_source_url
          FROM raw_imports WHERE first_source_id IN ('BLS-QCEW','BEA-REGIONAL-GDP')
          ORDER BY original_filename,sha256""").fetchall()
    raw_dir = (root/'data'/'raw'/'objects').resolve()
    observations = {}
    ca_skipped = 0
    archives = 0
    for digest, filename, stored_path, source_id, url in entries:
        match = FILE_RE.fullmatch(filename)
        if not match:
            raise ValueError('Unexpected economic archive filename')
        source, yr, state, ext = match.groups()
        yr = int(yr)
        if year is not None and yr != year:
            continue
        if state not in STATES or (source == 'bea' and ext != 'json') or (source == 'bls' and ext != 'csv') or source_id != ('BEA-REGIONAL-GDP' if source == 'bea' else 'BLS-QCEW'):
            raise ValueError('Economic archive source mismatch')
        parsed = urlparse(url or '')
        expected_host = 'apps.bea.gov' if source == 'bea' else 'data.bls.gov'
        if parsed.scheme != 'https' or parsed.hostname != expected_host or 'userid' in {k.lower() for k in parse_qs(parsed.query)}:
            raise ValueError('Unsafe economic archive provenance URL')
        path = (root/stored_path).resolve()
        if not path.is_relative_to(raw_dir) or path.is_symlink() or not path.is_file() or _digest(path) != digest:
            raise ValueError('Economic archive SHA-256 mismatch')
        archives += 1
        if state == 'CA':
            ca_skipped += 1
            continue
        parsed_rows = (_bea_rows(path.read_bytes(),yr,state,digest,url) if source == 'bea'
                       else _bls_rows(path.read_bytes(),yr,state,digest,url))
        for row in parsed_rows:
            key = row[:5]
            if key in observations and observations[key] != row:
                raise ValueError('Conflicting archived economic observations')
            observations[key] = row
    return list(observations.values()), {'skipped_california_archives': ca_skipped, 'archives': archives}

def import_economic(*, root, db_path=None, apply=False, year=None):
    root = Path(root).resolve()
    rows, summary = archived_rows(root, year=year)
    outcome = {'mode':'apply' if apply else 'dry-run', 'records':len(rows), **summary,
               'status':'no_data' if not rows else 'ready'}
    if not apply or not rows:
        return outcome
    target = Path(db_path) if db_path else root/'runtime'/'kotra.sqlite'
    if not target.is_file():
        raise FileNotFoundError('Production SQLite database missing')
    with closing(sqlite3.connect(target,timeout=30)) as conn:
        try:
            conn.execute('BEGIN IMMEDIATE')
            conn.execute(DDL)
            conn.execute('CREATE INDEX IF NOT EXISTS idx_economic_region_year ON economic_observations(region_id,year,source)')
            for row in rows:
                old = conn.execute('''SELECT value,raw_sha256,verification_status FROM economic_observations
                    WHERE source=? AND year=? AND region_id=? AND series_key=? AND metric=?''',row[:5]).fetchone()
                if old and old[2] != 'unverified' and (old[0],old[1]) != (row[5],row[7]):
                    raise ValueError('Refusing to overwrite reviewed economic observation')
                conn.execute('''INSERT INTO economic_observations
                    (source,year,region_id,series_key,metric,value,unit,raw_sha256,source_url)
                    VALUES (?,?,?,?,?,?,?,?,?) ON CONFLICT(source,year,region_id,series_key,metric)
                    DO UPDATE SET value=excluded.value,unit=excluded.unit,raw_sha256=excluded.raw_sha256,
                    source_url=excluded.source_url
                    WHERE economic_observations.verification_status='unverified' ''',row)
            conn.commit()
        except Exception:
            conn.rollback()
            raise
    outcome['status']='imported'
    return outcome

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1])
    p.add_argument('--apply',action='store_true')
    p.add_argument('--year',type=int)
    args=p.parse_args()
    print(json.dumps(import_economic(root=args.root,apply=args.apply,year=args.year),indent=2))

if __name__=='__main__':
    main()
