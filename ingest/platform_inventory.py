"""G0 read-only inventory of KOTRA source and local SQLite schemas.

Does not access the network, dump row values, or modify databases.
"""
import argparse
import ast
import hashlib
import json
import re
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

SOURCE_DIRS = ('api', 'ingest', 'web', 'tests', 'db/migrations')
DB_CANDIDATES = ('runtime/epa_facility_candidates.sqlite', 'runtime/kotra.sqlite')
DOMAINS = {
    'facility_registry': ('epa', 'frs', 'facility'),
    'companies': ('company', 'entity', 'organization'),
    'industry_economy': ('naics', 'cbp', 'bls', 'census', 'economic', 'industry'),
    'supply_chain': ('supply', 'supplier', 'trade', 'logistics', 'network'),
    'events_risks': ('event', 'risk', 'alert', 'ews', 'disaster', 'regulation'),
    'reports': ('report', 'brief', 'export'),
    'operations': ('audit', 'validate', 'migration', 'admin', 'auth'),
}

def within(root, path):
    path = (root / path).resolve()
    if not path.is_relative_to(root):
        raise ValueError('Path escapes project root')
    return path

def source_inventory(root):
    files = []
    for folder in SOURCE_DIRS:
        directory = within(root, folder)
        if not directory.is_dir():
            continue
        for p in sorted(directory.rglob('*')):
            if not p.is_file() or any(x in p.parts for x in ('__pycache__', '.git', 'node_modules', '.venv')):
                continue
            if p.suffix.lower() not in ('.py', '.html', '.js', '.css', '.sql'):
                continue
            rel = p.relative_to(root).as_posix()
            entry = {'path': rel, 'bytes': p.stat().st_size, 'sha256': hashlib.sha256(p.read_bytes()).hexdigest()}
            if p.suffix == '.py':
                try:
                    tree = ast.parse(p.read_text(encoding='utf-8-sig'))
                    entry['functions'] = [n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
                    entry['classes'] = [n.name for n in tree.body if isinstance(n, ast.ClassDef)]
                    entry['syntax'] = 'ok'
                except (SyntaxError, UnicodeError) as exc:
                    entry['syntax'] = 'error'
                    entry['parse_error'] = type(exc).__name__
            files.append(entry)
    return files

def db_inventory(path):
    result = {'path': path.name, 'exists': path.is_file(), 'tables': [], 'integrity': 'not_checked'}
    if not path.is_file():
        return result
    try:
        with closing(sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True, timeout=10)) as db:
            db.execute('PRAGMA query_only=ON')
            db.execute('PRAGMA busy_timeout=10000')
            for (name, kind, sql) in db.execute("SELECT name,type,sql FROM sqlite_master WHERE type IN ('table','view') AND name NOT LIKE 'sqlite_%' ORDER BY name"):
                # sqlite_master names are trusted only as identifiers, never interpolated into SQL.
                escaped = name.replace('"', '""')
                columns = [{'name': r[1], 'type': r[2], 'not_null': bool(r[3]), 'primary_key': bool(r[5])} for r in db.execute(f'PRAGMA table_info("{escaped}")')]
                indexes = [r[1] for r in db.execute(f'PRAGMA index_list("{escaped}")')] if kind == 'table' else []
                result['tables'].append({'name': name, 'kind': kind, 'columns': columns, 'indexes': indexes})
            # PRAGMA quick_check may scan a very large database; not run automatically.
            result['integrity'] = 'not_checked_read_only_inventory'
    except (sqlite3.Error, OSError) as exc:
        result['error_type'] = type(exc).__name__
    return result

def make_report(root, db_paths):
    root = Path(root).resolve()
    if not root.is_dir():
        raise ValueError('Project root does not exist')
    files = source_inventory(root)
    paths = [within(root, p) for p in db_paths]
    names = [f['path'].lower() for f in files]
    domains = {}
    for key, tokens in DOMAINS.items():
        matches = [f['path'] for f in files if any(t in f['path'].lower() for t in tokens)]
        domains[key] = {'source_files': matches, 'status': 'code_present_unverified' if matches else 'not_found_in_scanned_source', 'locally_verified': False}
    return {'generated_at': datetime.now(timezone.utc).isoformat(), 'mode': 'read_only',
            'source_root': '.', 'source_files': files, 'source_count': len(files),
            'domains': domains, 'databases': [db_inventory(p) for p in paths],
            'limitations': ['Static source inventory cannot prove a feature works.',
                            'No table rows, private values, keys, or environment variables are exported.',
                            'Only supplied database paths are inspected; missing DB is not proof of missing feature.',
                            'No database row counts or integrity scans are performed to avoid expensive scans.']}

def markdown(report):
    lines = ['# KOTRA G0 현행 구현 인벤토리', '', f"생성 시각(UTC): {report['generated_at']}", '',
             '## 범위와 판정', '', '정적 코드·스키마 감사만 수행. 코드 존재는 기능 동작 또는 제품 완성을 의미하지 않음.', '',
             '## 소스 현황', '', f"분석된 소스 파일: {report['source_count']}개", '',
             '| 기능 영역 | 정적 판정 | 관련 파일 수 |', '|---|---|---:|']
    for k,v in report['domains'].items():
        lines.append(f"| {k} | {v['status']} | {len(v['source_files'])} |")
    lines += ['', '## SQLite 스키마', '']
    for db in report['databases']:
        lines += [f"### {db['path']}", '', f"존재: {db['exists']} · 테이블/뷰: {len(db['tables'])}", '']
        if 'error_type' in db:
            lines += [f"읽기 오류 유형: {db['error_type']}", '']
        for table in db['tables']:
            lines.append(f"- `{table['name']}`: {len(table['columns'])}개 컬럼, {len(table['indexes'])}개 인덱스")
        lines.append('')
    lines += ['## 다음 검증', '', '1. 실제 테스트 로그와 API/브라우저 스모크를 대조',
              '2. 13개 산업·공급망·EWS·보고서 기능을 원본 명세와 1:1 매핑',
              '3. 미확인 항목을 미구현으로 단정하지 않고 G1 작업 목록 확정', '']
    return '\n'.join(lines)

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--root', type=Path, default=Path('.'))
    ap.add_argument('--database', action='append', default=None, help='Relative path within project; repeatable')
    ap.add_argument('--output', type=Path, default=Path('runtime/g0_inventory.json'))
    ap.add_argument('--markdown', type=Path, default=Path('runtime/g0_inventory.md'))
    args = ap.parse_args()
    root = args.root.resolve()
    db_paths = args.database if args.database is not None else DB_CANDIDATES
    report = make_report(root, db_paths)
    for output, content in ((args.output, json.dumps(report, ensure_ascii=False, indent=2)), (args.markdown, markdown(report))):
        dest = within(root, output)
        if dest.suffix not in ('.json', '.md'):
            ap.error('Output must be .json or .md')
        if dest.is_relative_to(root / 'data'):
            ap.error('Cannot write to curated data directory')
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(content + '\n', encoding='utf-8')
    print(json.dumps({'status': 'ok', 'mode': 'read_only', 'source_files': report['source_count'],
                      'databases_found': sum(x['exists'] for x in report['databases']),
                      'tables_found': sum(len(x['tables']) for x in report['databases']),
                      'output': str(args.output), 'markdown': str(args.markdown)}, ensure_ascii=False, indent=2))

if __name__ == '__main__':
    main()
