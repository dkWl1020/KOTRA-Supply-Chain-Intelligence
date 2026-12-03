"""Collect and import Northern California county economic observations.

BLS QCEW county annual CSV and BEA Regional CAGDP1 line 1 are separate
series. No statewide California values are treated as Northern California.
"""
import argparse
import csv
import hashlib
import io
import json
import re
import sqlite3
import tempfile
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode, urlparse, parse_qs
from urllib.request import Request, urlopen

from ingest.census_acs import NORTH_CA
from ingest.economic_history import _bea_key, _download
from ingest.raw_import import ingest_file
from ingest.economic_db import _number

DDL = """CREATE TABLE IF NOT EXISTS economic_county_observations (
 source TEXT NOT NULL CHECK(source IN ('bea','bls')),
 year INTEGER NOT NULL,
 region_id TEXT NOT NULL CHECK(region_id='US-CA-NORTH'),
 county_fips TEXT NOT NULL,
 series_key TEXT NOT NULL,
 metric TEXT NOT NULL,
 value REAL,
 unit TEXT NOT NULL,
 raw_sha256 TEXT NOT NULL,
 source_url TEXT NOT NULL,
 verification_status TEXT NOT NULL DEFAULT 'unverified',
 PRIMARY KEY(source,year,county_fips,series_key,metric)
)"""
FILE_RE = re.compile(r'(bea|bls)_county_(\d{4})_(06\d{3})\.(json|csv)\Z')


def _count_rows(payload, source, year, county):
    fips = '06' + county
    if source == 'bea':
        obj = json.loads(payload)
        result = obj.get('BEAAPI', {}).get('Results', {})
        if not isinstance(result, dict) or result.get('Error') or not isinstance(result.get('Data'), list):
            raise ValueError('Invalid BEA county response')
        rows = result['Data']
        if len(rows) != 1:
            raise ValueError('Expected one BEA county GDP row')
        row = rows[0]
        if (str(row.get('GeoFIPS', row.get('GeoFips', ''))).zfill(5) != fips
                or str(row.get('TimePeriod')) != str(year)
                or str(row.get('LineCode', '1')) != '1'):
            raise ValueError('BEA county year/geography/series mismatch')
        from .bea_units import unit_from_metadata
        return [('bea', year, 'US-CA-NORTH', fips, 'CAGDP1:1', 'gdp',
                 _number(row.get('DataValue')), unit_from_metadata(result,row))]
    reader = csv.DictReader(io.StringIO(payload.decode('utf-8-sig')))
    required = {'area_fips','year','industry_code','own_code','agglvl_code',
                'annual_avg_emplvl','annual_avg_wkly_wage'}
    if not required.issubset(reader.fieldnames or []):
        raise ValueError('Missing BLS county dimensions')
    output, seen = [], set()
    for row in reader:
        if row['area_fips'] != fips or row['year'] != str(year):
            raise ValueError('BLS county year/geography mismatch')
        series = ':'.join((row['agglvl_code'],row['own_code'],row['industry_code']))
        if series in seen:
            raise ValueError('Duplicate BLS county series')
        seen.add(series)
        output.append(('bls',year,'US-CA-NORTH',fips,series,'annual_avg_employment',
                       _number(row['annual_avg_emplvl']),'jobs'))
        output.append(('bls',year,'US-CA-NORTH',fips,series,'annual_avg_weekly_wage',
                       _number(row['annual_avg_wkly_wage']),'usd_per_week'))
    if not seen:
        raise ValueError('Empty BLS county data')
    return output


def collect(*, root, source, year, counties=None, opener=urlopen):
    root = Path(root).resolve()
    if source not in ('bea','bls') or not isinstance(year,int) or not 1990 <= year <= datetime.now(timezone.utc).year:
        raise ValueError('Invalid source or year')
    counties = sorted(NORTH_CA) if counties is None else list(counties)
    if not counties or len(set(counties)) != len(counties) or any(c not in NORTH_CA for c in counties):
        raise ValueError('Invalid Northern California county selection')
    key = _bea_key(root) if source == 'bea' else None
    results = []
    for county in counties:
        fips = '06' + county
        if source == 'bea':
            base = 'https://apps.bea.gov/api/data/'
            params = {'method':'GetData','datasetname':'Regional','TableName':'CAGDP1',
                      'LineCode':'1','GeoFIPS':fips,'Year':str(year),'ResultFormat':'JSON'}
            url = base + '?' + urlencode(params)
            request = Request(base+'?'+urlencode({**params,'UserID':key}),
                              headers={'User-Agent':'KOTRA-research/1.0'})
        else:
            url = f'https://data.bls.gov/cew/data/api/{year}/a/area/{fips}.csv'
            request = Request(url,headers={'User-Agent':'KOTRA-research/1.0'})
        payload = _download(request,opener)
        rows = _count_rows(payload,source,year,county)
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/f'{source}_county_{year}_{fips}.{ "json" if source == "bea" else "csv"}'
            path.write_bytes(payload)
            saved = ingest_file(path,root=root,source_id='BEA-REGIONAL-GDP-COUNTY' if source=='bea' else 'BLS-QCEW-COUNTY',
                                source_url=url,collected_at=datetime.now(timezone.utc).isoformat())
        results.append({'source':source,'year':year,'county_fips':fips,'rows':len(rows),'status':saved['status']})
    return results


def archived_rows(root, year=None):
    root = Path(root).resolve()
    manifest = root/'runtime'/'raw_imports.sqlite'
    if not manifest.exists():
        return [], 0
    with closing(sqlite3.connect(manifest)) as conn:
        entries = conn.execute("""SELECT sha256,original_filename,stored_path,first_source_id,first_source_url
            FROM raw_imports WHERE first_source_id IN ('BEA-REGIONAL-GDP-COUNTY','BLS-QCEW-COUNTY')""").fetchall()
    observations = {}
    count = 0
    raw_dir = (root/'data'/'raw'/'objects').resolve()
    for digest, filename, stored, source_id, url in entries:
        match = FILE_RE.fullmatch(filename)
        if not match:
            raise ValueError('Invalid county archive filename')
        source, yr, fips, ext = match.groups()
        yr = int(yr)
        if year is not None and yr != year:
            continue
        if (fips[2:] not in NORTH_CA or ext != ('json' if source=='bea' else 'csv')
            or source_id != ('BEA-REGIONAL-GDP-COUNTY' if source=='bea' else 'BLS-QCEW-COUNTY')):
            raise ValueError('County archive metadata mismatch')
        parsed = urlparse(url or '')
        if (parsed.scheme != 'https' or parsed.hostname != ('apps.bea.gov' if source=='bea' else 'data.bls.gov')
            or 'userid' in {k.lower() for k in parse_qs(parsed.query)}):
            raise ValueError('Unsafe county archive provenance')
        path = (root/stored).resolve()
        if not path.is_relative_to(raw_dir) or path.is_symlink() or not path.is_file():
            raise ValueError('Invalid county archive path')
        payload = path.read_bytes()
        if hashlib.sha256(payload).hexdigest() != digest:
            raise ValueError('County archive checksum mismatch')
        count += 1
        for record in _count_rows(payload,source,yr,fips[2:]):
            row = (*record,digest,url)
            if row[:6] in observations and observations[row[:6]] != row:
                raise ValueError('Conflicting county archives')
            observations[row[:6]] = row
    return list(observations.values()), count


def import_counties(*, root, apply=False, year=None, db_path=None):
    root = Path(root).resolve()
    rows, archives = archived_rows(root,year)
    result = {'mode':'apply' if apply else 'dry-run','records':len(rows),'archives':archives,
              'status':'ready' if rows else 'no_data'}
    if not apply or not rows:
        return result
    target = Path(db_path) if db_path else root/'runtime'/'kotra.sqlite'
    if not target.is_file():
        raise FileNotFoundError('Production database missing')
    with closing(sqlite3.connect(target,timeout=30)) as conn:
        try:
            conn.execute('BEGIN IMMEDIATE')
            conn.execute(DDL)
            conn.execute('CREATE INDEX IF NOT EXISTS idx_econ_county_region_year ON economic_county_observations(region_id,year,source)')
            for row in rows:
                existing = conn.execute('''SELECT value,raw_sha256,verification_status FROM economic_county_observations
                    WHERE source=? AND year=? AND county_fips=? AND series_key=? AND metric=?''',
                    (row[0],row[1],row[3],row[4],row[5])).fetchone()
                if existing and existing[2] != 'unverified' and (existing[0],existing[1]) != (row[6],row[8]):
                    raise ValueError('Refusing to overwrite reviewed county observation')
                conn.execute('''INSERT INTO economic_county_observations
                    (source,year,region_id,county_fips,series_key,metric,value,unit,raw_sha256,source_url)
                    VALUES (?,?,?,?,?,?,?,?,?,?)
                    ON CONFLICT(source,year,county_fips,series_key,metric) DO UPDATE SET
                    value=excluded.value,unit=excluded.unit,raw_sha256=excluded.raw_sha256,
                    source_url=excluded.source_url WHERE economic_county_observations.verification_status='unverified' ''',row)
            conn.commit()
        except Exception:
            conn.rollback()
            raise
    result['status']='imported'
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1])
    p.add_argument('--source',choices=['bea','bls'])
    p.add_argument('--year',type=int)
    p.add_argument('--all-years',action='store_true')
    p.add_argument('--start-year',type=int,default=1990)
    p.add_argument('--end-year',type=int,default=datetime.now(timezone.utc).year)
    p.add_argument('--counties',nargs='+')
    p.add_argument('--apply',action='store_true')
    args=p.parse_args()
    if args.apply or (args.source is None and not args.all_years and args.year is None):
        print(json.dumps(import_counties(root=args.root,apply=args.apply,year=args.year),indent=2))
        return
    if args.source is None:
        p.error('--source is required to collect')
    if args.all_years:
        if args.year is not None or not 1990 <= args.start_year <= args.end_year <= datetime.now(timezone.utc).year:
            p.error('Invalid year range')
        outcomes=[]
        for year in range(args.start_year,args.end_year+1):
            for county in (sorted(NORTH_CA) if args.counties is None else args.counties):
                try:
                    outcomes.extend(collect(root=args.root,source=args.source,year=year,counties=[county]))
                except (ValueError,OSError,RuntimeError) as exc:
                    outcomes.append({'year':year,'county_fips':'06'+county,'status':'failed','error_type':type(exc).__name__})
        print(json.dumps(outcomes,indent=2))
    else:
        if args.year is None:
            p.error('--year required')
        print(json.dumps(collect(root=args.root,source=args.source,year=args.year,counties=args.counties),indent=2))

if __name__=='__main__':
    main()
