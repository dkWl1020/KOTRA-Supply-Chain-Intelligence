"""Conservative, provenance-preserving FRS organization identity enrichment.

Name similarity is a review queue, never a legal-entity merge. Official evidence
must be supplied explicitly as CSV and is never fabricated or scraped implicitly.
"""
import argparse
import csv
from collections import defaultdict
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3

DEFAULT_DB = Path('runtime/epa_facility_candidates.sqlite')
PUBLIC_WORDS = {'CITY OF', 'COUNTY OF', 'STATE OF', 'DEPARTMENT OF', 'US DEPARTMENT', 'UNITED STATES', 'SCHOOL DISTRICT', 'PORT OF', 'TRIBE', 'UNIVERSITY OF'}
LEGAL = {'INC', 'INCORPORATED', 'LLC', 'L L C', 'CORP', 'CORPORATION', 'CO', 'COMPANY', 'LTD', 'LIMITED', 'LP', 'LLP', 'PLC'}


def normalize(value):
    words = re.findall(r'[A-Z0-9]+', (value or '').upper())
    return ' '.join(words)


def stem(value):
    words = normalize(value).split()
    while words and words[-1] in LEGAL:
        words.pop()
    return ' '.join(words)


def category(name):
    n = normalize(name)
    if not n:
        return 'unknown', 'empty_name'
    if any(n.startswith(x) for x in PUBLIC_WORDS):
        return 'public_or_institutional_candidate', 'public_name_pattern'
    if re.search(r'\b(?:INC|LLC|CORP|CORPORATION|LTD|LP|LLP)\b', n):
        return 'business_name_candidate', 'legal_suffix_pattern'
    return 'unclassified_organization', 'no_deterministic_signal'


def connect(path, readonly=False):
    p = Path(path).resolve()
    if not p.is_file():
        raise FileNotFoundError(p)
    return sqlite3.connect(p.as_uri() + '?mode=ro', uri=True) if readonly else sqlite3.connect(p)


def read_curated(path):
    if not path:
        return []
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(p)
    with p.open(encoding='utf-8-sig', newline='') as fh:
        reader = csv.DictReader(fh)
        if not {'company_id', 'name_en'}.issubset(reader.fieldnames or []):
            raise ValueError('Curated CSV requires company_id,name_en')
        return [(r['company_id'].strip(), r['name_en'].strip()) for r in reader if r.get('company_id') and r.get('name_en')]


def candidate_rows(db, curated):
    tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if 'company_candidate_catalog' not in tables:
        raise ValueError('Run ingest.company_catalog_expansion --apply first')
    rows = db.execute('SELECT group_id,display_name,facility_count,states_json,industry_codes_json FROM company_candidate_catalog ORDER BY group_id').fetchall()
    identities = []
    by_stem = defaultdict(list)
    for gid, name, count, states, industries in rows:
        typ, basis = category(name)
        key = stem(name)
        identities.append((gid, name, typ, basis, key, count, states, industries))
        if len(key) >= 4:
            by_stem[key].append(gid)
    # Limit each candidate's ambiguity queue, rather than doing quadratic all-pairs comparisons.
    duplicate_pairs = []
    for key, group in sorted(by_stem.items()):
        if len(group) < 2:
            continue
        for gid in sorted(group)[:100]:
            for other in sorted(group):
                if gid >= other:
                    continue
                duplicate_pairs.append((gid, other, 'same_normalized_stem', key))
                if len(duplicate_pairs) >= 100000:
                    break
            if len(duplicate_pairs) >= 100000:
                break
        if len(duplicate_pairs) >= 100000:
            break
    match = []
    for company_id, company_name in curated:
        target = stem(company_name)
        if len(target) < 4:
            continue
        for gid in by_stem.get(target, []):
            match.append((company_id, gid, 'exact_normalized_stem', company_name))
    return identities, duplicate_pairs, sorted(set(match))


def run(database=DEFAULT_DB, curated_csv=None, apply=False):
    curated = read_curated(curated_csv)
    with closing(connect(database, readonly=not apply)) as db:
        identities, duplicates, matches = candidate_rows(db, curated)
        categories = {}
        for r in identities:
            categories[r[2]] = categories.get(r[2], 0) + 1
        result = {'mode': 'apply' if apply else 'dry-run', 'organization_candidates': len(identities),
                  'categories': categories, 'duplicate_review_pairs': len(duplicates),
                  'curated_match_candidates': len(matches), 'curated_input_companies': len(curated),
                  'duplicate_pair_limit': 100000, 'status': 'ready',
                  'note': 'Heuristic classifications and name matches are unverified review candidates; no legal entity merges.'}
        if apply:
            with db:
                db.execute('''CREATE TABLE IF NOT EXISTS company_identity_candidates (
                    group_id TEXT PRIMARY KEY, display_name TEXT NOT NULL, candidate_type TEXT NOT NULL,
                    classification_basis TEXT NOT NULL, normalized_stem TEXT NOT NULL,
                    facility_count INTEGER NOT NULL, states_json TEXT NOT NULL, industries_json TEXT NOT NULL)''')
                db.execute('''CREATE TABLE IF NOT EXISTS company_identity_duplicate_review (
                    left_group_id TEXT NOT NULL, right_group_id TEXT NOT NULL,
                    match_basis TEXT NOT NULL, normalized_stem TEXT NOT NULL,
                    review_status TEXT NOT NULL DEFAULT 'pending',
                    PRIMARY KEY(left_group_id,right_group_id))''')
                db.execute('''CREATE TABLE IF NOT EXISTS company_identity_curated_review (
                    company_id TEXT NOT NULL, group_id TEXT NOT NULL, match_basis TEXT NOT NULL,
                    curated_name TEXT NOT NULL, review_status TEXT NOT NULL DEFAULT 'pending',
                    PRIMARY KEY(company_id,group_id))''')
                db.execute('''CREATE TABLE IF NOT EXISTS company_identity_official_evidence (
                    group_id TEXT NOT NULL, source_url TEXT NOT NULL, source_publisher TEXT NOT NULL,
                    official_name TEXT NOT NULL, identifier TEXT NOT NULL DEFAULT '',
                    observed_at TEXT NOT NULL, review_status TEXT NOT NULL DEFAULT 'unreviewed',
                    PRIMARY KEY(group_id,source_url,identifier))''')
                db.execute('CREATE INDEX IF NOT EXISTS idx_cic_type ON company_identity_candidates(candidate_type)')
                db.execute('CREATE INDEX IF NOT EXISTS idx_cic_stem ON company_identity_candidates(normalized_stem)')
                db.execute('DELETE FROM company_identity_candidates')
                db.executemany('INSERT INTO company_identity_candidates VALUES (?,?,?,?,?,?,?,?)', identities)
                # Preserve reviewer decisions on reruns; do not delete review tables.
                db.executemany('''INSERT OR IGNORE INTO company_identity_duplicate_review
                    (left_group_id,right_group_id,match_basis,normalized_stem) VALUES (?,?,?,?)''', duplicates)
                db.executemany('''INSERT OR IGNORE INTO company_identity_curated_review
                    (company_id,group_id,match_basis,curated_name) VALUES (?,?,?,?)''', matches)
            result['status'] = 'imported'
        return result


def import_evidence(database, csv_path, apply=False):
    with Path(csv_path).open(encoding='utf-8-sig', newline='') as fh:
        reader = csv.DictReader(fh)
        fields = {'group_id','source_url','source_publisher','official_name','observed_at'}
        if not fields.issubset(reader.fieldnames or []):
            raise ValueError('Evidence CSV missing required columns: ' + ','.join(sorted(fields)))
        rows = []
        for row in reader:
            vals = [row.get(k, '').strip() for k in ('group_id','source_url','source_publisher','official_name','observed_at')]
            if not all(vals) or not vals[1].startswith('https://'):
                raise ValueError('Evidence must include nonempty fields and HTTPS source_url')
            rows.append((vals[0],vals[1],vals[2],vals[3],row.get('identifier','').strip(),vals[4]))
    with closing(connect(database, readonly=not apply)) as db:
        if apply:
            known = {r[0] for r in db.execute('SELECT group_id FROM company_identity_candidates')}
            if any(row[0] not in known for row in rows):
                raise ValueError('Evidence references unknown group_id')
            with db:
                db.executemany('''INSERT OR IGNORE INTO company_identity_official_evidence
                    (group_id,source_url,source_publisher,official_name,identifier,observed_at) VALUES (?,?,?,?,?,?)''', rows)
        return {'mode':'apply' if apply else 'dry-run', 'evidence_rows':len(rows), 'status':'imported' if apply else 'ready',
                'note':'Submitted official evidence remains unreviewed; source URLs are not independently checked.'}


def audit(database=DEFAULT_DB):
    with closing(connect(database, readonly=True)) as db:
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        required = {'company_identity_candidates','company_identity_duplicate_review','company_identity_curated_review','company_identity_official_evidence'}
        if not required.issubset(tables):
            raise ValueError('Run --apply before --audit')
        count = lambda table: db.execute('SELECT count(*) FROM ' + table).fetchone()[0]
        return {'status':'ok','candidates':count('company_identity_candidates'),
                'duplicate_review_pairs':count('company_identity_duplicate_review'),
                'curated_review_pairs':count('company_identity_curated_review'),
                'official_evidence_rows':count('company_identity_official_evidence'),
                'verified_legal_entities':0,
                'note':'This pipeline does not promote any candidate to verified legal entity.'}


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--database', default=str(DEFAULT_DB))
    p.add_argument('--curated-csv', default=None)
    p.add_argument('--evidence-csv')
    p.add_argument('--apply', action='store_true')
    p.add_argument('--audit', action='store_true')
    p.add_argument('--output')
    args = p.parse_args()
    result = (audit(args.database) if args.audit else
              import_evidence(args.database,args.evidence_csv,args.apply) if args.evidence_csv else
              run(args.database,args.curated_csv,args.apply))
    payload = json.dumps(result,ensure_ascii=False,indent=2)
    if args.output:
        out = Path(args.output);out.parent.mkdir(parents=True,exist_ok=True);out.write_text(payload+'\n',encoding='utf-8')
    print(payload)

if __name__ == '__main__':
    main()
