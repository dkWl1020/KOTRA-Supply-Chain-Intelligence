"""Read-only source-level API and web data-connection inventory.

This does not claim that an endpoint works or a DB is queried at runtime.
"""
import argparse
import ast
import json
import re
from datetime import datetime, timezone
from pathlib import Path

DB_NAMES = ('kotra.sqlite', 'epa_facility_candidates.sqlite', 'raw_imports.sqlite')
URL_RE = re.compile(r'''(?:(?:["'`])(/api/[a-zA-Z0-9_/${}?&=.%:+-]+))''')
HTTP_RE = re.compile(r'''\b(?:fetch|XMLHttpRequest|axios|httpGet|apiFetch)\s*\(''')
ROUTE_RE = re.compile(r'''(?:self\.path|parsed\.path|url\.path|path|route)\s*(?:==|\.startswith\(|\.endswith\(|\bin\b)\s*[\(\s]*["'](/api/[^"']+)''')
DB_TOKEN_RE = re.compile(r'''\b(?:connect|open_db|db_path|database|sqlite3|attach)\b''', re.I)


def scan(root):
    root = Path(root).resolve()
    records = []
    for folder in ('api', 'ingest', 'scripts', 'web'):
        d = root / folder
        if not d.is_dir():
            continue
        for p in sorted(d.rglob('*')):
            if not p.is_file() or p.suffix.lower() not in ('.py', '.js', '.html'):
                continue
            if p.stat().st_size > 2_000_000:
                continue
            rel = p.relative_to(root).as_posix()
            try:
                content = p.read_text(encoding='utf-8-sig')
            except (OSError, UnicodeError):
                continue
            refs = []
            for n, line in enumerate(content.splitlines(), 1):
                routes = sorted(set(URL_RE.findall(line) + ROUTE_RE.findall(line)))
                dbs = [db for db in DB_NAMES if db in line]
                if routes or dbs or (DB_TOKEN_RE.search(line) and ('.py' == p.suffix)):
                    refs.append({'line': n, 'routes': routes, 'database_names': dbs,
                                 'db_operation_hint': bool(DB_TOKEN_RE.search(line)),
                                 'http_call_hint': bool(HTTP_RE.search(line))})
            if refs:
                records.append({'file': rel, 'references': refs})
    frontend = {}
    backend = {}
    for f in records:
        for r in f['references']:
            for url in r['routes']:
                item = {'file': f['file'], 'line': r['line']}
                if f['file'].startswith('web/'):
                    frontend.setdefault(url, []).append(item)
                elif f['file'].startswith('api/'):
                    backend.setdefault(url, []).append(item)
    return {
        'generated_at_utc': datetime.now(timezone.utc).isoformat(),
        'scope': {'root': '.', 'mode': 'read_only_static_source_scan', 'folders': ['api','ingest','scripts','web']},
        'files_with_references': len(records),
        'frontend_api_url_literals': frontend,
        'backend_api_route_literals': backend,
        'frontend_urls_without_matching_backend_literal': sorted(set(frontend) - set(backend)),
        'backend_urls_without_matching_frontend_literal': sorted(set(backend) - set(frontend)),
        'source_references': records,
        'limitations': [
            'Static string matching only; dynamically constructed URLs and router dispatch may be missed.',
            'A URL mismatch is a review candidate, not proof of a broken endpoint.',
            'Database names in code do not establish runtime DB usage or data coverage.',
            'No HTTP calls, SQL queries, or writes to existing databases are performed.',
            'Runtime endpoint behavior and data completeness require a separate live API test.'
        ]
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', default='.')
    parser.add_argument('--out', default='runtime/audits/phase_09c_api_connection_inventory.json')
    args = parser.parse_args()
    result = scan(args.root)
    output = Path(args.out)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'report': str(output), 'files_with_references': result['files_with_references'], 'frontend_url_count': len(result['frontend_api_url_literals']), 'backend_url_count': len(result['backend_api_route_literals'])}, ensure_ascii=False))


if __name__ == '__main__':
    main()
