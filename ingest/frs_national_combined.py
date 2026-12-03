"""Stream EPA FRS national_combined.zip and join by exact Registry ID.

No extraction and no name-based ownership guesses. Read-only unless --apply.
"""
import argparse
import csv
import hashlib
import json
import re
import sqlite3
import zipfile
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone
from io import TextIOWrapper
from pathlib import Path

SOURCE = 'https://www.epa.gov/frs/frs-data-download-options'
TABLES = {
    'NATIONAL_FACILITY_FILE.CSV': ('facility', ('REGISTRY_ID', 'PRIMARY_NAME', 'LOCATION_ADDRESS', 'CITY_NAME', 'COUNTY_NAME', 'STATE_CODE', 'POSTAL_CODE', 'SITE_TYPE_NAME', 'FRS_FACILITY_DETAIL_REPORT_URL', 'UPDATE_DATE')),
    'NATIONAL_ORGANIZATION_FILE.CSV': ('organization', ('REGISTRY_ID', 'ORG_NAME', 'AFFILIATION_TYPE', 'ORG_TYPE', 'PGM_SYS_ACRNM', 'PGM_SYS_ID', 'START_DATE', 'END_DATE')),
    'NATIONAL_NAICS_FILE.CSV': ('naics', ('REGISTRY_ID', 'NAICS_CODE', 'PRIMARY_INDICATOR', 'CODE_DESCRIPTION', 'PGM_SYS_ACRNM', 'PGM_SYS_ID')),
    'NATIONAL_SIC_FILE.CSV': ('sic', ('REGISTRY_ID', 'SIC_CODE', 'PRIMARY_INDICATOR', 'CODE_DESCRIPTION', 'PGM_SYS_ACRNM', 'PGM_SYS_ID')),
    'NATIONAL_PROGRAM_FILE.CSV': ('program', ('REGISTRY_ID', 'PGM_SYS_ACRNM', 'PGM_SYS_ID', 'PRIMARY_NAME', 'SITE_TYPE_NAME', 'PUBLIC_IND')),
    'NATIONAL_ENVIRONMENTAL_INTEREST_FILE.CSV': ('interest', ('REGISTRY_ID', 'PGM_SYS_ACRNM', 'PGM_SYS_ID', 'INTEREST_TYPE', 'ACTIVE_STATUS', 'START_DATE', 'END_DATE')),
    'NATIONAL_ALTERNATIVE_NAME_FILE.CSV': ('alias', ('REGISTRY_ID', 'ALTERNATIVE_NAME', 'ALTERNATIVE_NAME_TYPE', 'PGM_SYS_ACRNM', 'PGM_SYS_ID')),
}
DDL = '''
CREATE TABLE IF NOT EXISTS frs_national_facility (
 registry_id TEXT PRIMARY KEY, primary_name TEXT, street TEXT, city TEXT,
 county TEXT, state TEXT, postal TEXT, site_type TEXT, detail_url TEXT, updated_at TEXT,
 source_archive_sha256 TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS frs_national_related (
 registry_id TEXT NOT NULL, kind TEXT NOT NULL, row_hash TEXT NOT NULL,
 payload_json TEXT NOT NULL, source_archive_sha256 TEXT NOT NULL,
 PRIMARY KEY(registry_id,kind,row_hash));
CREATE INDEX IF NOT EXISTS idx_frs_national_related_kind ON frs_national_related(kind,registry_id);
CREATE TABLE IF NOT EXISTS frs_national_import_log (
 archive_sha256 TEXT PRIMARY KEY, imported_at TEXT NOT NULL,
 matched_facilities INTEGER NOT NULL, related_rows INTEGER NOT NULL);
'''

def _hash_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(4 * 1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()

def _ids(db):
    tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if 'epa_facility_candidates' not in tables:
        raise ValueError('Missing epa_facility_candidates')
    # The metadata importer stores the official ID separately from candidate_id.
    if 'epa_facility_metadata' in tables:
        cols = {r[1] for r in db.execute('PRAGMA table_info(epa_facility_metadata)')}
        key = next((c for c in ('registry_id', 'frs_registry_id') if c in cols), None)
        if key:
            return {str(r[0]).strip() for r in db.execute(f'SELECT DISTINCT {key} FROM epa_facility_metadata WHERE {key} IS NOT NULL') if str(r[0]).strip()}
    # Fallback: inspect the candidate table for a direct Registry ID column.
    cols = {r[1] for r in db.execute('PRAGMA table_info(epa_facility_candidates)')}
    if 'registry_id' in cols:
        return {str(r[0]).strip() for r in db.execute('SELECT DISTINCT registry_id FROM epa_facility_candidates WHERE registry_id IS NOT NULL') if str(r[0]).strip()}
    raise ValueError('Registry ID column not found; inspect metadata schema before importing')

def _clean(v):
    return ' '.join((v or '').split())

def _stage(zip_path, ids, stage_db, *, include_related=True):
    counts = Counter()
    with closing(sqlite3.connect(stage_db)) as stage:
        stage.executescript(DDL)
        with zipfile.ZipFile(zip_path) as archive:
            names = {Path(n).name.upper(): n for n in archive.namelist()}
            if 'NATIONAL_FACILITY_FILE.CSV' not in names:
                raise ValueError('National facility CSV missing from ZIP')
            for filename, (kind, required) in TABLES.items():
                if not include_related and kind != 'facility':
                    continue
                if filename not in names:
                    counts[f'missing_{kind}_file'] += 1
                    continue
                with archive.open(names[filename]) as binary:
                    with TextIOWrapper(binary, encoding='utf-8-sig', errors='replace', newline='') as text:
                        reader = csv.DictReader(text)
                        header = set(reader.fieldnames or ())
                        if 'REGISTRY_ID' not in header:
                            raise ValueError(f'{filename}: missing REGISTRY_ID')
                        if kind == 'facility' and not set(required).issubset(header):
                            raise ValueError(f'{filename}: missing required facility columns')
                        for row in reader:
                            rid = _clean(row.get('REGISTRY_ID'))
                            if rid not in ids:
                                continue
                            counts[f'{kind}_matched_rows'] += 1
                            if kind == 'facility':
                                values = tuple(_clean(row.get(k)) for k in required[1:])
                                previous = stage.execute('SELECT primary_name,street,city,county,state,postal,site_type,detail_url,updated_at FROM frs_national_facility WHERE registry_id=?', (rid,)).fetchone()
                                if previous is not None:
                                    if tuple(previous) != values:
                                        counts['conflicting_facility_rows'] += 1
                                    continue
                                stage.execute('INSERT INTO frs_national_facility VALUES (?,?,?,?,?,?,?,?,?,?,?)', (rid, *values, 'pending'))
                            else:
                                payload = {k: _clean(row.get(k)) for k in required if k in header}
                                canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
                                row_hash = hashlib.sha256(canonical.encode()).hexdigest()
                                stage.execute('INSERT OR IGNORE INTO frs_national_related VALUES (?,?,?,?,?)', (rid,kind,row_hash,canonical,'pending'))
                stage.commit()
                counts[f'{kind}_distinct'] = stage.execute('SELECT COUNT(*) FROM frs_national_facility' if kind == 'facility' else 'SELECT COUNT(*) FROM frs_national_related WHERE kind=?', () if kind == 'facility' else (kind,)).fetchone()[0]
        stage.commit()
    return dict(counts)

def run(zip_path, database, apply=False, include_related=True):
    zip_path = Path(zip_path).resolve()
    database = Path(database).resolve()
    if not zip_path.is_file() or not zipfile.is_zipfile(zip_path):
        raise FileNotFoundError(f'FRS ZIP missing or invalid: {zip_path}')
    if not database.is_file():
        raise FileNotFoundError(f'EPA database missing: {database}')
    import tempfile
    with closing(sqlite3.connect(database.as_uri() + '?mode=ro', uri=True)) as db:
        ids = _ids(db)
    if not ids:
        raise ValueError('No official Registry IDs available to match')
    with tempfile.TemporaryDirectory(prefix='kotra_frs_') as temp:
        stage_path = Path(temp) / 'stage.sqlite'
        counts = _stage(zip_path, ids, stage_path, include_related=include_related)
        if counts.get('conflicting_facility_rows'):
            raise ValueError('Conflicting FRS facility rows detected; no DB changes applied')
        with closing(sqlite3.connect(stage_path)) as stage:
            matched = stage.execute('SELECT COUNT(*) FROM frs_national_facility').fetchone()[0]
            related = stage.execute('SELECT COUNT(*) FROM frs_national_related').fetchone()[0]
            addresses = stage.execute("SELECT COUNT(*) FROM frs_national_facility WHERE street<>''").fetchone()[0]
        result = {'mode':'apply' if apply else 'dry-run','target_registry_ids':len(ids),'matched_facilities':matched,'unmatched_registry_ids':len(ids)-matched,'with_street_address':addresses,'related_rows':related,'details':counts,'status':'ready'}
        if apply:
            digest = _hash_file(zip_path)
            with closing(sqlite3.connect(database)) as db:
                try:
                    db.execute('BEGIN IMMEDIATE')
                    for stmt in DDL.strip().split(';'):
                        if stmt.strip(): db.execute(stmt)
                    with closing(sqlite3.connect(stage_path)) as stage:
                        for row in stage.execute('SELECT registry_id,primary_name,street,city,county,state,postal,site_type,detail_url,updated_at FROM frs_national_facility'):
                            db.execute('INSERT OR REPLACE INTO frs_national_facility VALUES (?,?,?,?,?,?,?,?,?,?,?)', (*row,digest))
                        for row in stage.execute('SELECT registry_id,kind,row_hash,payload_json FROM frs_national_related'):
                            db.execute('INSERT OR REPLACE INTO frs_national_related VALUES (?,?,?,?,?)', (*row,digest))
                    db.execute('INSERT OR REPLACE INTO frs_national_import_log VALUES (?,?,?,?)',(digest,datetime.now(timezone.utc).isoformat(),matched,related))
                    db.commit()
                except BaseException:
                    db.rollback()
                    raise
            result['status']='imported'
            result['source_sha256']=digest
    return result

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--zip',type=Path,default=Path('runtime/frs_raw/national_combined.zip'))
    parser.add_argument('--database',type=Path,default=Path('runtime/epa_facility_candidates.sqlite'))
    parser.add_argument('--apply',action='store_true')
    parser.add_argument('--facility-only',action='store_true')
    parser.add_argument('--output',type=Path)
    args=parser.parse_args()
    result=run(args.zip,args.database,args.apply,not args.facility_only)
    output=json.dumps(result,ensure_ascii=False,indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True,exist_ok=True)
        args.output.write_text(output+'\n',encoding='utf-8')
    print(output)

if __name__=='__main__': main()
