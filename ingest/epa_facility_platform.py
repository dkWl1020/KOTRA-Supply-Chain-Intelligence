"""Read-only, local-only EPA facility search and summary service.

Usage: python -m ingest.epa_facility_platform --port 8765
The database contains EPA registration candidates, not verified manufacturers.
"""
import argparse
import json
import sqlite3
import re
from ingest.phase11j_echo_integration import available as echo_available, get_profile as echo_profile
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

REGIONS = ('US-WA', 'US-OR', 'US-ID', 'US-WY', 'US-MT', 'US-AK', 'US-CA-NORTH')
ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / 'web' / 'epa_facility_explorer.html'
INDUSTRY_PAGE = ROOT / 'web' / 'industry_dashboard.html'
UNIFIED_PAGE = ROOT / 'web' / 'unified_explorer.html'
COMPANY_PAGE = ROOT / 'web' / 'company_explorer.html'
PLATFORM_PAGE = ROOT / 'web' / 'platform_dashboard.html'
ECONOMIC_DB = ROOT / 'runtime' / 'kotra.sqlite'


def _connection(path):
    path = Path(path).resolve()
    if not path.is_file():
        raise FileNotFoundError(str(path))
    return sqlite3.connect(path.as_uri() + '?mode=ro', uri=True, timeout=10)


def _has_metadata(db):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='epa_facility_metadata'").fetchone() is not None


def _metadata_select(db):
    if _has_metadata(db):
        return (" LEFT JOIN epa_facility_metadata m ON m.candidate_id = e.candidate_id",
                ",m.registry_id,m.county_fips,m.naics_codes,m.epa_object_id,COALESCE(NULLIF(m.address,''),e.address) AS enriched_address")
    return ("", "")


def _naics_condition():
    # Match NAICS prefixes at token boundaries, never inside another code.
    normalized = "',' || REPLACE(REPLACE(REPLACE(REPLACE(COALESCE(m.naics_codes,''),' ',''),';',','),'|',','),'/',',') || ','"
    return "(" + normalized + " LIKE ? OR " + normalized + " LIKE ?)"


def _industry_filter(db, manufacturing):
    if manufacturing is None:
        return '', ''
    if manufacturing not in ('related', 'other', 'unknown'):
        raise ValueError('Invalid manufacturing filter')
    exists = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='frs_facility_enrichment'").fetchone()
    if not exists or not _has_metadata(db):
        return None, None
    join = ' JOIN epa_facility_metadata fm ON fm.candidate_id=e.candidate_id JOIN frs_facility_enrichment fe ON fe.registry_id=fm.registry_id'
    statuses = {
        'related': "fe.industry_status IN ('manufacturing_naics','mixed_naics')",
        'other': "fe.industry_status='other_naics'",
        'unknown': "fe.industry_status='unknown'",
    }
    return join, statuses[manufacturing]


def _echo_condition(db, echo_naics):
    if not echo_naics:
        return '', []
    if not re.fullmatch(r'[0-9]{2,6}', echo_naics):
        raise ValueError('Invalid ECHO NAICS filter')
    if not _has_metadata(db) or not echo_available(db):
        return '0=1', []
    return ("""EXISTS (SELECT 1 FROM epa_facility_metadata em
        JOIN frs_echo_industry_codes ec ON ec.registry_id=em.registry_id
        JOIN frs_echo_facility_profile ep ON ep.registry_id=ec.registry_id
        JOIN frs_echo_external_evidence er ON er.registry_id=ep.registry_id AND er.response_sha256=ep.response_sha256
        WHERE em.candidate_id=e.candidate_id AND ec.scheme='NAICS' AND ec.code LIKE ?
        AND er.fetch_status='downloaded' AND er.http_status=200 AND er.review_status!='rejected')""", [echo_naics+'%'])


def _like(term):
    return '%' + term.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_') + '%'


def query(database, *, region=None, name='', limit=100, offset=0,
          has_coordinates=None, bbox=None, status=None, naics=None, manufacturing=None, echo_naics=None):
    if region is not None and region not in REGIONS:
        raise ValueError('Invalid region')
    if type(limit) is not int or not 1 <= limit <= 500 or type(offset) is not int or not 0 <= offset <= 1000000:
        raise ValueError('Invalid pagination')
    if len(name) > 160:
        raise ValueError('Query too long')
    if status is not None and status not in ('auto_validated', 'needs_review'):
        raise ValueError('Invalid status')
    if naics is not None and not re.fullmatch(r'\d{2,6}', naics):
        raise ValueError('Invalid NAICS filter')
    if manufacturing is not None and manufacturing not in ('related', 'other', 'unknown'):
        raise ValueError('Invalid manufacturing filter')
    conditions, params = [], []
    if region:
        conditions.append('e.region_id = ?'); params.append(region)
    if name:
        conditions.append("e.name LIKE ? ESCAPE '\\'"); params.append(_like(name))
    if status:
        conditions.append('e.status = ?'); params.append(status)
    if has_coordinates is True:
        conditions.append('e.latitude IS NOT NULL AND e.longitude IS NOT NULL')
    elif has_coordinates is False:
        conditions.append('(e.latitude IS NULL OR e.longitude IS NULL)')
    if bbox is not None:
        if len(bbox) != 4:
            raise ValueError('Invalid bounding box')
        west, south, east, north = bbox
        if not (-180 <= west <= east <= 180 and -90 <= south <= north <= 90):
            raise ValueError('Invalid bounding box')
        conditions.append('e.longitude BETWEEN ? AND ? AND e.latitude BETWEEN ? AND ?')
        params.extend([west, east, south, north])
    where = ' WHERE ' + ' AND '.join(conditions) if conditions else ''
    with closing(_connection(database)) as db:
        db.row_factory = sqlite3.Row
        join, extra = _metadata_select(db)
        echo_condition, echo_params = _echo_condition(db, echo_naics)
        if echo_condition:
            conditions.append(echo_condition)
            params.extend(echo_params)
        industry_join, industry_condition = _industry_filter(db, manufacturing)
        if industry_join is None:
            return {'total': 0, 'limit': limit, 'offset': offset, 'rows': [], 'industry_data_available': False}
        join += industry_join
        if industry_condition:
            conditions.append(industry_condition)
        if naics:
            if not _has_metadata(db):
                return {'total': 0, 'limit': limit, 'offset': offset, 'rows': [], 'industry_data_available': False}
            conditions.append(_naics_condition())
            params.extend(['%,' + naics + '%', '%,' + naics + ',%'])
        where = ' WHERE ' + ' AND '.join(conditions) if conditions else ''
        total = db.execute('SELECT COUNT(*) FROM epa_facility_candidates e' + join + where, params).fetchone()[0]
        rows = [dict(row) for row in db.execute(
            'SELECT e.candidate_id,e.name,e.region_id,e.latitude,e.longitude,e.address,e.source_url,e.status,e.manufacturing_confirmed' + extra +
            ' FROM epa_facility_candidates e' + join + where +
            ' ORDER BY CASE WHEN LOWER(e.name)=LOWER(?) THEN 0 WHEN LOWER(e.name) LIKE LOWER(?) THEN 1 ELSE 2 END,e.region_id,e.name,e.candidate_id LIMIT ? OFFSET ?', [*params, name, _like(name + ' ') if name else '%', limit, offset])]
        for row in rows:
            if 'enriched_address' in row:
                row['address'] = row.pop('enriched_address')
    for row in rows:
        row['manufacturing_verified'] = False
    return {'total': total, 'limit': limit, 'offset': offset, 'rows': rows,
            'disclaimer': 'EPA regulatory facility candidates; manufacturing, operation and ownership not confirmed.'}




def map_points(database, *, region=None, name='', naics=None, manufacturing=None, limit=25000, echo_naics=None):
    """Return all matching geocoded candidates for the search map, not just page 1."""
    if region is not None and region not in REGIONS:
        raise ValueError('Invalid region')
    if len(name) > 160:
        raise ValueError('Query too long')
    if type(limit) is not int or not 1 <= limit <= 25000:
        raise ValueError('Invalid map limit')
    if naics is not None and not re.fullmatch(r'\d{2,6}', naics):
        raise ValueError('Invalid NAICS filter')
    if manufacturing is not None and manufacturing not in ('related', 'other', 'unknown'):
        raise ValueError('Invalid manufacturing filter')
    conditions = ['e.latitude BETWEEN -90 AND 90', 'e.longitude BETWEEN -180 AND 180']
    params = []
    if region:
        conditions.append('e.region_id = ?'); params.append(region)
    if name:
        conditions.append("e.name LIKE ? ESCAPE '\\'"); params.append(_like(name))
    join = ''
    if naics:
        join = ' JOIN epa_facility_metadata m ON m.candidate_id=e.candidate_id'
        conditions.append(_naics_condition())
        params.extend(['%,' + naics + '%', '%,' + naics + ',%'])
    where = ' WHERE ' + ' AND '.join(conditions)
    with closing(_connection(database)) as db:
        db.row_factory = sqlite3.Row
        echo_condition, echo_params = _echo_condition(db, echo_naics)
        if echo_condition:
            conditions.append(echo_condition)
            params.extend(echo_params)
        industry_join, industry_condition = _industry_filter(db, manufacturing)
        if industry_join is None:
            return {'total_geocoded_matches': 0, 'rows': [], 'truncated': False, 'industry_data_available': False}
        join += industry_join
        if industry_condition:
            conditions.append(industry_condition)
        where = ' WHERE ' + ' AND '.join(conditions)
        total = db.execute('SELECT COUNT(*) FROM epa_facility_candidates e' + join + where, params).fetchone()[0]
        rows = [dict(r) for r in db.execute(
            'SELECT e.candidate_id,e.name,e.region_id,e.latitude,e.longitude FROM epa_facility_candidates e' + join +
            where + ' ORDER BY e.region_id,e.name,e.candidate_id LIMIT ?', [*params, limit])]
    return {'total_geocoded_matches': total, 'rows': rows, 'truncated': total > limit,
            'note': 'Map displays EPA-reported locations, not verified operating factories.'}


# Display names are a small curated mapping, not a complete NAICS dictionary.
NAICS_LABELS = {
    '31': '제조업', '32': '제조업', '33': '제조업',
    '311': '식품 제조업', '311710': '수산물 가공 및 보존업',
    '325': '화학제품 제조업', '325510': '페인트 및 코팅제 제조업',
    '334': '컴퓨터 및 전자제품 제조업', '334413': '반도체 및 관련 소자 제조업',
    '335': '전기장비 제조업', '336': '운송장비 제조업',
    '336411': '항공기 제조업', '336414': '유도 미사일 및 우주선 제조업',
}


def _industry_label(codes):
    if not codes:
        return None
    first = re.split(r'[,;|/\s]+', str(codes).strip())[0]
    if first in NAICS_LABELS:
        return NAICS_LABELS[first]
    for length in (3, 2):
        if first[:length] in NAICS_LABELS:
            return NAICS_LABELS[first[:length]]
    return None


def _county_and_industry(region, fips, codes):
    """Optional read-only lookups; never claim regional totals are facility totals."""
    result = {'county_name': None, 'regional_industry': None}
    if not ECONOMIC_DB.is_file():
        return result
    try:
        with closing(_connection(ECONOMIC_DB)) as db:
            if fips and re.fullmatch(r'\d{5}', str(fips)):
                if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='census_acs_observations'").fetchone():
                    row = db.execute('SELECT county_name FROM census_acs_observations WHERE county_fips=? ORDER BY year DESC LIMIT 1', (str(fips),)).fetchone()
                    if row:
                        result['county_name'] = row[0]
            if not codes or not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='cbp_county_industry'").fetchone():
                return result
            first = re.split(r'[,;|/\s]+', str(codes).strip())[0]
            if not re.fullmatch(r'\d{2,6}', first):
                return result
            row = db.execute("SELECT COUNT(*) AS counties, "
                "SUM(establishments), SUM(employment), SUM(annual_payroll_thousands) "
                "FROM cbp_county_industry WHERE year=2023 AND region_id=? AND naics_code=?", (region, first)).fetchone()
            if row and row[0]:
                result['regional_industry'] = {'year': 2023, 'naics': first,
                    'counties': row[0], 'establishments': row[1],
                    'employment': row[2], 'annual_payroll_thousands': row[3]}
    except (sqlite3.Error, OSError):
        # Optional context should never prevent opening the facility itself.
        return result
    return result


def detail(database, candidate_id):
    if not re.fullmatch(r"EPA-[0-9a-f]{16}", candidate_id):
        raise ValueError('Invalid candidate ID')
    with closing(_connection(database)) as db:
        db.row_factory = sqlite3.Row
        join, extra = _metadata_select(db)
        row = db.execute('SELECT e.candidate_id,e.name,e.region_id,e.latitude,e.longitude,e.address,e.source_url,e.status,e.manufacturing_confirmed' + extra +
                         ' FROM epa_facility_candidates e' + join + ' WHERE e.candidate_id=?', (candidate_id,)).fetchone()
    if row is None:
        return None
    item = dict(row)
    if 'enriched_address' in item:
        item['address'] = item.pop('enriched_address')
    item['industry_name'] = _industry_label(item.get('naics_codes'))
    item.update(_county_and_industry(item['region_id'], item.get('county_fips'), item.get('naics_codes')))
    item['manufacturing_verified'] = False
    item['industry_status'] = 'not_available_in_current_database'
    item['operator_status'] = 'not_verified'
    # FRS classification is evidence of reported codes, not on-site manufacturing.
    registry_id = item.get('registry_id')
    if registry_id:
        with closing(_connection(database)) as db:
            exists = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='frs_facility_enrichment'").fetchone()
            if exists:
                frs = db.execute('''SELECT naics_json,sic_json,industry_status,address_status,
                    organization_links,reported_roles_json,source_archive_sha256
                    FROM frs_facility_enrichment WHERE registry_id=?''', (registry_id,)).fetchone()
                if frs:
                    item['frs_enrichment'] = {
                        'naics_codes': json.loads(frs[0]), 'sic_codes': json.loads(frs[1]),
                        'industry_status': frs[2], 'address_status': frs[3],
                        'reported_organization_links': frs[4],
                        'reported_roles': json.loads(frs[5]),
                        'source_archive_sha256': frs[6],
                        'manufacturing_verified': False,
                        'ownership_verified': False,
                        'note': 'FRS-reported industry codes and affiliations; not proof of on-site manufacturing or ownership.'
                    }
    if registry_id and item.get('frs_enrichment'):
        with closing(_connection(database)) as db:
            columns = {r[1] for r in db.execute('PRAGMA table_info(frs_facility_enrichment)')}
            if {'latitude', 'longitude'} <= columns:
                geo = db.execute('SELECT latitude,longitude FROM frs_facility_enrichment WHERE registry_id=?', (registry_id,)).fetchone()
                if geo and geo[0] is not None and geo[1] is not None:
                    item['frs_enrichment']['coordinate_source'] = 'Existing EPA coordinates matched by exact FRS Registry ID; not field-verified'
    # Evidence-only SIC data is separate from NAICS manufacturing classification.
    if registry_id:
        with closing(_connection(database)) as db:
            exists = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='frs_facility_evidence_backfill'").fetchone()
            if exists:
                evidence = db.execute('''SELECT sic_only_codes_json, raw_organization_names_json,
                    raw_organization_roles_json, raw_organization_count, evidence_status,
                    source_archive_sha256 FROM frs_facility_evidence_backfill WHERE registry_id=?''', (registry_id,)).fetchone()
                if evidence:
                    item['frs_evidence_backfill'] = {
                        'sic_reference_codes': json.loads(evidence[0]),
                        'raw_organization_names': json.loads(evidence[1]),
                        'raw_organization_roles': json.loads(evidence[2]),
                        'raw_organization_count': evidence[3],
                        'status': evidence[4],
                        'source_archive_sha256': evidence[5],
                        'naics_inferred': False,
                        'ownership_verified': False,
                        'note': 'SIC reference only; not NAICS, ownership, or verified manufacturing.'
                    }
    if registry_id:
        with closing(_connection(database)) as db:
            echo = echo_profile(db, registry_id)
            if echo is not None:
                item['echo_evidence'] = echo
    return item


def summary(database):
    with closing(_connection(database)) as db:
        db.row_factory = sqlite3.Row
        rows = [dict(r) for r in db.execute('''SELECT region_id, COUNT(*) AS candidates,
            SUM(CASE WHEN latitude IS NOT NULL AND longitude IS NOT NULL THEN 1 ELSE 0 END) AS geocoded,
            SUM(CASE WHEN status = 'auto_validated' THEN 1 ELSE 0 END) AS auto_validated
            FROM epa_facility_candidates GROUP BY region_id ORDER BY region_id''')]
    counts = {r['region_id']: r for r in rows}
    return {'total': sum(r['candidates'] for r in rows),
            'regions': [counts.get(r, {'region_id': r, 'candidates': 0, 'geocoded': 0, 'auto_validated': 0}) for r in REGIONS],
            'industry_filter_available': False,
            'industry_note': 'NAICS was not retained in the current candidate database. Re-enrichment required.',
            'manufacturing_verified': 0}


def unified_coordinates(database, registry_ids):
    # Read-only coordinates for visible unified results.
    if not isinstance(registry_ids, list) or len(registry_ids) > 500:
        raise ValueError('Expected at most 500 registry IDs')
    ids = list(dict.fromkeys(registry_ids))
    if any(not isinstance(x, str) or not re.fullmatch(r'\d{5,20}', x) for x in ids):
        raise ValueError('Invalid registry ID')
    if not ids:
        return {'rows': []}
    with closing(_connection(database)) as db:
        if not _has_metadata(db):
            return {'rows': []}
        marks = ','.join('?' for _ in ids)
        result = db.execute('''SELECT m.registry_id, e.latitude, e.longitude
            FROM epa_facility_metadata m
            JOIN epa_facility_candidates e ON e.candidate_id=m.candidate_id
            WHERE m.registry_id IN (''' + marks + ''')
              AND e.latitude BETWEEN -90 AND 90 AND e.longitude BETWEEN -180 AND 180''', ids)
        rows = []
        seen = set()
        for rid, lat, lon in result:
            if rid not in seen:
                rows.append({'registry_id': rid, 'latitude': lat, 'longitude': lon})
                seen.add(rid)
    return {'rows': rows}


def handler_factory(database):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            try:
                parsed = urlsplit(self.path)
                if parsed.path in ('/', '/index.html'):
                    payload, mime = PLATFORM_PAGE.read_bytes(), 'text/html; charset=utf-8'
                elif parsed.path in ('/industry', '/industry/'):
                    payload, mime = INDUSTRY_PAGE.read_bytes(), 'text/html; charset=utf-8'
                elif parsed.path in ('/explore', '/explore/'):
                    payload, mime = UNIFIED_PAGE.read_bytes(), 'text/html; charset=utf-8'
                elif parsed.path in ('/companies', '/companies/'):
                    payload, mime = COMPANY_PAGE.read_bytes(), 'text/html; charset=utf-8'
                elif parsed.path.rstrip('/') in ('/dashboard', '/discovery', '/supply-chain', '/research'):
                    payload, mime = PLATFORM_PAGE.read_bytes(), 'text/html; charset=utf-8'
                elif parsed.path == '/api/platform/strategic-industries':
                    from api.strategic_industry_intelligence import overview as strategic_overview
                    q = parse_qs(parsed.query)
                    year_value = q.get('year', [''])[0]
                    result = strategic_overview(ECONOMIC_DB, year=int(year_value) if year_value else None,
                                                region=q.get('region', [''])[0])
                    payload, mime = json.dumps(result, ensure_ascii=False).encode(), 'application/json; charset=utf-8'
                elif parsed.path == '/api/platform/industry-region':
                    from api.industry_region_intelligence import overview as industry_region_overview
                    q = parse_qs(parsed.query)
                    year_value = q.get('year', [''])[0]
                    result = industry_region_overview(ECONOMIC_DB, year=int(year_value) if year_value else None, region=q.get('region', [''])[0])
                    payload, mime = json.dumps(result, ensure_ascii=False).encode(), 'application/json; charset=utf-8'
                elif parsed.path == '/api/platform/events':
                    from ingest.figma_event_feed import events
                    q = parse_qs(parsed.query)
                    result = events(region=q.get('region', [''])[0],
                                    limit=int(q.get('limit', ['100'])[0]),
                                    query=q.get('q', [''])[0], event_type=q.get('type', [''])[0],
                                    industry=q.get('industry', [''])[0])
                    payload, mime = json.dumps(result, ensure_ascii=False).encode(), 'application/json; charset=utf-8'
                elif parsed.path == '/api/platform/overview':
                    from ingest.platform_dashboard_data import overview
                    result = overview(database, ECONOMIC_DB)
                    payload, mime = json.dumps(result, ensure_ascii=False).encode(), 'application/json; charset=utf-8'
                elif parsed.path == '/api/companies/search':
                    from ingest.company_public_explorer import search as company_search
                    q = parse_qs(parsed.query, keep_blank_values=True)
                    get = lambda k, default='': q.get(k, [default])[0]
                    result = company_search(database, q=get('q'), state=get('state'), naics=get('naics'),
                                            limit=int(get('limit', '30')), offset=int(get('offset', '0')))
                    payload, mime = json.dumps(result, ensure_ascii=False).encode(), 'application/json; charset=utf-8'
                elif parsed.path == '/api/sec/business-candidates':
                    from ingest.sec_business_candidate_store import get_candidate
                    q = parse_qs(parsed.query, keep_blank_values=True)
                    result = get_candidate(database, q.get('cik', [''])[0])
                    payload, mime = json.dumps(result, ensure_ascii=False).encode(), 'application/json; charset=utf-8'
                elif parsed.path == '/api/sec/website-candidates':
                    from ingest.sec_website_candidates import get_website_candidates
                    q = parse_qs(parsed.query, keep_blank_values=True)
                    result = get_website_candidates(database, q.get('cik', [''])[0])
                    payload, mime = json.dumps(result, ensure_ascii=False).encode(), 'application/json; charset=utf-8'
                elif parsed.path == '/api/companies/detail':
                    from ingest.company_public_explorer import detail as company_detail
                    q = parse_qs(parsed.query, keep_blank_values=True)
                    get = lambda k, default='': q.get(k, [default])[0]
                    result = company_detail(database, get('group_id'), limit=int(get('limit', '15')),
                                            offset=int(get('offset', '0')))
                    if result is None:
                        self.send_error(404); return
                    payload, mime = json.dumps(result, ensure_ascii=False).encode(), 'application/json; charset=utf-8'
                elif parsed.path == '/api/unified/search':
                    from ingest.unified_search_db import search
                    q = parse_qs(parsed.query, keep_blank_values=True)
                    get = lambda k, default='': q.get(k, [default])[0]
                    result = search(database, query=get('q'), state=get('state'),
                                    naics=get('naics'), organization=get('organization'),
                                    limit=int(get('limit', '30')), offset=int(get('offset', '0')))
                    payload, mime = json.dumps(result, ensure_ascii=False).encode(), 'application/json; charset=utf-8'
                elif parsed.path == '/api/unified/coordinates':
                    q = parse_qs(parsed.query)
                    ids = q.get('registry_id', [])
                    result = unified_coordinates(database, ids)
                    payload, mime = json.dumps(result, ensure_ascii=False).encode(), 'application/json; charset=utf-8'
                elif parsed.path == '/api/unified/campus':
                    from ingest.unified_search_db import campus
                    q = parse_qs(parsed.query)
                    result = campus(database, q.get('registry_id', [''])[0])
                    payload, mime = json.dumps(result, ensure_ascii=False).encode(), 'application/json; charset=utf-8'
                elif parsed.path == '/api/industry/overview':
                    from api.industry_dashboard import overview
                    q = parse_qs(parsed.query)
                    result = overview(ECONOMIC_DB, year=int(q.get('year', ['2023'])[0]),
                                      naics=q.get('naics', ['00'])[0])
                    payload, mime = json.dumps(result, ensure_ascii=False).encode(), 'application/json; charset=utf-8'
                elif parsed.path == '/api/epa/summary':
                    payload, mime = json.dumps(summary(database)).encode(), 'application/json; charset=utf-8'
                elif parsed.path == '/api/epa/map-points':
                    q = parse_qs(parsed.query, keep_blank_values=True)
                    result = map_points(database, region=q.get('region', [''])[0] or None,
                                        name=q.get('q', [''])[0], naics=q.get('naics', [''])[0] or None,
                                        manufacturing=q.get('manufacturing', [''])[0] or None,
                                        echo_naics=q.get('echo_naics', [''])[0] or None)
                    payload, mime = json.dumps(result, ensure_ascii=False).encode(), 'application/json; charset=utf-8'
                elif parsed.path == '/api/epa/detail':
                    q = parse_qs(parsed.query)
                    item = detail(database, q.get('id', [''])[0])
                    if item is None:
                        self.send_error(404); return
                    payload, mime = json.dumps(item, ensure_ascii=False).encode(), 'application/json; charset=utf-8'
                elif parsed.path == '/api/epa/facilities':
                    q = parse_qs(parsed.query, keep_blank_values=True)
                    get = lambda key, default='': q.get(key, [default])[0]
                    coordinates = get('coordinates')
                    if coordinates not in ('', 'yes', 'no'):
                        raise ValueError('Invalid coordinates filter')
                    bbox = get('bbox')
                    box = tuple(float(x) for x in bbox.split(',')) if bbox else None
                    result = query(database, region=get('region') or None, name=get('q'),
                                   limit=int(get('limit', '100')), offset=int(get('offset', '0')),
                                   has_coordinates={'yes': True, 'no': False}.get(coordinates),
                                   bbox=box, status=get('status') or None, naics=get('naics') or None,
                                   manufacturing=get('manufacturing') or None, echo_naics=get('echo_naics') or None)
                    payload, mime = json.dumps(result, ensure_ascii=False).encode(), 'application/json; charset=utf-8'
                else:
                    self.send_error(404); return
                self.send_response(200)
                self.send_header('Content-Type', mime)
                self.send_header('Cache-Control', 'no-store')
                self.send_header('Content-Security-Policy', "default-src 'self'; script-src 'self' 'unsafe-inline' https://unpkg.com; style-src 'self' 'unsafe-inline' https://unpkg.com; img-src 'self' data: https://*.tile.openstreetmap.org https://unpkg.com; connect-src 'self' https://*.tile.openstreetmap.org; font-src 'self'; frame-src https://www.openstreetmap.org; frame-ancestors 'none'")
                self.send_header('X-Content-Type-Options', 'nosniff')
                self.send_header('Content-Length', str(len(payload)))
                self.end_headers(); self.wfile.write(payload)
            except (ValueError, TypeError) as exc:
                body = json.dumps({'error': str(exc)}).encode()
                self.send_response(400); self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(body))); self.end_headers(); self.wfile.write(body)
            except (FileNotFoundError, sqlite3.Error) as exc:
                body = json.dumps({'error': type(exc).__name__}).encode()
                self.send_response(503); self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(body))); self.end_headers(); self.wfile.write(body)
    return Handler


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database', type=Path, default=ROOT / 'runtime' / 'epa_facility_candidates.sqlite')
    parser.add_argument('--port', type=int, default=8765)
    args = parser.parse_args()
    if not 1024 <= args.port <= 65535:
        parser.error('port must be 1024..65535')
    if not args.database.is_file():
        parser.error('EPA database not found; run epa_auto_validation_import --apply first')
    print(f'EPA explorer: http://127.0.0.1:{args.port}/', flush=True)
    server = ThreadingHTTPServer(('127.0.0.1', args.port), handler_factory(args.database))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == '__main__':
    main()
