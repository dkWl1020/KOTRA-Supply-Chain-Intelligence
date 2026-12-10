"""Export reviewed public read models and existing UI. Never ships operational stores."""
import argparse
import csv
import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path
from urllib.request import urlopen

from api.industry_scope import catalog as industry_catalog
from api.supply_chain_data import catalog, company_profile, reference
from api.supply_chain_events import activity, calendar, detail
from api.workspace_geography import boundary
from api.investigation import load as investigation
from api.risk_analysis import bundle as risk_bundle
from api.risk_briefings import bundle as ai_briefings
from api.product_intelligence import trade, HS

ROOT = Path(__file__).resolve().parents[1]
REGIONS = ('US-CA-NORTH', 'US-WA', 'US-OR', 'US-ID', 'US-WY', 'US-MT', 'US-AK')


def versioned_assets(markup, destination, base_path):
    """Changed public assets get new URLs without clearing visitor research."""
    pattern = r'((?:src|href)=")(' + re.escape(base_path) + r'[^"?#]+\.(?:js|css))(")'
    def replace(match):
        asset = Path(destination) / match[2][len(base_path):]
        digest = hashlib.sha256(asset.read_bytes()).hexdigest()[:16]
        return match[1] + match[2] + '?v=' + digest + match[3]
    return re.sub(pattern, replace, markup)


def public_product(data, item):
    edges = [e for e in data['relationships'] if e.get('product_id') == item['product_id']]
    peers = {e[k] for e in edges for k in ('from', 'to')}
    return dict(item, relationships=edges,
        companies=[n for n in data['entities'] if n['id'] in peers],
        source_links=[s for e in edges for s in e['evidence']],
        trade={'ready': False, 'rows': []}, scope_note='공식 기업 관계와 국가 교역은 별도 자료입니다. HS 통계 품목은 조사 제품보다 넓을 수 있으며 국가 수출을 개별 기업의 납품으로 해석하지 않습니다.')


def clean(value):
    """Remove operational collection metadata, retaining source/observation provenance."""
    hidden = {'collected_at', 'loaded_at', 'ingested_at', 'reviewed_on', 'raw_sha256',
              'snapshot_status', 'source_snapshot_sha256', 'review_method', 'reference_batch'}
    if isinstance(value, dict):
        return {k: clean(v) for k, v in value.items() if k not in hidden}
    if isinstance(value, list):
        return [clean(v) for v in value]
    return value


def build(destination, base_path='/KOTRA-Supply-Chain-Intelligence/', api_origin='http://127.0.0.1:8020', ai_origin=''):
    if ai_origin and not re.fullmatch(r'https://[a-z0-9.-]+\.workers\.dev',ai_origin):
        raise ValueError('Invalid public AI origin')
    destination = Path(destination).resolve()
    if not destination.is_relative_to(ROOT) or destination in (ROOT, ROOT / 'web'):
        raise ValueError('Build destination must be an isolated directory inside this repository')
    if not re.fullmatch(r'/[A-Za-z0-9_/-]*/', base_path):
        raise ValueError('Invalid Pages base path')
    destination.mkdir(parents=True, exist_ok=True)
    db = ROOT / 'runtime/kotra.sqlite'
    data = catalog(db)
    ref = reference()
    def public_ids(filename, key):
        with (ROOT / 'data' / filename).open(encoding='utf-8-sig', newline='') as handle:
            return {r[key] for r in csv.DictReader(handle) if r.get('visibility','public') == 'public' and r.get('is_demo','0') != '1'}
    company_ids = public_ids('companies.csv','company_id') | {e['id'] for e in ref['entities']}
    relationship_ids = public_ids('relationships.csv','relationship_id') | {e['id'] for e in ref['relationships']}
    facility_ids = public_ids('facilities.csv','facility_id') | {e['facility_id'] for e in ref.get('facilities',[])}
    data['entities'] = [n for n in data['entities'] if n['id'] in company_ids]
    data['relationships'] = [e for e in data['relationships'] if e['id'] in relationship_ids and {e['from'],e['to']} <= company_ids]
    data['facilities'] = [f for f in data['facilities'] if f['facility_id'] in facility_ids]
    names = {n['id']:n['name'] for n in data['entities']}
    for node in data['entities']:
        if node['profile'].get('basis') == 'attributed_relationship_summary':
            node.pop('profile')
            node['profile'] = company_profile(node,[e for e in data['relationships'] if node['id'] in (e['from'],e['to'])],names)
    # Build product relations from the sanitized catalog, never a second unfiltered DB read.
    public_products = {}
    for item in data['products']:
        public_products[item['product_id']] = public_product(data, item)
        if item['product_id'] in HS:
            observed = trade(ROOT, HS[item['product_id']])
            observed.pop('query_url', None)
            public_products[item['product_id']]['trade'] = observed
    event_ids = public_ids('events.csv', 'event_id')
    regulation_ids = public_ids('regulations.csv', 'regulation_id')
    calendar_ids = regulation_ids | {r['id'] for r in ref.get('calendar', [])}
    public_calendar = calendar(db)
    public_calendar['rows'] = [r for r in public_calendar['rows'] if r['id'].split(':')[0] in calendar_ids]
    dataset = {'risk': risk_bundle(clean(data)), 'investigation': investigation(), 'catalog': data, 'products': public_products,
               'calendar': public_calendar, 'activity': [], 'events': {}, 'boundaries': {}, 'maps': {}, 'facilities': {},
               'industryScopes': industry_catalog(), 'scope': 'reviewed_public_reference'}
    dataset['services'] = {'risk_ai_origin':ai_origin}
    dataset['risk']['briefings'] = ai_briefings(dataset['risk']['analyses'])
    for region in REGIONS:
        dataset['boundaries'][region] = boundary(ROOT, region)
        rows = [r for r in activity(db, region)['rows'] if r['event_id'] in event_ids]
        dataset['activity'].extend(r for r in rows if r['event_id'] not in {e['event_id'] for e in dataset['activity']})
        for row in rows:
            event = detail(db, row['event_id'])
            for path in event.get('paths', []):
                graph = path['network']
                graph['edges'] = [e for e in graph['edges'] if e['id'] in relationship_ids]
                graph['nodes'] = [n for n in graph['nodes'] if n['id'] in company_ids]
            dataset['events'][row['event_id']] = event
        with urlopen(api_origin + '/api/workspace/map?region=' + region + '&zoom=6&bbox=' +
                     ('170,50,-129,72' if region == 'US-AK' else '-126,31,-104,50'), timeout=30) as response:
            raw = json.load(response)
        # Explicit public-field allowlist; no organization identity matching or ownership inference.
        dataset['maps'][region] = {'markers': [{k: row[k] for k in ('registry_id', 'name', 'latitude', 'longitude', 'count') if k in row}
                                              for row in raw.get('markers', [])]}
    with urlopen(api_origin + '/api/workspace/events?scope=recent&limit=100', timeout=30) as response:
        dataset['news'] = json.load(response)
    # Keep only fields the read UI needs from official policy publications.
    dataset['news']['rows'] = [{k: row[k] for k in ('id', 'title', 'description', 'source_url', 'source', 'published_at',
                                                       'occurred_at', 'effective_at', 'event_type', 'agency', 'status', 'document_number') if k in row}
                               for row in dataset['news'].get('rows', [])]
    for f in data['facilities']:
        owner = f.get('operator_company_id') or f.get('owner_company_id') or f.get('related_company_id')
        dataset['facilities'][f['facility_id']] = {'registry_id': f['facility_id'], 'name': f['facility_name'],
            'street': f.get('address', ''), 'city': '', 'state': (f.get('region_id') or '').removeprefix('US-'),
            'postal': '', 'county': '', 'site_type': f.get('facility_type', ''), 'industry_codes': [], 'industry_titles': [],
            'organizations': [{'group_id': owner, 'name': next((n['name'] for n in data['entities'] if n['id'] == owner), owner),
                               'affiliation_type': '공식 시설 자료의 관련 기업'}] if owner else [],
            'coordinates': f.get('coordinates'), 'source_url': f['evidence'][0]['url'] if f.get('evidence') else ''}
    payload = json.dumps(clean(dataset), ensure_ascii=False, separators=(',', ':')).encode('utf8')
    (destination / 'public-data.json').write_bytes(payload)
    files = []
    for p in (ROOT / 'web').glob('workspace*'):
        if p.suffix not in ('.js', '.css'):
            continue
        text = p.read_text(encoding='utf8')
        if p.suffix == '.js':
            text = text.replace('location.pathname', 'publicPath()').replace('location.search', 'publicSearch()')
        if p.name == 'workspace.js':
            text = re.sub(r'async function get\(url\) \{[^\n]*\}', 'async function get(url){return publicRead(url);}', text)
            text = re.sub(r'function navigate\(url,replace=false\) \{[^\n]*\}',
                          "function navigate(url,replace=false){if(replace){history.replaceState(null,'',publicHref(url));return render();}if(publicPath()+publicSearch()===url)return render();location.hash=url;return Promise.resolve();}", text)
            at = text.rfind('render();')
            if at < 0:
                raise ValueError('Missing initial render call')
            text = text[:at] + '/* Public boot follows the adapter. */' + text[at + len('render();'):]
        if p.name == 'workspace-research.js':
            start = text.index('async function mutate(')
            end = text.index('\nfunction notice(', start)
            text = text[:start] + "async function mutate(url,data,method='POST'){return publicMutate(url,data,method);}\n" + text[end:]
        if p.name == 'workspace-supply-home.js':
            text = re.sub(r'<details class="sc-method"><summary>지역·산업 배경정보</summary>.*?</details>', '', text)
            text = text.replace('/facilities/${encodeURIComponent(r.registry_id)}',
                'https://frs-public.epa.gov/ords/frs_public2/fii_query_detail.disp_program_facility?p_registry_id=${encodeURIComponent(r.registry_id)}').replace('>시설 상세</a>', '>EPA 시설 원문</a>')
        if p.name == 'workspace-events.js':
            text = re.sub(r'<p class="note">Federal Register 검색은.*?</p>', '<p class="note">공식 공개 발표의 정적 참조 목록입니다. 실시간 알림이 아니며 원문에서 최신 내용을 확인할 수 있습니다.</p>', text)
        (destination / p.name).write_text(text, encoding='utf8')
        files.append(p.name)
    for name in ('public-model.js', 'public-runtime.js'):
        shutil.copy2(ROOT / 'web' / name, destination / name)
        files.append(name)
    vendor = destination / 'vendor/leaflet'
    vendor.mkdir(parents=True, exist_ok=True)
    for p in (ROOT / 'web/vendor/leaflet').rglob('*'):
        if not p.is_file():
            continue
        target = vendor / p.relative_to(ROOT / 'web/vendor/leaflet')
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, target)
    markup = (ROOT / 'web/workspace.html').read_text(encoding='utf8')
    markup = markup.replace('<meta name="viewport"', '<base href="' + base_path + '"><meta name="viewport"')
    markup = re.sub(r'<script src="/workspace-access.js" defer></script>', '', markup)
    # The router constants must exist before workspace.js evaluates its initial location.
    markup = markup.replace('<script src="/workspace.js" defer></script>',
                            '<script src="' + base_path + 'public-model.js" defer></script><script src="' + base_path +
                            'public-runtime.js" defer></script><script src="/workspace.js" defer></script>')
    markup = markup.replace('</head>', '<script src="' + base_path + 'public-boot.js" defer></script></head>')
    markup = markup.replace('src="/workspace', 'src="' + base_path + 'workspace').replace('href="/workspace', 'href="' + base_path + 'workspace')
    markup = markup.replace('src="/vendor/', 'src="' + base_path + 'vendor/').replace('href="/vendor/', 'href="' + base_path + 'vendor/')
    markup = re.sub(r'<div class="side-bottom">.*?</div></aside>', '<div class="side-bottom">공식 공개자료 · 열람용 사이트<button id="collapse" aria-expanded="true">메뉴 접기</button></div></aside>', markup)
    markup = markup.replace('href="/regional_economy.html"', 'href="' + base_path + '#/industries"').replace('기존 경제통계 도구 ↗', '산업별 기업 탐색')
    (destination / 'index.html').write_text(markup, encoding='utf8')
    (destination / '404.html').write_text(markup, encoding='utf8')
    (destination / 'public-boot.js').write_text('publicStart();\n', encoding='utf8')
    with (destination / 'workspace.css').open('a', encoding='utf8') as f:
        f.write('\n#public-print{display:none}@media print{body:has(#public-print)>*:not(#public-print){display:none!important}#public-print{display:block!important;padding:20px}#public-print table{border-collapse:collapse;width:100%}#public-print td,#public-print th{border:1px solid #ccd5df;padding:8px}}\n')
    (destination / '.nojekyll').write_text('', encoding='utf8')
    for name in ('index.html', '404.html'):
        page = destination / name
        page.write_text(versioned_assets(page.read_text(encoding='utf8'), destination, base_path), encoding='utf8')
    record = {'source_commit': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT).decode().strip(),
              'public_data_sha256': hashlib.sha256(payload).hexdigest(), 'entities': len(data['entities']),
              'relationships': len(data['relationships']), 'scope': 'reviewed_public_reference',
              'visitor_research': 'browser_local_only', 'private_databases_included': False}
    (destination / 'publication.json').write_text(json.dumps(record, indent=2), encoding='utf8')
    print(json.dumps(record), flush=True)
    return record


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', default='dist')
    parser.add_argument('--base-path', default='/KOTRA-Supply-Chain-Intelligence/')
    parser.add_argument('--api-origin', default='http://127.0.0.1:8020')
    parser.add_argument('--ai-origin',default='')
    args = parser.parse_args()
    build(ROOT / args.output, args.base_path, args.api_origin, args.ai_origin)
