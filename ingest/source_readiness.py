"""Read-only Phase 02-A source inventory; never opens a database for writing.

Run: python -m ingest.source_readiness --output runtime/source_readiness.json
"""
import argparse
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXPECTED_REGIONS = ('US-WA', 'US-OR', 'US-ID', 'US-WY', 'US-MT', 'US-AK', 'US-CA-NORTH')
EXPECTED_TABLES = {
    'epa_facility_candidates': ('candidate_id', 'name', 'region_id', 'source_url'),
    'census_acs_observations': ('year', 'county_fips', 'region_id'),
    'economic_observations': ('year', 'region_id'),
    'economic_county_observations': ('year', 'region_id'),
    'bls_historical_observations': ('year', 'region_id'),
}


def inspect_database(path, expected_table):
    """Inspect schema and coverage without creating missing SQLite files."""
    path = Path(path).resolve()
    if not path.is_file():
        return {'status': 'missing_file', 'path': str(path)}
    result = {'status': 'ok', 'path': str(path), 'tables': {}}
    with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True, timeout=15)) as db:
        for table, required in expected_table.items():
            present = db.execute('SELECT 1 FROM sqlite_master WHERE type=? AND name=?', ('table', table)).fetchone()
            if not present:
                result['tables'][table] = {'status': 'missing_table'}
                continue
            cols = [row[1] for row in db.execute(f'PRAGMA table_info("{table}")')]
            missing = sorted(set(required) - set(cols))
            info = {'status': 'schema_incomplete' if missing else 'ok', 'columns': cols,
                    'missing_required': missing, 'records': db.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]}
            if 'region_id' in cols:
                info['regions'] = dict(db.execute(f'SELECT region_id, COUNT(*) FROM "{table}" GROUP BY region_id').fetchall())
                info['unexpected_regions'] = sorted(set(info['regions']) - set(EXPECTED_REGIONS))
            result['tables'][table] = info
    return result


def audit(root=ROOT, *, epa_db=None, economic_db=None):
    root = Path(root).resolve()
    epa = Path(epa_db) if epa_db else root / 'runtime' / 'epa_facility_candidates.sqlite'
    # Economic database filename differs across versions; discover candidates but never guess a match.
    choices = [root / 'runtime' / name for name in ('kotra.sqlite', 'db.sqlite', 'kotra.db')]
    if economic_db:
        econ = Path(economic_db)
        econ_note = 'explicit'
    else:
        found = [p for p in choices if p.is_file()]
        econ = found[0] if len(found) == 1 else None
        econ_note = 'auto_single_match' if econ else ('ambiguous' if found else 'not_found')
    result = {'generated_at': datetime.now(timezone.utc).isoformat(), 'mode': 'read_only',
              'regions': list(EXPECTED_REGIONS),
              'epa': inspect_database(epa, {'epa_facility_candidates': EXPECTED_TABLES['epa_facility_candidates']}),
              'economic_db_discovery': econ_note,
              'economic': inspect_database(econ, {k: v for k, v in EXPECTED_TABLES.items() if k != 'epa_facility_candidates'}) if econ else {'status': 'not_inspected'},
              'collection_priorities': [
                  {'source': 'EPA FRS/ECHO', 'goal': 'official IDs, NAICS, address, facility attributes', 'status': 'not_yet_enriched'},
                  {'source': 'Census CBP', 'goal': 'county/industry establishment counts, employment, payroll', 'status': 'not_yet_collected'},
                  {'source': 'company disclosures', 'goal': 'evidence-backed company/facility links', 'status': 'not_yet_collected'},
              ],
              'note': 'Schema and counts only; neither source accuracy nor manufacturing activity is verified.'}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=ROOT)
    parser.add_argument('--epa-db', type=Path)
    parser.add_argument('--economic-db', type=Path)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    report = audit(args.root, epa_db=args.epa_db, economic_db=args.economic_db)
    serialized = json.dumps(report, ensure_ascii=False, indent=2) + '\n'
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(serialized, encoding='utf-8')
        print(f'Report saved: {args.output}')
    else:
        print(serialized)


if __name__ == '__main__':
    main()
