"""Reviewed issue dossiers: articles, facts and dates; no inferred damages."""
import copy
import csv
import json
from datetime import date
from pathlib import Path

from .supply_chain_data import ROOT, https
from .ews_rules import assess

REGIONS = {'US-CA-NORTH','US-CA-BAY9','US-CA','US-WA','US-OR','US-ID','US-WY','US-MT','US-AK'}


def load(root=ROOT, as_of=None):
    today = date.fromisoformat(as_of) if as_of else date.today()
    path = Path(root) / 'data/issue_dossiers.json'
    data = json.loads(path.read_text(encoding='utf8'))
    if data.get('schema_version') != 1:
        raise ValueError('Unsupported issue reference version')
    sources = {}
    def ids(filename, key):
        with (Path(root) / 'data' / filename).open(encoding='utf-8-sig', newline='') as handle:
            return {r[key] for r in csv.DictReader(handle)}
    # Test fixtures may supply only the dossier; production validates reference IDs.
    products = ids('products.csv', 'product_id') if (Path(root) / 'data/products.csv').exists() else None
    industries = ids('industries.csv', 'industry_id') if (Path(root) / 'data/industries.csv').exists() else None
    companies = ids('companies.csv', 'company_id') if (Path(root) / 'data/companies.csv').exists() else None
    reference_path = Path(root) / 'data/supply_chain_reference.json'
    if reference_path.exists():
        reference = json.loads(reference_path.read_text(encoding='utf8'))
        if products is not None:
            products.update(p['product_id'] for p in reference.get('products', []))
        if companies is not None:
            companies.update(p['id'] for p in reference.get('entities', []))
    for source in data.get('sources', []):
        if source['id'] in sources:
            raise ValueError('Duplicate article ID')
        if https(source.get('url')) and source.get('status') in ('reported','verified'):
            sources[source['id']] = source
    rows = []
    seen = set()
    for original in data.get('issues', []):
        row = copy.deepcopy(original)
        if row['id'] in seen or not row['id'].startswith('ISS-'):
            raise ValueError('Invalid/duplicate issue ID')
        seen.add(row['id'])
        if row.get('status') not in ('historical','resolved','monitoring','upcoming'):
            raise ValueError('Invalid issue temporal status')
        if not set(row.get('region_ids', [])) <= REGIONS:
            raise ValueError('Unknown issue geography')
        if products is not None and not set(row.get('product_ids', [])) <= products:
            raise ValueError('Unknown issue product')
        if industries is not None and not set(row.get('industry_ids', [])) <= industries:
            raise ValueError('Unknown issue industry')
        if companies is not None and not set(row.get('company_ids', [])) <= companies:
            raise ValueError('Unknown issue company')
        def resolve(record):
            ids = record.get('source_ids', [])
            if not ids or any(s not in sources for s in ids):
                raise ValueError('Issue claim needs reviewed official articles')
            return [sources[s] for s in ids]
        articles = {}
        for key in ('facts','timeline','calendar','actions','documented_historical_impacts'):
            for record in row.get(key, []):
                for source in resolve(record):
                    articles[source['id']] = source
                if record.get('date'):
                    when = date.fromisoformat(record['date'])
                    if key == 'calendar':
                        record['days'] = (when-today).days
                        record['temporal_status'] = 'upcoming' if when>today else 'today' if when==today else 'history'
                record['sources'] = resolve(record)
        if not row.get('facts') or len({s['url'] for s in articles.values()}) < 2:
            raise ValueError('A dossier needs facts and multiple official articles')
        row['articles'] = list(articles.values())
        # Merely connecting an issue to an entity never establishes verified impact.
        row['assessment'] = assess({'historical': row['status'] in ('historical','resolved')}, row.get('documented_impact'))
        row['timeline'].sort(key=lambda item:item.get('date',''))
        rows.append(row)
    return {'schema_version':1,'as_of':today.isoformat(),'issues':rows,
            'risk_levels':[{'id':'normal','name':'정상'},{'id':'watch','name':'관심'},
                           {'id':'caution','name':'주의'},{'id':'alert','name':'경보'}],
            'semantics':'관계에 따른 조사 연결과 확인된 직접 영향은 다릅니다. 과거 사례는 현재 경보가 아닙니다.'}


def detail(identifier, root=ROOT):
    row = next((row for row in load(root)['issues'] if row['id']==identifier), None)
    if row is None:
        raise ValueError('Unknown issue')
    return row
