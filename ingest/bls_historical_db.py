"""Import audited BLS historical area extracts into a separate SQLite table.

Preserves original series dimensions and never merges historical series with
modern QCEW observations or treats statewide CA as Northern California.
"""
import argparse
import csv
import hashlib
import json
import re
import sqlite3
from contextlib import closing
from pathlib import Path
from urllib.parse import urlparse

from ingest.bls_historical import AREAS

DDL = """CREATE TABLE IF NOT EXISTS bls_historical_observations (
 year INTEGER NOT NULL,
 area_fips TEXT NOT NULL,
 region_id TEXT NOT NULL,
 agglvl_code TEXT NOT NULL,
 own_code TEXT NOT NULL,
 industry_code TEXT NOT NULL,
 size_code TEXT NOT NULL,
 metric TEXT NOT NULL,
 value REAL,
 unit TEXT NOT NULL,
 raw_sha256 TEXT NOT NULL,
 source_url TEXT NOT NULL,
 verification_status TEXT NOT NULL DEFAULT 'unverified'
 CHECK(verification_status IN ('unverified','verified','rejected')),
 PRIMARY KEY(year,area_fips,agglvl_code,own_code,industry_code,size_code,metric)
)"""
FILE_RE = re.compile(r'bls_historical_(\d{4})_(\d{5})\.csv\Z')
METRICS = {'annual_avg_emplvl':'annual_avg_employment',
           'annual_avg_wkly_wage':'annual_avg_weekly_wage'}


def _hash(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):
            h.update(block)
    return h.hexdigest()


def _value(v):
    s = (v or '').strip().replace(',','')
    if s in ('','(D)','(NA)','(L)','N','-'):
        return None
    try:
        n = float(s)
    except ValueError:
        raise ValueError('Invalid historical numeric value') from None
    if not (-1e20 < n < 1e20):
        raise ValueError('Invalid historical numeric magnitude')
    return n


def archived_rows(root, year=None):
    root = Path(root).resolve()
    manifest = root/'runtime'/'raw_imports.sqlite'
    if not manifest.is_file():
        return [], {'archives':0,'skipped':0}
    with closing(sqlite3.connect(manifest)) as db:
        entries = db.execute("""SELECT sha256,original_filename,stored_path,first_source_url
            FROM raw_imports WHERE first_source_id='BLS-QCEW-HISTORICAL-EXTRACT'
            ORDER BY original_filename,sha256""").fetchall()
    raw_dir = (root/'data'/'raw'/'objects').resolve()
    result = {}
    archives = skipped = 0
    for digest,filename,stored,url in entries:
        m = FILE_RE.fullmatch(filename)
        if not m:
            raise ValueError('Unexpected historical extract filename')
        yr,area = int(m[1]),m[2]
        if year is not None and year != yr:
            continue
        if area not in AREAS:
            raise ValueError('Historical extract outside seven research regions')
        parsed = urlparse(url or '')
        if parsed.scheme != 'https' or parsed.hostname != 'data.bls.gov' or not parsed.path.endswith(f'/{yr}_annual_by_area.zip'):
            raise ValueError('Invalid historical BLS provenance')
        path = (root/stored).resolve()
        if not path.is_relative_to(raw_dir) or path.is_symlink() or not path.is_file() or _hash(path) != digest:
            raise ValueError('Historical BLS SHA-256 mismatch')
        archives += 1
        region = 'US-CA-NORTH' if area.startswith('06') else 'US-'+AREAS[area]
        with path.open(encoding='utf-8-sig',newline='') as f:
            reader=csv.DictReader(f)
            required={'year','area_fips','agglvl_code','own_code','industry_code','annual_avg_emplvl'}
            if not required.issubset(reader.fieldnames or []):
                raise ValueError('Historical BLS dimensions missing')
            count=0
            for r in reader:
                if r['year'] != str(yr) or r['area_fips'] != area:
                    raise ValueError('Historical BLS area/year mismatch')
                count+=1
                for field,metric in METRICS.items():
                    if field not in r:
                        continue
                    size=r.get('size_code','') or ''
                    key=(yr,area,r['agglvl_code'],r['own_code'],r['industry_code'],size,metric)
                    row=(*key,_value(r[field]),'jobs' if metric=='annual_avg_employment' else 'usd_per_week',digest,url,region)
                    if key in result and result[key][:9] != row[:9]:
                        raise ValueError('Conflicting historical BLS series')
                    result[key]=row
            if not count:
                raise ValueError('Empty historical BLS extract')
    return list(result.values()),{'archives':archives,'skipped':skipped}


def import_history(*,root,db_path=None,apply=False,year=None):
    root=Path(root).resolve()
    rows,info=archived_rows(root,year)
    outcome={'mode':'apply' if apply else 'dry-run','records':len(rows),**info,
             'status':'ready' if rows else 'no_data'}
    if not apply or not rows:
        return outcome
    target=Path(db_path) if db_path else root/'runtime'/'kotra.sqlite'
    if not target.is_file():
        raise FileNotFoundError('Production SQLite database missing')
    with closing(sqlite3.connect(target,timeout=30)) as db:
        try:
            db.execute('BEGIN IMMEDIATE')
            db.execute(DDL)
            db.execute('CREATE INDEX IF NOT EXISTS idx_bls_hist_region_year ON bls_historical_observations(region_id,year)')
            for row in rows:
                yr,area,agg,own,industry,size,metric,value,unit,digest,url,region=row
                key=(yr,area,agg,own,industry,size,metric)
                old=db.execute("""SELECT value,raw_sha256,verification_status
                    FROM bls_historical_observations WHERE year=? AND area_fips=? AND agglvl_code=?
                    AND own_code=? AND industry_code=? AND size_code=? AND metric=?""",key).fetchone()
                if old and old[2] != 'unverified' and (old[0],old[1]) != (value,digest):
                    raise ValueError('Refusing to overwrite reviewed historical BLS observation')
                db.execute("""INSERT INTO bls_historical_observations
                    (year,area_fips,agglvl_code,own_code,industry_code,size_code,metric,value,unit,raw_sha256,source_url,region_id)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
                    ON CONFLICT(year,area_fips,agglvl_code,own_code,industry_code,size_code,metric)
                    DO UPDATE SET value=excluded.value,unit=excluded.unit,raw_sha256=excluded.raw_sha256,
                    source_url=excluded.source_url,region_id=excluded.region_id
                    WHERE bls_historical_observations.verification_status='unverified' """,row)
            db.commit()
        except Exception:
            db.rollback()
            raise
    outcome['status']='imported'
    return outcome


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1])
    p.add_argument('--year',type=int)
    p.add_argument('--apply',action='store_true')
    args=p.parse_args()
    print(json.dumps(import_history(root=args.root,year=args.year,apply=args.apply),indent=2))

if __name__=='__main__':
    main()
