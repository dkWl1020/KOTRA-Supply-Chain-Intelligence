"""Additive CBP county archive import; never replaces legacy CBP tables."""
import argparse
import csv
import hashlib
import io
import json
import re
import sqlite3
import time
import urllib.request
import zipfile
from contextlib import closing
from pathlib import Path

YEARS = tuple(range(2017, 2024))
STATES = {'02':'US-AK','16':'US-ID','30':'US-MT','41':'US-OR','53':'US-WA','56':'US-WY'}
CA = frozenset('06%03d' % i for i in range(1,116,2) if i not in (25,29,37,59,65,71,73,79,83,111))
REGIONS = ('US-CA-NORTH','US-WA','US-OR','US-ID','US-WY','US-MT','US-AK')
TABLE = 'phase12_cbp_county'
DDL = '''CREATE TABLE IF NOT EXISTS phase12_cbp_county (
 year INTEGER NOT NULL, county_fips TEXT NOT NULL, region_id TEXT NOT NULL,
 naics_code TEXT NOT NULL, raw_naics TEXT NOT NULL,
 establishments INTEGER, employment INTEGER, annual_payroll_thousands INTEGER,
 emp_flag TEXT, emp_noise TEXT, payroll_noise TEXT,
 source_sha256 TEXT NOT NULL, source_url TEXT NOT NULL,
 PRIMARY KEY(year,county_fips,naics_code))'''


def source_url(year):
    if year not in YEARS: raise ValueError('Unsupported year')
    return f'https://www2.census.gov/programs-surveys/cbp/datasets/{year}/cbp{year%100:02d}co.zip'


def verify_scope(db):
    rows = db.execute('''SELECT r.fips FROM region_memberships m
       JOIN regions r ON r.region_id=m.member_region_id
       WHERE m.research_region_id='US-CA-NORTH' AND (m.valid_to IS NULL OR m.valid_to='')''').fetchall()
    actual = [str(r[0]) for r in rows]
    if len(actual)!=48 or set(actual)!=CA:
        raise ValueError('Northern CA membership differs from the existing 48-county scope; do not aggregate')


def digest(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''): h.update(chunk)
    return h.hexdigest()


def download(year, folder):
    folder.mkdir(parents=True,exist_ok=True)
    target=folder/f'cbp{year%100:02d}co.zip'
    if target.exists(): return target
    part=target.with_suffix('.part')
    for attempt in range(3):
        try:
            req=urllib.request.Request(source_url(year),headers={'User-Agent':'KOTRA local research CBP archive collector'})
            with urllib.request.urlopen(req,timeout=90) as r, part.open('wb') as f:
                if not r.geturl().startswith('https://www2.census.gov/'): raise ValueError('Unexpected download host')
                size=0
                for chunk in iter(lambda:r.read(1024*1024),b''):
                    size+=len(chunk)
                    if size>100*1024*1024: raise ValueError('Archive too large')
                    f.write(chunk)
            if not zipfile.is_zipfile(part): raise ValueError('Not a ZIP archive')
            part.replace(target)
            return target
        except (OSError,ValueError) as exc:
            part.unlink(missing_ok=True)
            if attempt==2: raise
            time.sleep(2**attempt)


def code(raw):
    raw=raw.strip()
    if raw in ('------','00','00----'): return '00'
    value=raw.rstrip('-/')
    if re.fullmatch(r'\d{2,6}|31-33|44-45|48-49',value):
        return {'31':'31-33','44':'44-45','48':'48-49'}.get(value,value)
    raise ValueError(f'Unexpected NAICS code: {raw!r}')


def number(value):
    value=value.strip()
    return int(value) if re.fullmatch(r'\d+',value) else None


def protected(value, noise, flag):
    if noise.upper() not in ('G','H','J') or flag.strip() not in ('','r','R'):
        return None
    return number(value)


def parse(path, year):
    sha=digest(path); output=[]; seen=set(); totals={r:set() for r in REGIONS}
    with zipfile.ZipFile(path) as z:
        names=[n for n in z.namelist() if Path(n).name.lower() in (f'cbp{year%100:02d}co.txt',f'cbp{year%100:02d}co.csv')]
        if len(names)!=1 or z.getinfo(names[0]).file_size>800*1024*1024: raise ValueError('Unexpected county archive member')
        with z.open(names[0]) as f:
            reader=csv.DictReader(io.TextIOWrapper(f,encoding='utf-8-sig',newline=''))
            reader.fieldnames=[x.strip().lower() for x in reader.fieldnames or []]
            required={'fipstate','fipscty','naics','est','emp','ap','emp_nf','ap_nf'}
            if not required.issubset(reader.fieldnames): raise ValueError('Unexpected CBP header')
            for row in reader:
                state=row['fipstate'].strip().zfill(2); county=row['fipscty'].strip().zfill(3); fips=state+county
                if not re.fullmatch(r'\d{5}',fips) or county in ('000','999'): continue
                region='US-CA-NORTH' if fips in CA else STATES.get(state)
                if not region: continue
                raw=row['naics'].strip(); n=code(raw); key=(fips,n)
                if key in seen: raise ValueError(f'Duplicate CBP key: {key}')
                seen.add(key)
                if n=='00': totals[region].add(fips)
                ef=row.get('empflag','').strip(); en=row['emp_nf'].strip(); pn=row['ap_nf'].strip()
                output.append((year,fips,region,n,raw,number(row['est']),protected(row['emp'],en,ef),protected(row['ap'],pn,ef),ef,en,pn,sha,source_url(year)))
    if totals['US-CA-NORTH']!=CA or any(not totals[r] for r in REGIONS):
        raise ValueError('County totals incomplete for the selected region scope')
    return output, {r:len(v) for r,v in totals.items()},sha


def run(db_path, folder, years=YEARS, apply=False, fetch=False):
    db_path=Path(db_path).resolve(); folder=Path(folder)
    if not db_path.is_file(): raise ValueError('Existing database required')
    uri=db_path.as_uri()+'?mode='+('rw' if apply else 'ro')
    report={'mode':'apply' if apply else 'dry-run','years':[],'scope':'existing 48-county Northern CA membership; other states as published','naics_vintage':2017}
    with closing(sqlite3.connect(uri,uri=True,timeout=60)) as db:
        verify_scope(db)
        for year in years:
            path=download(year,folder) if fetch else folder/f'cbp{year%100:02d}co.zip'
            rows,coverage,sha=parse(path,year)
            item={'year':year,'rows':len(rows),'counties':coverage,'sha256':sha,'source_url':source_url(year),'employment_missing':sum(r[6] is None for r in rows),'payroll_missing':sum(r[7] is None for r in rows)}
            if apply:
                with db:
                    db.execute(DDL)
                    db.execute('CREATE INDEX IF NOT EXISTS phase12_cbp_series_idx ON phase12_cbp_county(naics_code,region_id,year)')
                    db.execute('DELETE FROM phase12_cbp_county WHERE year=?',(year,))
                    db.executemany('INSERT INTO phase12_cbp_county VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)',rows)
                    count=db.execute('SELECT COUNT(*) FROM phase12_cbp_county WHERE year=?',(year,)).fetchone()[0]
                    if count!=len(rows): raise ValueError('Write count mismatch')
            report['years'].append(item); print(year, len(rows), 'rows',flush=True)
    report['total_rows']=sum(x['rows'] for x in report['years']); return report


def main():
    p=argparse.ArgumentParser(); p.add_argument('--db',type=Path,default=Path('runtime/kotra.sqlite')); p.add_argument('--cache',type=Path,default=Path('runtime/phase12_cbp_raw')); p.add_argument('--apply',action='store_true'); p.add_argument('--fetch',action='store_true'); p.add_argument('--out',type=Path,required=True)
    args=p.parse_args(); result=run(args.db,args.cache,apply=args.apply,fetch=args.fetch)
    args.out.parent.mkdir(parents=True,exist_ok=True); args.out.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')

if __name__=='__main__': main()
