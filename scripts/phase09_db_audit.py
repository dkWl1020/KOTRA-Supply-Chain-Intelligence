"""Read-only SQLite inventory for KOTRA Phase 09; exports aggregates, not records."""
import argparse
import csv
import datetime as dt
import json
import sqlite3
from pathlib import Path


def quote_ident(value):
    return '"' + value.replace('"', '""') + '"'


def audit(db_path):
    path = Path(db_path).resolve()
    if not path.is_file():
        raise FileNotFoundError(f"Database not found: {path}")
    # SQLite URI mode=ro prevents accidental writes; query_only is defense in depth.
    uri = path.as_uri() + '?mode=ro'
    conn = sqlite3.connect(uri, uri=True, timeout=10)
    try:
        conn.execute('PRAGMA query_only=ON')
        conn.execute('PRAGMA busy_timeout=10000')
        tables = conn.execute("SELECT name, type FROM sqlite_master WHERE type IN ('table','view') AND name NOT LIKE 'sqlite_%' ORDER BY name").fetchall()
        results = []
        for name, kind in tables:
            cols = conn.execute(f'PRAGMA table_info({quote_ident(name)})').fetchall()
            fields = [c[1] for c in cols]
            row = {'table': name, 'kind': kind, 'columns': len(fields), 'column_names': fields, 'rows': None, 'error': None}
            try:
                row['rows'] = conn.execute(f'SELECT COUNT(*) FROM {quote_ident(name)}').fetchone()[0]
            except sqlite3.DatabaseError as exc:
                row['error'] = type(exc).__name__ + ': ' + str(exc)[:160]
            results.append(row)
        fk = conn.execute('PRAGMA foreign_key_check').fetchmany(1001)
        integrity = conn.execute('PRAGMA quick_check(1)').fetchone()[0]
        return {'generated_at_utc': dt.datetime.now(dt.timezone.utc).isoformat(),
                'database_file': path.name, 'database_bytes': path.stat().st_size,
                'table_count': sum(r['kind'] == 'table' for r in results),
                'view_count': sum(r['kind'] == 'view' for r in results),
                'foreign_key_violations_sample_count': min(len(fk), 1000),
                'foreign_key_violations_truncated': len(fk) > 1000,
                'quick_check': integrity, 'objects': results,
                'limitations': ['Counts are physical rows, not validated companies or supply-chain links.',
                                'FTS/shadow tables may be included; do not sum all table counts.',
                                'This audit does not verify source freshness, entity identity, or UI/API behavior.']}
    finally:
        conn.close()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--db', default='runtime/kotra.sqlite')
    p.add_argument('--out', default='runtime/audits/phase_09_db_inventory.json')
    args = p.parse_args()
    result = audit(args.db)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'report': str(out), 'tables': result['table_count'], 'views': result['view_count'], 'quick_check': result['quick_check'], 'foreign_key_violations_sample_count': result['foreign_key_violations_sample_count']}, ensure_ascii=False))
    if result['quick_check'] != 'ok' or result['foreign_key_violations_sample_count']:
        raise SystemExit(2)


if __name__ == '__main__':
    main()
