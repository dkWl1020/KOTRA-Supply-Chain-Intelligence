"""Read-only user-facing organization search and FRS facility drilldown."""
import json
import re
from contextlib import closing
from pathlib import Path
import sqlite3

DEFAULT_DB = Path('runtime/epa_facility_candidates.sqlite')
FRS_URL = 'https://ofmpub.epa.gov/frs_public2/fii_query_detail.disp_program_facility?p_registry_id='


def _open(path):
    path = Path(path).resolve()
    if not path.is_file():
        raise FileNotFoundError(path)
    return sqlite3.connect(path.as_uri() + '?mode=ro', uri=True, timeout=10)


def _check(db):
    tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    needed = {'company_candidate_catalog', 'frs_organization_links', 'frs_national_facility'}
    if needed - tables:
        raise ValueError('Company catalog not built; run company_catalog_expansion --apply')


def _like(value):
    return '%' + value.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_') + '%'


def search(database=DEFAULT_DB, *, q='', state='', naics='', limit=30, offset=0):
    if not isinstance(q, str) or len(q) > 160 or not isinstance(state, str) or not isinstance(naics, str):
        raise ValueError('Invalid search')
    if state and not re.fullmatch('[A-Za-z]{2}', state):
        raise ValueError('Invalid state')
    if naics and not re.fullmatch(r'\d{2,6}', naics):
        raise ValueError('Invalid NAICS')
    if type(limit) is not int or not 1 <= limit <= 100 or type(offset) is not int or not 0 <= offset <= 1000000:
        raise ValueError('Invalid pagination')
    clauses, args = [], []
    if q.strip():
        clauses.append("display_name LIKE ? ESCAPE '\\' COLLATE NOCASE")
        args.append(_like(q.strip()))
    if state:
        clauses.append('EXISTS (SELECT 1 FROM json_each(states_json) WHERE value=?)')
        args.append(state.upper())
    if naics:
        clauses.append('EXISTS (SELECT 1 FROM json_each(industry_codes_json) WHERE value LIKE ?)')
        args.append(naics + '%')
    where = ' WHERE ' + ' AND '.join(clauses) if clauses else ''
    with closing(_open(database)) as db:
        _check(db)
        total = db.execute('SELECT COUNT(*) FROM company_candidate_catalog' + where, args).fetchone()[0]
        records = db.execute('SELECT group_id,display_name,facility_count,states_json,industry_codes_json FROM company_candidate_catalog' + where + ' ORDER BY facility_count DESC,display_name COLLATE NOCASE,group_id LIMIT ? OFFSET ?', args + [limit,offset]).fetchall()
    return {'total': total, 'limit': limit, 'offset': offset, 'rows': [{'group_id': r[0], 'name': r[1], 'facilities': r[2], 'states': json.loads(r[3]), 'naics': json.loads(r[4])} for r in records]}


def detail(database=DEFAULT_DB, group_id='', *, limit=100, offset=0):
    if not isinstance(group_id, str) or not re.fullmatch(r'FRS-NAME-[0-9a-f]{20}', group_id):
        raise ValueError('Invalid organization ID')
    if type(limit) is not int or not 1 <= limit <= 100 or type(offset) is not int or not 0 <= offset <= 1000000:
        raise ValueError('Invalid pagination')
    with closing(_open(database)) as db:
        _check(db)
        row = db.execute('SELECT display_name,facility_count,states_json,industry_codes_json,reported_roles_json FROM company_candidate_catalog WHERE group_id=?', (group_id,)).fetchone()
        if row is None:
            return None
        total = db.execute('SELECT COUNT(DISTINCT registry_id) FROM frs_organization_links WHERE group_id=?', (group_id,)).fetchone()[0]
        facilities = db.execute('''SELECT DISTINCT l.registry_id, f.primary_name, f.street, f.city, f.state
            FROM frs_organization_links l LEFT JOIN frs_national_facility f ON f.registry_id=l.registry_id
            WHERE l.group_id=? ORDER BY f.state,f.city,f.primary_name,l.registry_id LIMIT ? OFFSET ?''', (group_id,limit,offset)).fetchall()
        # SEC links are review candidates, never confirmed legal-entity matches.
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        sec_candidates = []
        if {'company_sec_match_review', 'company_sec_issuers'}.issubset(tables):
            sec_rows = db.execute('''SELECT m.cik, i.official_name, m.review_status,
                p.profile_json, p.source_url
                FROM company_sec_match_review m
                JOIN company_sec_issuers i ON i.cik=m.cik
                LEFT JOIN company_sec_profiles p ON p.cik=m.cik
                WHERE m.group_id=? ORDER BY m.cik LIMIT 25''', (group_id,)).fetchall() if 'company_sec_profiles' in tables else db.execute('''SELECT m.cik,i.official_name,m.review_status,NULL,NULL
                FROM company_sec_match_review m JOIN company_sec_issuers i ON i.cik=m.cik
                WHERE m.group_id=? ORDER BY m.cik LIMIT 25''', (group_id,)).fetchall()
            for cik, official_name, review_status, raw, source_url in sec_rows:
                profile = {}
                if raw:
                    try:
                        parsed = json.loads(raw)
                        if isinstance(parsed, dict) and str(parsed.get('cik', '')).zfill(10) == str(cik).zfill(10):
                            profile = parsed
                    except (ValueError, TypeError):
                        pass
                sec_candidates.append({
                    'cik': str(cik).zfill(10), 'official_name': official_name,
                    'review_status': review_status, 'identity_confirmed': False,
                    'sic': profile.get('sic'), 'sic_description': profile.get('sic_description'),
                    'entity_type': profile.get('entity_type'),
                    'business_address': profile.get('business_address'),
                    'former_names': profile.get('former_names'),
                    'source_url': source_url,
                    'note': 'SEC issuer candidate only; not a verified match to this FRS name group.'
                })
        roles = db.execute('''SELECT affiliation_type, COUNT(DISTINCT registry_id) FROM frs_organization_links
            WHERE group_id=? AND affiliation_type IS NOT NULL AND affiliation_type!='' GROUP BY affiliation_type ORDER BY COUNT(DISTINCT registry_id) DESC,affiliation_type''', (group_id,)).fetchall()
    return {'group_id': group_id, 'name': row[0], 'facility_count': row[1], 'states': json.loads(row[2]), 'naics': json.loads(row[3]), 'facility_total': total, 'facility_offset': offset, 'facilities': [{'registry_id': r[0], 'name': r[1] or '', 'street': r[2] or '', 'city': r[3] or '', 'state': r[4] or '', 'source_url': FRS_URL + r[0]} for r in facilities], 'reported_relationships': [{'type': r[0], 'facilities': r[1]} for r in roles], 'sec_candidates': sec_candidates, 'source': 'U.S. EPA Facility Registry Service (FRS)', 'note': 'FRS-reported organization associations, not independently established ownership or supply relationships.'}
