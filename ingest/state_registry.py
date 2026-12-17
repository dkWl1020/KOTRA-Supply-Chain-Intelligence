"""Build an independent, read-only workspace index from EPA FRS state single CSVs.

python -m ingest.state_registry [--download]
Never replaces a database. State files have no company ownership evidence.
"""
import argparse
import csv
import hashlib
import io
import json
import re
import shutil
import sqlite3
import tempfile
import zipfile
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import urlopen

from .unified_search_db import DDL

STATES = ('or', 'wa', 'ak', 'id', 'mt', 'wy', 'ca')
BASE = 'https://ordsext.epa.gov/FLA/www3/state_files/state_single_'
SCHEMA = """
CREATE TABLE registry_import(state PRIMARY KEY,url,sha256,imported_at,records,points);
CREATE TABLE frs_facility_enrichment(registry_id TEXT PRIMARY KEY,latitude REAL,longitude REAL);
CREATE TABLE frs_organization_links(registry_id,group_id,affiliation_type);
CREATE TABLE frs_organization_name_groups(group_id,display_name);
CREATE TABLE company_candidate_catalog(group_id,display_name,states_json,industry_codes_json,facility_count);
CREATE TABLE company_sec_profiles(cik,profile_json,source_url,imported_at);
"""


def point(row):
    try:
        lat, lon = float(row['LATITUDE83']), float(row['LONGITUDE83'])
        if -90 <= lat <= 90 and -180 <= lon <= 180 and (lat or lon):
            return lat, lon
    except ValueError:
        pass
    return None


def import_state(db, path, state):
    count = points = 0
    with zipfile.ZipFile(path) as archive:
        member, = [n for n in archive.namelist() if n.upper().endswith('STATE_SINGLE_'+state.upper()+'.CSV')]
        with archive.open(member) as raw:
            rows = csv.DictReader(io.TextIOWrapper(raw, encoding='cp1252', errors='replace', newline=''))
            for r in rows:
                rid = r['REGISTRY_ID']
                if not re.fullmatch('[0-9]{12}', rid) or r['STATE_CODE'] != state.upper():
                    raise ValueError((state, rid, r['STATE_CODE']))
                name = r['PRIMARY_NAME']
                codes = re.findall(r'\b[0-9]{2,6}\b', r['NAICS_CODES'])
                desc = r['NAICS_CODE_DESCRIPTIONS']
                county = r['COUNTY_NAME'].upper().removesuffix(' COUNTY')
                db.execute('INSERT INTO unified_search_facility VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                           (rid, name, r['LOCATION_ADDRESS'], r['CITY_NAME'], county, state.upper(),
                            r['POSTAL_CODE'], r['SITE_TYPE_NAME'], r['FRS_FACILITY_DETAIL_REPORT_URL'],
                            name.upper(), None, json.dumps(codes), json.dumps([desc] if desc else []), '[]', '[]'))
                count += 1
                coords = point(r)
                if coords:
                    db.execute('INSERT INTO frs_facility_enrichment VALUES(?,?,?)', (rid, *coords))
                    points += 1
    if not points:
        raise ValueError('No map points for '+state)
    db.execute('INSERT INTO registry_import VALUES(?,?,?,?,?,?)',
               (state, BASE+state+'.zip', hashlib.sha256(path.read_bytes()).hexdigest(),
                datetime.now(timezone.utc).isoformat(), count, points))
    print(state, count, points, flush=True)


def index_directory(db):
    db.execute("CREATE VIRTUAL TABLE directory_terms USING fts5(name,content='unified_search_facility',tokenize='trigram')")
    db.execute("INSERT INTO directory_terms(directory_terms) VALUES('rebuild')")
    db.execute('CREATE INDEX directory_sort ON unified_search_facility(name COLLATE NOCASE,registry_id)')


def index_map(db):
    # Compact display rows keep map requests from doing a million random joins.
    db.execute("""CREATE TABLE registry_points AS
      SELECT f.registry_id,f.name,f.city,f.state,f.county,f.industry_codes_json,
             f.organization_names_json,g.latitude,g.longitude
      FROM unified_search_facility f CROSS JOIN frs_facility_enrichment g
      WHERE g.registry_id=f.registry_id""")
    db.execute('CREATE INDEX registry_state ON registry_points(state)')
    db.execute("CREATE VIRTUAL TABLE registry_terms USING fts5(name,content='registry_points',tokenize='trigram')")
    db.execute("INSERT INTO registry_terms(registry_terms) VALUES('rebuild')")


def build(folder, target, download=False):
    if target.exists():
        raise FileExistsError(target)
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        stage = Path(tmp)/'registry.sqlite'
        with closing(sqlite3.connect(stage)) as db:
            db.executescript(DDL+SCHEMA)
            for state in STATES:
                path = folder/(state+'.zip')
                if download and not path.exists():
                    part = Path(tmp)/(state+'.zip')
                    with urlopen(BASE+state+'.zip', timeout=120) as response, part.open('xb') as out:
                        shutil.copyfileobj(response, out)
                    if not zipfile.is_zipfile(part):
                        raise ValueError(state)
                    path.hardlink_to(part)
                with db:
                    import_state(db, path, state)
            db.execute('CREATE INDEX frs_map_coords ON frs_facility_enrichment(latitude,longitude,registry_id)')
            db.execute('CREATE INDEX registry_name ON unified_search_facility(name,registry_id)')
            index_map(db)
            index_directory(db)
            db.execute('ANALYZE')
            db.commit()
            if db.execute('PRAGMA quick_check').fetchone()[0] != 'ok':
                raise ValueError('Invalid registry index')
        target.hardlink_to(stage)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--download', action='store_true')
    build(Path('runtime/registry-build'), Path('runtime/epa_facility_candidates.sqlite'),
          parser.parse_args().download)
