"""Read-only curated-company/FRS linkage diagnostics and evidence-aware profiles.

Does not promote name matches to verified corporate identity or ownership.
"""
import argparse
import csv
import json
import re
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path

from ingest.company_facility_unification import load_companies, connect
from ingest.frs_entity_resolution import normalize_name
from ingest.frs_relationship_quality import _role

REQUIRED = {'curated_frs_match_candidates', 'frs_organization_links',
            'frs_organization_name_groups', 'frs_national_facility', 'frs_national_related'}


def _check(db):
    tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if not REQUIRED <= tables:
        raise ValueError('Missing prerequisite tables: ' + ', '.join(sorted(REQUIRED - tables)))


def _company(companies, company_id):
    return next((r for r in companies if r['company_id'] == company_id), None)


def _suggest(db, company, limit=15):
    """Token-boundary candidates only; suggestions never create links."""
    name = normalize_name(company['name_en'])
    terms = [name] + [normalize_name(x) for x in company.get('aliases', '').split(';')]
    terms = [x for x in terms if x]
    groups = db.execute('SELECT group_id, display_name, normalized_name, distinct_facilities FROM frs_organization_name_groups').fetchall()
    candidates = []
    for gid, display, normalized, count in groups:
        tokens = normalized.split()
        for term in terms:
            words = term.split()
            if len(words) >= 1 and len(term) >= 4 and any(tokens[i:i+len(words)] == words for i in range(len(tokens)-len(words)+1)):
                candidates.append({'group_id': gid, 'name': display, 'facilities': count,
                                   'basis': 'whole_token_sequence', 'match_verified': False})
                break
    return sorted(candidates, key=lambda x: (-x['facilities'], x['name']))[:limit]


def coverage(database, companies_csv, limit=50):
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
        raise ValueError('limit must be 1..500')
    companies = load_companies(companies_csv)
    with closing(connect(database)) as db:
        _check(db)
        rows = db.execute('SELECT company_id, COUNT(*), SUM(CASE WHEN match_status="ambiguous_name" THEN 1 ELSE 0 END) FROM curated_frs_match_candidates GROUP BY company_id').fetchall()
        by_id = {r[0]: {'candidate_groups': r[1], 'ambiguous_groups': r[2]} for r in rows}
        missing = [r for r in companies if r['company_id'] not in by_id]
        return {'curated_companies': len(companies), 'with_exact_name_candidates': len(by_id),
                'without_exact_name_candidates': len(missing),
                'candidate_groups': sum(x['candidate_groups'] for x in by_id.values()),
                'ambiguous_groups': sum(x['ambiguous_groups'] for x in by_id.values()),
                'unmatched_examples': [{'company_id': c['company_id'], 'name': c['name_en'],
                                        'suggestions': _suggest(db, c, 3)} for c in missing[:limit]],
                'note': 'Unmatched is not absence of facilities; suggested name groups are not verified links.'}


def profile(database, companies_csv, company_id, limit=100):
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
        raise ValueError('limit must be 1..500')
    companies = load_companies(companies_csv)
    company = _company(companies, company_id)
    if company is None:
        raise ValueError('Unknown curated company ID')
    with closing(connect(database)) as db:
        _check(db)
        matched = db.execute('''SELECT group_id, frs_name, match_basis, match_status
                              FROM curated_frs_match_candidates WHERE company_id=? ORDER BY frs_name''', (company_id,)).fetchall()
        rows = db.execute('''SELECT m.group_id,m.match_basis,m.match_status,
                 f.registry_id,f.primary_name,f.street,f.city,f.county,f.state,f.postal,f.site_type,f.detail_url,
                 l.affiliation_type,l.program_system
                 FROM curated_frs_match_candidates m
                 JOIN frs_organization_links l ON l.group_id=m.group_id
                 JOIN frs_national_facility f ON f.registry_id=l.registry_id
                 WHERE m.company_id=? ORDER BY f.state,f.primary_name,f.registry_id,l.affiliation_type LIMIT ?''', (company_id,limit)).fetchall()
        keys = ('group_id','match_basis','match_status','registry_id','facility','street','city','county','state','postal','site_type','source_url','affiliation_type','program_system')
        result = [dict(zip(keys,r)) for r in rows]
        for r in result:
            r['reported_role'] = _role(r['affiliation_type'])
            r['relationship_verified'] = False
        regions = dict(sorted(Counter(r['state'] for r in result).items()))
        roles = dict(sorted(Counter(r['reported_role'] for r in result).items()))
        return {'company_id': company_id, 'company_name': company['name_en'],
                'matched_groups': [dict(zip(('group_id','name','match_basis','match_status'),r)) for r in matched],
                'suggested_groups': [] if matched else _suggest(db,company),
                'returned_relationship_rows': len(result), 'returned_distinct_facilities': len({r['registry_id'] for r in result}),
                'regions_in_page': regions, 'reported_roles_in_page': roles, 'rows': result,
                'truncated': len(result) == limit,
                'note': 'Exact curated-name match and FRS affiliation are separate evidence; neither proves current ownership.'}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--database', type=Path, default=Path('runtime/epa_facility_candidates.sqlite'))
    p.add_argument('--companies', type=Path, default=Path('data/companies.csv'))
    p.add_argument('--company-id')
    p.add_argument('--limit', type=int, default=50)
    p.add_argument('--output', type=Path)
    args = p.parse_args()
    result = profile(args.database,args.companies,args.company_id,args.limit) if args.company_id else coverage(args.database,args.companies,args.limit)
    payload = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True,exist_ok=True)
        args.output.write_text(payload+'\n',encoding='utf-8')
    print(payload)

if __name__ == '__main__':
    main()
