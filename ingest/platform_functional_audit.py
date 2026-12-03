"""G0 follow-up: read-only evidence inventory, not a functional certification."""
import argparse
import ast
from contextlib import closing
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sqlite3

DOMAINS = {
    'facility_registry': {'modules': ['ingest.epa_facility_platform', 'ingest.facility_unified_mart', 'ingest.unified_search_db'], 'tables': ['epa_facility_candidates', 'facility_unified_mart', 'unified_search_facility']},
    'companies': {'modules': ['ingest.company_facility_unification', 'ingest.frs_company_intelligence'], 'tables': ['companies', 'frs_organization_links', 'curated_frs_match_candidates']},
    'industry_economy': {'modules': ['api.industry_dashboard', 'api.industry_cbp'], 'tables': ['cbp_county_industry', 'bls_historical_observations', 'economic_observations']},
    'supply_chain': {'modules': ['api.services', 'api.server'], 'tables': ['relationships', 'routes', 'route_segments', 'relationship_routes']},
    'events_risks': {'modules': ['api.services', 'ingest.feeds'], 'tables': ['events', 'alerts', 'regulations', 'event_impacts', 'watchlists']},
    'reports': {'modules': ['api.services', 'api.server'], 'tables': ['reports', 'review_history', 'analysis_runs']},
    'operations': {'modules': ['api.store', 'ingest.platform_inventory'], 'tables': ['ingestion_runs', 'collection_sources', 'users_roles']},
}


def inspect_python(root, dotted):
    path = root / (dotted.replace('.', '/') + '.py')
    if not path.is_file():
        return {'path': path.relative_to(root).as_posix(), 'status': 'missing'}
    try:
        tree = ast.parse(path.read_text(encoding='utf-8-sig'), filename=str(path))
    except (SyntaxError, UnicodeError) as exc:
        return {'path': path.relative_to(root).as_posix(), 'status': 'parse_error', 'error': type(exc).__name__}
    functions = [node.name for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))]
    methods = {node.name: [n.name for n in node.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))] for node in tree.body if isinstance(node, ast.ClassDef)}
    return {'path': path.relative_to(root).as_posix(), 'status': 'parsed', 'functions': functions, 'classes': methods}


def inspect_db(path, requested):
    result = {'path': path.name, 'exists': path.is_file(), 'tables': {}, 'integrity': 'not_checked'}
    if not path.is_file():
        return result
    try:
        with closing(sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True, timeout=20)) as conn:
            conn.execute('PRAGMA query_only=ON')
            names = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
            for name in sorted(requested):
                if name not in names:
                    result['tables'][name] = {'status': 'missing'}
                    continue
                try:
                    # Identifiers come only from the database schema, not user input.
                    quoted = '"' + name.replace('"', '""') + '"'
                    count = conn.execute('SELECT COUNT(*) FROM ' + quoted).fetchone()[0]
                    result['tables'][name] = {'status': 'counted', 'rows': count}
                except sqlite3.Error as exc:
                    result['tables'][name] = {'status': 'query_error', 'error': type(exc).__name__}
    except sqlite3.Error as exc:
        result['error'] = type(exc).__name__
    return result


def discover_routes(root):
    output = []
    for relative in ('api/server.py', 'ingest/epa_facility_platform.py'):
        path = root / relative
        if not path.is_file():
            continue
        source = path.read_text(encoding='utf-8-sig')
        # Heuristic evidence only: string paths can be dead code or examples.
        candidates = sorted(set(re.findall(r"['\"](/(?:api/)?[A-Za-z0-9_/?=&.{}:-]+)['\"]", source)))
        output.append({'path': relative, 'path_literals': candidates[:100], 'status': 'static_only'})
    return output


def run(root, database_paths):
    root = Path(root).resolve()
    modules = sorted({m for item in DOMAINS.values() for m in item['modules']})
    all_tables = {t for item in DOMAINS.values() for t in item['tables']}
    sources = {m: inspect_python(root, m) for m in modules}
    databases = [inspect_db(root / p, all_tables) for p in database_paths]
    domains = {}
    for domain, spec in DOMAINS.items():
        present = [m for m in spec['modules'] if sources[m]['status'] == 'parsed']
        table_counts = {}
        for db in databases:
            for table in spec['tables']:
                data = db['tables'].get(table)
                if data and data['status'] == 'counted':
                    table_counts.setdefault(table, []).append({'database': db['path'], 'rows': data['rows']})
        domains[domain] = {'code_modules_found': present, 'code_modules_missing': [m for m in spec['modules'] if m not in present], 'table_counts': table_counts, 'status': 'evidence_only_not_functionally_verified'}
    return {'generated_at': datetime.now(timezone.utc).isoformat(), 'mode': 'read_only', 'assessment': 'static_and_counts_only', 'sources': sources, 'databases': databases, 'routes': discover_routes(root), 'domains': domains, 'next_checks': ['Run unit tests and record exit codes', 'Perform HTTP smoke tests on a running local server', 'Check row provenance, demo flags, and date freshness', 'Validate supply-chain relationships against evidence', 'Visually inspect browser workflows']}


def markdown(report):
    lines = ['# KOTRA G0 기능·데이터 후속 감사', '', '이 문서는 코드·스키마·레코드 수에 대한 읽기 전용 증거 목록이다. 기능 정상 동작, 정확성, 완성도는 판정하지 않는다.', '', '## 기능 영역', '', '| 영역 | 발견된 모듈 | DB 데이터 테이블 | 판정 |', '|---|---:|---:|---|']
    for name, data in report['domains'].items():
        lines.append(f"| {name} | {len(data['code_modules_found'])} | {len(data['table_counts'])} | 미검증 |")
    lines.extend(['', '## 데이터 테이블별 행 수', ''])
    for db in report['databases']:
        lines.append('### ' + db['path'])
        if not db['exists']:
            lines.append('파일 없음')
        for table, detail in sorted(db['tables'].items()):
            if detail['status'] == 'counted':
                lines.append(f"- `{table}`: {detail['rows']:,}건")
        lines.append('')
    lines.extend(['## API 경로 후보', '', '경로 문자열은 정적 힌트이며 HTTP 테스트를 통과했다는 뜻이 아니다.', ''])
    for item in report['routes']:
        lines.append('- `' + item['path'] + '`: ' + ', '.join('`'+s+'`' for s in item['path_literals']))
    lines.extend(['', '## 후속 검증', ''])
    lines.extend(f'- {item}' for item in report['next_checks'])
    return '\n'.join(lines) + '\n'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', default='.')
    parser.add_argument('--database', action='append', default=None, help='Relative to root; repeatable')
    parser.add_argument('--output', default='runtime/g0_functional_audit.json')
    parser.add_argument('--markdown', default='runtime/g0_functional_audit.md')
    args = parser.parse_args()
    root = Path(args.root).resolve()
    report = run(root, args.database or ['runtime/epa_facility_candidates.sqlite', 'runtime/kotra.sqlite'])
    for filename, content in ((args.output, json.dumps(report, ensure_ascii=False, indent=2)), (args.markdown, markdown(report))):
        target = Path(filename)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding='utf-8')
    print(json.dumps({'status': 'completed', 'mode': 'read_only', 'domains': list(report['domains']), 'databases': [d['path'] for d in report['databases']], 'output': args.output, 'markdown': args.markdown}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
