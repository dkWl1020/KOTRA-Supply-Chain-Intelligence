"""Read-only coverage inventory for FRS/SEC company profile sources."""
import argparse
from contextlib import closing
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3

TABLES = {
    'company_candidate_catalog': ['display_name', 'states_json', 'industry_codes_json', 'curated_company_ids_json'],
    'company_identity_candidates': ['display_name', 'candidate_type', 'states_json', 'industries_json'],
    'company_identity_official_evidence': ['source_url', 'official_name', 'identifier'],
    'company_sec_issuers': ['official_name', 'ticker', 'source_url'],
    'company_sec_profiles': ['profile_json', 'source_url'],
    'company_sec_match_review': ['group_id', 'cik', 'review_status'],
    'company_sec_profile_evidence': ['group_id', 'cik', 'source_url'],
    'company_facility_mart': [],
}
# Match the normalized snake_case keys stored by company_sec_profiles.py.
# Count meaningful values, not merely the presence of JSON keys.
PROFILE_FIELDS = [
    'cik', 'name', 'sic', 'sic_description', 'entity_type',
    'state_of_incorporation', 'tickers', 'business_address',
    'mailing_address', 'former_names', 'description', 'website',
]


def has_value(value):
    if value is None or isinstance(value, bool):
        return False
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, (list, tuple)):
        return any(has_value(item) for item in value)
    if isinstance(value, dict):
        return any(has_value(item) for item in value.values())
    return True

def audit(db_path):
    path = Path(db_path).resolve()
    if not path.is_file():
        raise FileNotFoundError(path)
    result = {'generated_at_utc': datetime.now(timezone.utc).isoformat(), 'db_file': path.name,
              'mode': 'read_only', 'tables': {}, 'sec_profile_fields': {}, 'match_statuses': {},
              'warnings': ['FRS name groups are not verified companies; SEC matches are candidates, not confirmed identity.']}
    with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)) as conn:
        existing = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        for table, fields in TABLES.items():
            if table not in existing:
                result['tables'][table] = {'present': False}
                continue
            cols = {r[1] for r in conn.execute('PRAGMA table_info("' + table + '")')}
            total = conn.execute('SELECT COUNT(*) FROM "' + table + '"').fetchone()[0]
            entry = {'present': True, 'rows': total, 'field_coverage': {}}
            for field in fields:
                if field not in cols:
                    entry['field_coverage'][field] = {'available': False}
                    continue
                count = conn.execute('SELECT COUNT(*) FROM "' + table + '" WHERE "' + field + '" IS NOT NULL AND TRIM(CAST("' + field + '" AS TEXT)) NOT IN (\'\', \'[]\', \'{}\', \'null\')').fetchone()[0]
                entry['field_coverage'][field] = {'available': True, 'populated': count, 'total': total, 'percent': round(count * 100 / total, 2) if total else None}
            result['tables'][table] = entry
        if 'company_sec_match_review' in existing:
            cols = {r[1] for r in conn.execute('PRAGMA table_info(company_sec_match_review)')}
            if 'review_status' in cols:
                result['match_statuses'] = dict(conn.execute('SELECT COALESCE(review_status, "<NULL>"), COUNT(*) FROM company_sec_match_review GROUP BY review_status'))
        if 'company_sec_profiles' in existing:
            cols = {r[1] for r in conn.execute('PRAGMA table_info(company_sec_profiles)')}
            if 'profile_json' in cols:
                counts = {f: 0 for f in PROFILE_FIELDS}
                valid = 0
                invalid = 0
                for (raw,) in conn.execute('SELECT profile_json FROM company_sec_profiles'):
                    try:
                        obj = json.loads(raw)
                        if not isinstance(obj, dict):
                            raise ValueError('not object')
                        valid += 1
                        for f in PROFILE_FIELDS:
                            v = obj.get(f)
                            if has_value(v):
                                counts[f] += 1
                    except (ValueError, TypeError):
                        invalid += 1
                result['sec_profile_fields'] = {'valid_json': valid, 'invalid_json': invalid, 'fields': {f: {'populated': n, 'percent_of_valid': round(n * 100 / valid, 2) if valid else None} for f, n in counts.items()}}
    return result

def main():
    p = argparse.ArgumentParser()
    p.add_argument('--db', default='runtime/epa_facility_candidates.sqlite')
    p.add_argument('--out', default='runtime/audits/phase_10a_company_coverage.json')
    a = p.parse_args()
    report = audit(a.db)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'report': str(out), 'tables': len(report['tables']), 'read_only': True}))

if __name__ == '__main__':
    main()
