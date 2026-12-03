"""Read-only, evidence-preserving FRS facility/organization profile builder.

Run: python -m ingest.frs_relationship_profiles --audit
Run: python -m ingest.frs_relationship_profiles --registry-id 110071279247
Does not infer ownership or supply-chain relationships from names.
"""
import argparse
import json
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path

KINDS = ('organization', 'naics', 'sic', 'program', 'interest', 'alias')


def _open(database):
    path = Path(database).resolve()
    if not path.is_file():
        raise FileNotFoundError(str(path))
    return sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)


def _tables(db):
    return {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type IN ('table','view')")}


def _required(db):
    tables = _tables(db)
    required = {'frs_national_facility', 'frs_national_related', 'frs_national_import_log'}
    missing = required - tables
    if missing:
        raise ValueError('FRS national import not complete; missing: ' + ', '.join(sorted(missing)))
    if not db.execute('SELECT 1 FROM frs_national_import_log LIMIT 1').fetchone():
        raise ValueError('FRS national import has no completed import log')


def _items(db, registry_id, kind, limit):
    rows = db.execute('''SELECT payload_json FROM frs_national_related
        WHERE registry_id=? AND kind=? ORDER BY row_hash LIMIT ?''',
        (registry_id, kind, limit + 1)).fetchall()
    return {'rows': [json.loads(r[0]) for r in rows[:limit]], 'truncated': len(rows) > limit}


def profile(database, registry_id, limit=200):
    if not str(registry_id).isdigit() or not 1 <= limit <= 1000:
        raise ValueError('Invalid registry_id or limit')
    with closing(_open(database)) as db:
        _required(db)
        db.row_factory = sqlite3.Row
        row = db.execute('SELECT * FROM frs_national_facility WHERE registry_id=?', (str(registry_id),)).fetchone()
        if row is None:
            raise KeyError('Registry ID not found in imported FRS subset')
        facility = dict(row)
        facility.pop('source_archive_sha256', None)
        related = {kind: _items(db, str(registry_id), kind, limit) for kind in KINDS}
        organizations = related['organization']['rows']
        affiliations = dict(sorted(Counter((r.get('AFFILIATION_TYPE') or 'unspecified') for r in organizations).items()))
        return {'facility': facility, 'related': related, 'organization_affiliation_counts': affiliations,
                'note': 'FRS affiliations are reported relationships, not proof of ownership, operation, or supply contracts.'}


def audit(database):
    with closing(_open(database)) as db:
        _required(db)
        facilities = db.execute('SELECT COUNT(*) FROM frs_national_facility').fetchone()[0]
        addresses = db.execute("SELECT COUNT(*) FROM frs_national_facility WHERE TRIM(COALESCE(street,''))<>''").fetchone()[0]
        kinds = dict(db.execute('SELECT kind,COUNT(*) FROM frs_national_related GROUP BY kind').fetchall())
        unknown = sorted(set(kinds) - set(KINDS))
        orphan = db.execute('''SELECT COUNT(*) FROM frs_national_related r
            LEFT JOIN frs_national_facility f ON r.registry_id=f.registry_id
            WHERE f.registry_id IS NULL''').fetchone()[0]
        imports = db.execute('SELECT COUNT(*) FROM frs_national_import_log').fetchone()[0]
        return {'facilities': facilities, 'with_street_address': addresses,
                'related_rows_by_kind': kinds, 'orphan_related_rows': orphan,
                'unknown_kinds': unknown, 'completed_imports': imports,
                'status': 'ok' if not orphan and not unknown else 'issues_found'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database', type=Path, default=Path('runtime/epa_facility_candidates.sqlite'))
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--audit', action='store_true')
    group.add_argument('--registry-id')
    parser.add_argument('--limit', type=int, default=200)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    result = audit(args.database) if args.audit else profile(args.database, args.registry_id, args.limit)
    output = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(output + '\n', encoding='utf-8')
    print(output)


if __name__ == '__main__':
    main()
