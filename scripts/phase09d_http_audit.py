"""Read-only KOTRA HTTP smoke audit. Never sends write methods."""
import argparse
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ENDPOINTS = [
    ('company_search', '/api/companies/search?limit=3'),
    ('company_search_intel', '/api/companies/search?q=Intel&limit=3'),
    ('facility_summary', '/api/epa/summary'),
    ('facility_search', '/api/epa/facilities?limit=3'),
    ('facility_map', '/api/epa/map-points?limit=3'),
    ('unified_search', '/api/unified/search?q=Intel&limit=3'),
    ('industry_overview', '/api/industry/overview'),
    ('platform_overview', '/api/platform/overview'),
    ('platform_events', '/api/platform/events?limit=3'),
    ('platform_industries', '/api/platform/strategic-industries'),
    ('platform_industry_region', '/api/platform/industry-region'),
    ('core_catalog', '/api/catalog'),
    ('core_search', '/api/search?q=Intel'),
    ('core_map', '/api/map'),
]


def inspect_response(name, url, timeout=10):
    start = time.perf_counter()
    req = urllib.request.Request(url, headers={'Accept': 'application/json', 'User-Agent': 'KOTRA-Phase09D-readonly-audit/1.0'}, method='GET')
    status = None
    content_type = None
    raw = b''
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = resp.status
            content_type = resp.headers.get('Content-Type', '')
            raw = resp.read(1024 * 1024 + 1)
    except urllib.error.HTTPError as exc:
        status = exc.code
        content_type = exc.headers.get('Content-Type', '')
        raw = exc.read(8192)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return {'name': name, 'path': urllib.parse.urlsplit(url).path, 'status': 'network_error', 'error_type': type(exc).__name__, 'duration_ms': round((time.perf_counter()-start)*1000, 1)}
    result = {'name': name, 'path': urllib.parse.urlsplit(url).path, 'http_status': status, 'duration_ms': round((time.perf_counter()-start)*1000, 1), 'content_type': content_type, 'truncated': len(raw) > 1024*1024}
    if result['truncated']:
        result['status'] = 'oversized_response'
        return result
    try:
        data = json.loads(raw)
    except (ValueError, UnicodeDecodeError):
        result['status'] = 'non_json_response'
        return result
    result['status'] = 'ok' if 200 <= status < 300 else 'http_error'
    result['json_type'] = type(data).__name__
    if isinstance(data, dict):
        result['top_level_keys'] = sorted(map(str, data.keys()))[:60]
        for key in ('total', 'total_count', 'count', 'total_results'):
            if isinstance(data.get(key), int):
                result[key] = data[key]
        result['array_lengths'] = {k: len(v) for k,v in data.items() if isinstance(v, list)}
    elif isinstance(data, list):
        result['array_length'] = len(data)
    return result


def audit(base_url, timeout=10):
    base = urllib.parse.urlsplit(base_url)
    if base.scheme != 'http' or base.hostname not in ('localhost', '127.0.0.1', '::1') or base.username or base.password or base.query or base.fragment or base.path not in ('', '/'):
        raise ValueError('Only local HTTP server origins are allowed (http://127.0.0.1:8000).')
    origin = base_url.rstrip('/')
    results = [inspect_response(name, origin+path, timeout) for name,path in ENDPOINTS]
    return {'generated_at_utc': datetime.now(timezone.utc).isoformat(), 'base_url': origin, 'method': 'GET_ONLY', 'note': 'Read-only smoke test; non-200 can mean missing required parameters. No DB writes or entity identity validation.', 'results': results, 'summary': {k: sum(r['status']==k for r in results) for k in sorted({r['status'] for r in results})}}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--base-url', default='http://127.0.0.1:8000')
    parser.add_argument('--out', default='runtime/audits/phase_09d_http_audit.json')
    parser.add_argument('--timeout', type=float, default=10)
    args = parser.parse_args()
    report = audit(args.base_url, args.timeout)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'summary': report['summary'], 'report': str(out)}, ensure_ascii=False))
    if all(r['status']=='network_error' for r in report['results']):
        raise SystemExit('Server not reachable. Start the existing KOTRA server first.')

if __name__ == '__main__':
    main()
