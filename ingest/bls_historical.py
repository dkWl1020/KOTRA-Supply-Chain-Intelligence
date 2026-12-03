"""Download official historical BLS QCEW annual-by-area ZIP once per year.

This collector archives the original ZIP and separately archives region-filtered
CSV derivatives. It never promotes unreviewed data to production statistics.
"""
import argparse
import csv
import hashlib
import io
import json
import os
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from ingest.raw_import import ingest_file
from ingest.census_acs import NORTH_CA
from ingest.economic_history import STATES

MAX_ZIP_BYTES = 350 * 1024 * 1024
MAX_CSV_BYTES = 100 * 1024 * 1024
AREAS = {STATES[s] + '000': s for s in ('WA','OR','ID','WY','MT','AK')}
AREAS.update({'06'+c:'06'+c for c in NORTH_CA})


def collect_year(*, root, year, opener=urlopen):
    if not isinstance(year, int) or not 1975 <= year <= datetime.now(timezone.utc).year:
        raise ValueError('Invalid historical QCEW year')
    root = Path(root).resolve()
    url = f'https://data.bls.gov/cew/data/files/{year}/csv/{year}_annual_by_area.zip'
    req = Request(url, headers={'User-Agent':'KOTRA-research/1.0'})
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        archive = folder / f'bls_historical_{year}.zip'
        try:
            with opener(req, timeout=90) as response, archive.open('wb') as output:
                total = 0
                while True:
                    block = response.read(1024 * 1024)
                    if not block:
                        break
                    total += len(block)
                    if total > MAX_ZIP_BYTES:
                        raise ValueError('Historical QCEW ZIP exceeds safety limit')
                    output.write(block)
        except HTTPError as exc:
            raise ValueError(f'Historical QCEW archive HTTP {exc.code}') from None
        except URLError:
            raise ValueError('Historical QCEW archive unavailable') from None
        if not zipfile.is_zipfile(archive):
            raise ValueError('Historical QCEW response is not a ZIP')
        extracted = {}
        with zipfile.ZipFile(archive) as zf:
            members = [m for m in zf.infolist() if not m.is_dir() and m.filename.lower().endswith('.csv')]
            if not members:
                raise ValueError('Historical QCEW ZIP contains no CSV')
            for member in members:
                if member.file_size > 800 * 1024 * 1024:
                    raise ValueError('Historical QCEW member too large')
                with zf.open(member) as stream:
                    reader = csv.DictReader(io.TextIOWrapper(stream, encoding='utf-8-sig', newline=''))
                    if not {'area_fips','year','annual_avg_emplvl'}.issubset(reader.fieldnames or []):
                        raise ValueError('Unexpected historical QCEW CSV columns')
                    for row in reader:
                        area = row.get('area_fips','')
                        if area not in AREAS or row.get('year') != str(year):
                            continue
                        if area not in extracted:
                            path = folder / f'bls_historical_{year}_{area}.csv'
                            handle = path.open('w', encoding='utf-8', newline='')
                            writer = csv.DictWriter(handle, fieldnames=reader.fieldnames, extrasaction='ignore')
                            writer.writeheader()
                            extracted[area] = (path,handle,writer,0)
                        path,handle,writer,count = extracted[area]
                        writer.writerow(row)
                        extracted[area] = (path,handle,writer,count+1)
        for path,handle,writer,count in extracted.values():
            handle.close()
        # Store exact ZIP bytes before derivative files, preserving original provenance.
        original = ingest_file(archive, root=root, source_id='BLS-QCEW-HISTORICAL-ZIP',
                               source_url=url, max_bytes=MAX_ZIP_BYTES)
        outputs = []
        for area, (path,handle,writer,count) in sorted(extracted.items()):
            if path.stat().st_size > MAX_CSV_BYTES:
                raise ValueError('Historical QCEW area CSV exceeds safety limit')
            stored = ingest_file(path, root=root, source_id='BLS-QCEW-HISTORICAL-EXTRACT',
                                 source_url=url)
            outputs.append({'area':area,'rows':count,'status':stored['status']})
        return {'year':year,'source_url':url,'archive_status':original['status'],
                'archive_sha256':original['sha256'],'areas':outputs,
                'missing_areas':sorted(set(AREAS)-set(extracted)),
                'classification':'historical; review SIC/NAICS comparability before DB import'}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1])
    p.add_argument('--start-year',type=int,default=1990)
    p.add_argument('--end-year',type=int,default=2020)
    p.add_argument('--max-years',type=int)
    args=p.parse_args()
    if args.start_year > args.end_year or args.max_years is not None and args.max_years < 1:
        p.error('Invalid range or limit')
    years=list(range(args.start_year,args.end_year+1))[:args.max_years]
    for year in years:
        try:
            result=collect_year(root=args.root,year=year)
        except (ValueError,OSError,zipfile.BadZipFile) as exc:
            result={'year':year,'status':'failed','error_type':type(exc).__name__,
                    'error':str(exc)[:150]}
        print(json.dumps(result,ensure_ascii=False),flush=True)

if __name__=='__main__':
    main()
