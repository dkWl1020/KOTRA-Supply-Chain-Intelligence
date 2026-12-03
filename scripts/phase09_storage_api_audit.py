"""Read-only inventory of local SQLite stores and source-code database references."""
import argparse
import json
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

DB_SUFFIXES = {'.sqlite', '.sqlite3', '.db'}
SOURCE_SUFFIXES = {'.py', '.js', '.html'}
SOURCE_DIRS = ('api', 'ingest', 'scripts', 'web')
STORE_DIRS = ('runtime', 'data')
MAX_SOURCE_BYTES = 2_000_000
MAX_DB_FILES = 300
MAX_SOURCE_FILES = 1500
PATTERN = re.compile(r'(?i)([\w./\\-]+\.(?:sqlite3?|db))')


def inside(root, path):
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def db_inventory(path, root):
    result = {'path': path.relative_to(root).as_posix(), 'bytes': path.stat().st_size,
              'status': 'unavailable', 'tables': [], 'errors': []}
    try:
        uri = path.resolve().as_uri() + '?mode=ro&immutable=1'
        con = sqlite3.connect(uri, uri=True, timeout=2)
        try:
            con.execute('PRAGMA query_only=ON')
            rows = con.execute("SELECT name,type FROM sqlite_master WHERE type IN ('table','view') ORDER BY name").fetchall()
            result['tables'] = [{'name': name, 'type': kind} for name, kind in rows]
            result['status'] = 'ok'
            result['user_version'] = con.execute('PRAGMA user_version').fetchone()[0]
            result['selected_counts'] = {}
            for name, kind in rows:
                if kind != 'table' or name.startswith('sqlite_') or name.startswith('search_chunks_'):
                    continue
                if any(token in name.lower() for token in ('company','companies','facilit','frs','sec','issuer','organization','relationship','event','source','product')):
                    safe_name = '"' + name.replace('"', '""') + '"'
                    try:
                        result['selected_counts'][name] = con.execute('SELECT COUNT(*) FROM ' + safe_name).fetchone()[0]
                    except sqlite3.Error as exc:
                        result['errors'].append({'table': name, 'error': type(exc).__name__})
        finally:
            con.close()
    except (sqlite3.Error, OSError) as exc:
        result['errors'].append({'error': type(exc).__name__, 'message': str(exc)[:200]})
    return result


def run(root):
    root = root.resolve()
    databases = []
    skipped = []
    for directory in STORE_DIRS:
        base = root / directory
        if not base.is_dir():
            continue
        for path in sorted(base.rglob('*')):
            if path.is_symlink() or not path.is_file() or path.suffix.lower() not in DB_SUFFIXES:
                continue
            if not inside(root, path):
                skipped.append(path.name)
                continue
            if len(databases) >= MAX_DB_FILES:
                skipped.append('database_limit_reached')
                break
            databases.append(db_inventory(path, root))
    references = []
    scanned = 0
    for directory in SOURCE_DIRS:
        base = root / directory
        if not base.is_dir():
            continue
        for path in sorted(base.rglob('*')):
            if path.is_symlink() or not path.is_file() or path.suffix.lower() not in SOURCE_SUFFIXES or not inside(root, path):
                continue
            if scanned >= MAX_SOURCE_FILES:
                skipped.append('source_limit_reached')
                break
            if path.stat().st_size > MAX_SOURCE_BYTES:
                skipped.append(path.relative_to(root).as_posix() + ':oversized')
                continue
            scanned += 1
            try:
                content = path.read_text(encoding='utf-8', errors='replace')
            except OSError:
                continue
            for line_no, line in enumerate(content.splitlines(), 1):
                # Only literal filename tokens, never whole lines (may contain secrets).
                matches = sorted(set(m.group(1) for m in PATTERN.finditer(line)))
                if matches:
                    references.append({'source': path.relative_to(root).as_posix(), 'line': line_no,
                                       'database_names': [Path(m.replace('\\', '/')).name for m in matches]})
    return {'generated_at_utc': datetime.now(timezone.utc).isoformat(),
            'scope': {'storage_dirs': STORE_DIRS, 'code_dirs': SOURCE_DIRS, 'read_only': True},
            'databases': databases, 'database_count': len(databases),
            'code_files_scanned': scanned, 'literal_db_references': references,
            'skipped': skipped,
            'limitations': ['Only SQLite files under runtime/ and data/ are inspected.',
                            'Literal database filenames in source are hints, not proof of active API use.',
                            'Dynamic DB paths, external stores, ZIP archives and API behavior are not verified.',
                            'Immutable read-only SQLite snapshots may not include uncheckpointed WAL changes; stop writers for authoritative counts.']}


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--root', default='.')
    p.add_argument('--out', default='runtime/audits/phase_09_storage_api_inventory.json')
    args = p.parse_args()
    root = Path(args.root).resolve()
    output = Path(args.out)
    if not output.is_absolute():
        output = root / output
    if not inside(root, output):
        p.error('Output must be inside project root')
    report = run(root)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'database_count': report['database_count'], 'code_files_scanned': report['code_files_scanned'],
                      'references': len(report['literal_db_references']), 'report': str(output)}, ensure_ascii=False))

if __name__ == '__main__':
    main()
