"""Import an official EPA FRS facility export using exact Registry IDs.

Read-only by default. No guessed owner relationships; operator labels are
FRS-reported names, not verified corporate ownership. Accepts full CSV exports.
"""
import argparse
import csv
import hashlib
import json
import re
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path

COLUMNS = {
    'registry_id': ('REGISTRY_ID', 'REGISTRYID', 'FRS_ID', 'EPA_REGISTRY_ID'),
    'name': ('PRIMARY_NAME', 'FACILITY_NAME', 'SITE_NAME'),
    'street': ('LOCATION_ADDRESS', 'STREET_ADDRESS', 'ADDRESS', 'LOCATION_STREET'),
    'city': ('CITY_NAME', 'CITY', 'LOCATION_CITY'),
    'state': ('STATE_CODE', 'STATE', 'LOCATION_STATE'),
    'postal': ('POSTAL_CODE', 'ZIP_CODE', 'ZIP'),
    'county': ('COUNTY_NAME', 'COUNTY'),
}
DDL = '''CREATE TABLE IF NOT EXISTS epa_frs_enrichment (
 candidate_id TEXT PRIMARY KEY,
 registry_id TEXT NOT NULL,
 reported_name TEXT,
 street TEXT, city TEXT, state TEXT, postal TEXT, county TEXT,
 source_url TEXT NOT NULL, source_sha256 TEXT NOT NULL,
 FOREIGN KEY(candidate_id) REFERENCES epa_facility_candidates(candidate_id)
)'''
INDEX = 'CREATE INDEX IF NOT EXISTS idx_frs_enrichment_registry ON epa_frs_enrichment(registry_id)'
VIEW = '''CREATE VIEW IF NOT EXISTS epa_frs_facility_profile AS
 SELECT c.candidate_id,c.name,c.region_id,c.latitude,c.longitude,
 f.registry_id,f.reported_name,f.street,f.city,f.state,f.postal,f.county,
 f.source_url AS frs_source_url,
 k.naics_primary,k.sector
 FROM epa_facility_candidates c
 LEFT JOIN epa_frs_enrichment f ON f.candidate_id=c.candidate_id
 LEFT JOIN epa_facility_classification k ON k.candidate_id=c.candidate_id'''


def _field(fieldnames, candidates):
    by_upper = {str(x).strip().upper(): x for x in fieldnames if x}
    return next((by_upper[x] for x in candidates if x in by_upper), None)


def _clean(value):
    return ' '.join(str(value or '').split()).strip()


def _registry(value):
    value = _clean(value)
    return value if re.fullmatch(r'\d{8,15}', value) else None


def _read_csv(path):
    with path.open('r', encoding='utf-8-sig', newline='') as fh:
        reader = csv.DictReader(fh)
        names = reader.fieldnames or []
        mapping = {k: _field(names, aliases) for k, aliases in COLUMNS.items()}
        if not mapping['registry_id']:
            raise ValueError('FRS CSV requires a recognized Registry ID column')
        records = defaultdict(list)
        invalid = 0
        for row in reader:
            if None in row:
                raise ValueError('Malformed FRS CSV: extra fields')
            rid = _registry(row.get(mapping['registry_id']))
            if not rid:
                invalid += 1
                continue
            values = {k: _clean(row.get(v)) if v else '' for k, v in mapping.items()}
            records[rid].append(values)
    return records, invalid


def _score(row):
    return sum(bool(row[k]) for k in ('street', 'city', 'state', 'postal', 'county', 'name'))


def _canonical(rows):
    """Only combine duplicate Registry ID rows if nonempty fields do not conflict."""
    chosen = max(rows, key=_score).copy()
    for row in rows:
        for key in ('name', 'street', 'city', 'state', 'postal', 'county'):
            if chosen[key] and row[key] and chosen[key].casefold() != row[key].casefold():
                return None
            if not chosen[key]:
                chosen[key] = row[key]
    return chosen


def prepare(database, reference):
    dbpath = Path(database).resolve()
    refpath = Path(reference).resolve()
    if not dbpath.is_file():
        raise FileNotFoundError(dbpath)
    if not refpath.is_file():
        raise FileNotFoundError(refpath)
    source_sha = hashlib.sha256(refpath.read_bytes()).hexdigest()
    frs, invalid = _read_csv(refpath)
    with closing(sqlite3.connect(dbpath.as_uri() + '?mode=ro', uri=True)) as db:
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not {'epa_facility_candidates', 'epa_facility_metadata'} <= tables:
            raise ValueError('EPA candidates and metadata must be imported first')
        candidates = db.execute('''SELECT c.candidate_id,m.registry_id
            FROM epa_facility_candidates c
            LEFT JOIN epa_facility_metadata m ON m.candidate_id=c.candidate_id''').fetchall()
    existing_ids = Counter(_registry(rid) for _, rid in candidates if _registry(rid))
    result = []
    stats = Counter()
    for cid, raw_id in candidates:
        rid = _registry(raw_id)
        if not rid:
            stats['missing_registry_id'] += 1
            continue
        if existing_ids[rid] > 1:
            stats['duplicate_candidate_registry_id'] += 1
            continue
        entries = frs.get(rid)
        if not entries:
            stats['unmatched'] += 1
            continue
        row = _canonical(entries)
        if row is None:
            stats['conflicting_frs_rows'] += 1
            continue
        result.append((cid, rid, row['name'], row['street'], row['city'], row['state'],
                       row['postal'], row['county'], 'https://www.epa.gov/frs', source_sha))
        stats['matched'] += 1
        if row['street'] or row['city']:
            stats['with_address'] += 1
        if row['name']:
            stats['with_reported_name'] += 1
    report = {'candidates': len(candidates), 'frs_registry_ids': len(frs),
              'invalid_frs_rows': invalid, 'source_sha256': source_sha,
              'matched': stats['matched'], 'with_address': stats['with_address'],
              'with_reported_name': stats['with_reported_name'],
              'unmatched': stats['unmatched'],
              'missing_registry_id': stats['missing_registry_id'],
              'duplicate_candidate_registry_id': stats['duplicate_candidate_registry_id'],
              'conflicting_frs_rows': stats['conflicting_frs_rows'],
              'note': 'FRS reported names are not confirmed operators or corporate ownership.'}
    return result, report


def run(database, reference, apply=False):
    rows, report = prepare(database, reference)
    report['mode'] = 'apply' if apply else 'dry-run'
    if apply:
        with closing(sqlite3.connect(Path(database).resolve())) as db:
            with db:
                db.execute(DDL)
                db.execute(INDEX)
                db.executemany('''INSERT INTO epa_frs_enrichment VALUES (?,?,?,?,?,?,?,?,?,?)
                    ON CONFLICT(candidate_id) DO UPDATE SET
                    registry_id=excluded.registry_id,reported_name=excluded.reported_name,
                    street=excluded.street,city=excluded.city,state=excluded.state,
                    postal=excluded.postal,county=excluded.county,
                    source_url=excluded.source_url,source_sha256=excluded.source_sha256''', rows)
                db.execute(VIEW)
        report['status'] = 'imported'
    else:
        report['status'] = 'ready'
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database', type=Path, default=Path('runtime/epa_facility_candidates.sqlite'))
    parser.add_argument('--reference', type=Path, required=True, help='Official FRS CSV export')
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    result = run(args.database, args.reference, args.apply)
    data = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(data + '\n', encoding='utf-8')
    print(data)


if __name__ == '__main__':
    main()
