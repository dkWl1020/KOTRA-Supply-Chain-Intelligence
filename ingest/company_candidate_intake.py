"""Validate externally researched company/facility candidates without modifying curated CSVs.

Input CSV is a research queue, not a trusted feed. Run:
python -m ingest.company_candidate_intake --input candidates.csv --output runtime/company_candidates_review.json
"""
import argparse
import csv
import json
import math
import re
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit

FIELDS = {'candidate_id', 'record_type', 'name', 'region_id', 'source_url', 'source_title', 'source_publisher', 'evidence_excerpt'}
OPTIONAL = {'company_website', 'operator_company_id', 'owner_company_id', 'latitude', 'longitude', 'address'}
# Source-specific plural labels are accepted at intake, not in curated tables.
RECORD_TYPE_ALIASES = {'company': 'company', 'companies': 'company',
                       'facility': 'facility', 'facilities': 'facility'}


def _read(path, required):
    with Path(path).open(encoding='utf-8-sig', newline='') as stream:
        reader = csv.DictReader(stream)
        headers = reader.fieldnames or []
        if len(headers) != len(set(headers)) or not required <= set(headers):
            raise ValueError(f'Invalid CSV columns in {Path(path).name}: {sorted(required - set(headers))}')
        rows = list(reader)
    if any(None in row or any(v is None for v in row.values()) for row in rows):
        raise ValueError('Malformed CSV row')
    return rows


def _url(value):
    try:
        parsed = urlsplit(value)
        return parsed.scheme in ('http', 'https') and bool(parsed.hostname) and not any(c.isspace() for c in value)
    except ValueError:
        return False


def _key(value):
    return re.sub(r'[^a-z0-9]', '', value.casefold())


def review(root, input_path, example_limit=100):
    if type(example_limit) is not int or not 1 <= example_limit <= 1000:
        raise ValueError('example_limit must be 1..1000')
    root = Path(root)
    companies = _read(root / 'data/companies.csv', {'company_id', 'name_en'})
    facilities = _read(root / 'data/facilities.csv', {'facility_id', 'facility_name', 'region_id'})
    regions = _read(root / 'data/regions.csv', {'region_id'})
    candidates = _read(input_path, FIELDS)
    company_ids = {r['company_id'] for r in companies}
    allowed_regions = {r['region_id'] for r in regions if r['region_id'] in {'US-WA', 'US-OR', 'US-ID', 'US-WY', 'US-MT', 'US-AK', 'US-CA-NORTH'}}
    company_names = {}
    for row in companies:
        company_names.setdefault(_key(row['name_en']), []).append(row['company_id'])
    facility_names = {}
    for row in facilities:
        facility_names.setdefault((_key(row['facility_name']), row['region_id']), []).append(row['facility_id'])
    ids = Counter(r['candidate_id'].strip() for r in candidates)
    results = []
    for row in candidates:
        cid = row['candidate_id'].strip()
        raw_kind = row['record_type'].strip().lower()
        kind = RECORD_TYPE_ALIASES.get(raw_kind, raw_kind)
        name = row['name'].strip()
        region = row['region_id'].strip()
        reasons = []
        matches = []
        if not cid or ids[cid] != 1:
            reasons.append('missing_or_duplicate_candidate_id')
        if kind not in ('company', 'facility'):
            reasons.append('invalid_record_type')
        if not name:
            reasons.append('missing_name')
        if region not in allowed_regions:
            reasons.append('invalid_project_region')
        if not _url(row['source_url'].strip()):
            reasons.append('invalid_source_url')
        for field in ('source_title', 'source_publisher', 'evidence_excerpt'):
            if not row[field].strip():
                reasons.append('missing_' + field)
        if kind == 'company':
            matches = company_names.get(_key(name), []) if name else []
        elif kind == 'facility':
            matches = facility_names.get((_key(name), region), []) if name else []
            for field in ('operator_company_id', 'owner_company_id'):
                value = row.get(field, '').strip()
                if value and value not in company_ids:
                    reasons.append('unknown_' + field)
            lat, lon = row.get('latitude', '').strip(), row.get('longitude', '').strip()
            if bool(lat) != bool(lon):
                reasons.append('partial_coordinates')
            elif lat:
                try:
                    a, b = float(lat), float(lon)
                    if not (math.isfinite(a) and math.isfinite(b) and -90 <= a <= 90 and -180 <= b <= 180):
                        reasons.append('invalid_coordinates')
                except ValueError:
                    reasons.append('invalid_coordinates')
        if matches:
            reasons.append('possible_existing_record')
        results.append({'candidate_id': cid, 'record_type': kind, 'name': name,
                        'region_id': region, 'status': 'needs_correction' if any(x != 'possible_existing_record' for x in reasons) else 'needs_review',
                        'reasons': reasons, 'possible_matches': matches,
                        'source_url': row['source_url'].strip()})
    return {'mode': 'read_only', 'candidate_count': len(results),
            'schema_valid_count': sum(r['status'] == 'needs_review' for r in results),
            'verified_count': 0,
            'status_counts': dict(Counter(r['status'] for r in results)),
            'candidates': results[:example_limit], 'truncated': len(results) > example_limit,
            'note': 'Schema-valid means needs_review, NOT verified. EPA listing and NAICS search alone do not establish a manufacturing plant or operator. No files were changed.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--example-limit', type=int, default=100)
    args = parser.parse_args()
    report = review(args.root, args.input, args.example_limit)
    rendered = json.dumps(report, ensure_ascii=False, indent=2) + '\n'
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding='utf-8')
        print(f'Report saved: {args.output}')
    else:
        print(rendered, end='')


if __name__ == '__main__':
    main()
