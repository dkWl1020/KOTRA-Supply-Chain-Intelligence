"""Conservative curated-company to FRS-name-group candidate matching.

Read-only by default. --apply writes a separate review table, never modifies
curated CSVs, FRS source rows or existing organization links.
"""
import argparse
import csv
import json
import sqlite3
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from ingest.frs_entity_resolution import normalize_name

DDL = '''
CREATE TABLE IF NOT EXISTS curated_frs_match_candidates (
 company_id TEXT NOT NULL, group_id TEXT NOT NULL, match_basis TEXT NOT NULL,
 curated_name TEXT NOT NULL, frs_name TEXT NOT NULL, facility_count INTEGER NOT NULL,
 match_status TEXT NOT NULL, assessed_at TEXT NOT NULL,
 PRIMARY KEY(company_id,group_id));
CREATE INDEX IF NOT EXISTS idx_curated_frs_match_group ON curated_frs_match_candidates(group_id);
'''


def connect(path, readonly=True):
    path = Path(path).resolve()
    if not path.is_file():
        raise FileNotFoundError(str(path))
    return sqlite3.connect(path.as_uri() + ('?mode=ro' if readonly else '?mode=rw'), uri=True)


def load_companies(path):
    with Path(path).open(encoding='utf-8-sig', newline='') as handle:
        reader = csv.DictReader(handle)
        if not {'company_id', 'name_en', 'aliases'} <= set(reader.fieldnames or []):
            raise ValueError('Curated companies CSV missing required columns')
        rows = list(reader)
    ids = [r['company_id'].strip() for r in rows]
    if not all(ids) or len(ids) != len(set(ids)):
        raise ValueError('Missing or duplicate curated company IDs')
    return rows


def build_matches(db, companies):
    tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    required = {'frs_organization_name_groups', 'frs_organization_links', 'frs_national_facility'}
    if not required <= tables:
        raise ValueError('FRS prerequisite tables missing')
    groups = db.execute('SELECT group_id,normalized_name,display_name,distinct_facilities FROM frs_organization_name_groups').fetchall()
    by_name = {}
    for g in groups:
        by_name.setdefault(g[1], []).append(g)
    results = []
    for company in companies:
        canonical = normalize_name(company['name_en'])
        if not canonical:
            continue
        terms = {canonical: 'exact_curated_name'}
        for alias in company.get('aliases', '').split(';'):
            term = normalize_name(alias)
            if term and term != canonical:
                terms.setdefault(term, 'exact_alias')
        matches = {}
        for term, basis in terms.items():
            for gid, normalized, name, count in by_name.get(term, []):
                old = matches.get(gid)
                if old is None or basis == 'exact_curated_name':
                    matches[gid] = (company['company_id'], gid, basis, company['name_en'], name, count)
        results.extend(matches.values())
    by_group = Counter(row[1] for row in results)
    return [(*row, 'ambiguous_name' if by_group[row[1]] > 1 else 'name_candidate') for row in results]


def run(database, companies_csv, apply=False, examples=20):
    if isinstance(examples, bool) or not isinstance(examples, int) or not 0 <= examples <= 100:
        raise ValueError('examples must be 0..100')
    companies = load_companies(companies_csv)
    with closing(connect(database, readonly=not apply)) as db:
        matches = build_matches(db, companies)
        by_company = Counter(r[0] for r in matches)
        status = Counter(r[-1] for r in matches)
        report = {'mode': 'apply' if apply else 'dry-run', 'curated_companies': len(companies),
                  'companies_with_candidates': len(by_company),
                  'companies_without_candidates': len(companies) - len(by_company),
                  'candidate_links': len(matches), 'statuses': dict(status),
                  'examples': [dict(zip(('company_id','group_id','match_basis','curated_name','frs_name','facility_count','match_status'), r)) for r in matches[:examples]],
                  'note': 'Exact name/alias matching yields review candidates, not verified corporate identity or ownership.'}
        if apply:
            stamp = datetime.now(timezone.utc).isoformat()
            with db:
                db.executescript(DDL)
                db.execute('DELETE FROM curated_frs_match_candidates')
                db.executemany('INSERT INTO curated_frs_match_candidates VALUES (?,?,?,?,?,?,?,?)',
                               [(*r, stamp) for r in matches])
        report['status'] = 'imported' if apply else 'ready'
        return report


def profile(database, company_id, limit=100):
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
        raise ValueError('limit must be 1..500')
    with closing(connect(database)) as db:
        row = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='curated_frs_match_candidates'").fetchone()
        if not row:
            raise ValueError('Run --apply before querying profiles')
        links = db.execute('''SELECT m.group_id,m.frs_name,m.match_basis,m.match_status,
            f.registry_id,f.primary_name,f.street,f.city,f.county,f.state,f.detail_url,
            l.affiliation_type,l.program_system
            FROM curated_frs_match_candidates m
            JOIN frs_organization_links l ON l.group_id=m.group_id
            JOIN frs_national_facility f ON f.registry_id=l.registry_id
            WHERE m.company_id=? ORDER BY f.state,f.primary_name,l.affiliation_type LIMIT ?''',
            (company_id,limit)).fetchall()
        keys = ('group_id','reported_organization','match_basis','match_status','registry_id',
                'facility','street','city','county','state','source_url','affiliation_type','program_system')
        return {'company_id': company_id, 'rows': [dict(zip(keys,r)) for r in links],
                'note': 'Reported affiliations and name matches are not independently verified legal relationships.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database', type=Path, default=Path('runtime/epa_facility_candidates.sqlite'))
    parser.add_argument('--companies', type=Path, default=Path('data/companies.csv'))
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--company-id')
    parser.add_argument('--limit', type=int, default=100)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    if args.apply and args.company_id:
        parser.error('--apply and --company-id cannot be combined')
    result = profile(args.database,args.company_id,args.limit) if args.company_id else run(args.database,args.companies,args.apply)
    rendered = json.dumps(result,ensure_ascii=False,indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True,exist_ok=True)
        args.output.write_text(rendered+'\n',encoding='utf-8')
    print(rendered)

if __name__ == '__main__':
    main()
