"""Complete, auditable NAICS label enrichment for EPA facilities.

Does not alter EPA source records. Supports a vetted official CSV or Census
CBP variable metadata. Never fabricates an industry title for an unknown code.

Examples:
 python -m ingest.naics_full_pipeline --reference data/naics_2017.csv --source-url https://www.census.gov/naics/ --apply
 python -m ingest.naics_full_pipeline --census-metadata --apply
 python -m ingest.naics_full_pipeline --audit
"""
import argparse
import csv
import hashlib
import io
import json
import re
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from ingest.epa_classification_rebuild import codes

VALID_CODE = re.compile(r'\d{2,6}')
METADATA_URL = 'https://api.census.gov/data/2023/cbp/variables/NAICS2017.json'
DDL = '''CREATE TABLE IF NOT EXISTS naics_official_labels (
 code TEXT NOT NULL, vintage TEXT NOT NULL, title TEXT NOT NULL,
 source_url TEXT NOT NULL, source_sha256 TEXT NOT NULL,
 PRIMARY KEY (code,vintage))'''
MAP_DDL = '''CREATE TABLE IF NOT EXISTS epa_facility_naics_labels (
 candidate_id TEXT NOT NULL, code TEXT NOT NULL, vintage TEXT NOT NULL,
 is_primary INTEGER NOT NULL, PRIMARY KEY(candidate_id,code,vintage))'''
INDEX = '''CREATE INDEX IF NOT EXISTS idx_epa_facility_naics_code
 ON epa_facility_naics_labels(code,vintage)'''
VIEW = '''CREATE VIEW epa_facility_industry_enriched AS
 SELECT c.candidate_id,c.name,c.region_id,k.sector,k.naics_primary,
        l.title AS industry_title,l.vintage AS industry_vintage,
        l.source_url AS industry_title_source,
        (SELECT COUNT(*) FROM epa_facility_naics_labels m
          WHERE m.candidate_id=c.candidate_id) AS registered_naics_count
 FROM epa_facility_candidates c
 JOIN epa_facility_classification k ON k.candidate_id=c.candidate_id
 LEFT JOIN naics_official_labels l
 ON l.code=k.naics_primary AND l.vintage='2017' '''


def parse_csv(raw):
    """Accept official CSV headers with common variants; reject ambiguity."""
    text = raw.decode('utf-8-sig')
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise ValueError('Empty reference CSV')
    aliases = {
        'code': {'code','naics','naics code','naics2017','2017 naics code'},
        'title': {'title','description','industry title','naics title','2017 naics title'},
    }
    found = {}
    for key, names in aliases.items():
        matches = [h for h in reader.fieldnames if h.strip().lower() in names]
        if len(matches) != 1:
            raise ValueError('Expected exactly one NAICS '+key+' column')
        found[key] = matches[0]
    labels = {}
    for row in reader:
        code = (row[found['code']] or '').strip()
        title = (row[found['title']] or '').strip()
        if not code and not title:
            continue
        if not VALID_CODE.fullmatch(code) or not title:
            raise ValueError('Invalid NAICS code or title in reference CSV')
        if code in labels and labels[code] != title:
            raise ValueError('Conflicting titles for NAICS '+code)
        labels[code] = title
    if not labels:
        raise ValueError('No NAICS codes found in CSV')
    return labels


def parse_census_metadata(raw):
    """Parse Census API enumeration, only if it supplies explicit code/title pairs."""
    doc = json.loads(raw)
    if not isinstance(doc, dict):
        raise ValueError('Invalid Census metadata')
    values = doc.get('values')
    if not isinstance(values, dict) or not isinstance(values.get('item'), dict):
        raise ValueError('Census metadata has no code-title enumeration; use official CSV')
    labels = {}
    for code, value in values['item'].items():
        if not VALID_CODE.fullmatch(str(code)):
            continue
        if isinstance(value, str):
            title = value.strip()
        elif isinstance(value, dict):
            title = str(value.get('label') or value.get('name') or '').strip()
        else:
            continue
        if title:
            labels[str(code)] = title
    if not labels:
        raise ValueError('Census metadata contains no usable NAICS labels')
    return labels


def fetch_metadata(opener=urlopen):
    req = Request(METADATA_URL, headers={'Accept':'application/json', 'User-Agent':'KOTRA-research/1.0'})
    try:
        with opener(req, timeout=60) as response:
            raw = response.read(8*1024*1024+1)
    except (HTTPError, URLError, TimeoutError) as exc:
        raise ValueError('Official Census metadata request failed') from exc
    if not raw or len(raw)>8*1024*1024:
        raise ValueError('Empty or oversized Census metadata')
    return raw


def _connect_ro(path):
    return sqlite3.connect(path.resolve().as_uri()+'?mode=ro', uri=True)


def _check_schema(db):
    tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    required = {'epa_facility_candidates','epa_facility_classification'}
    if not required <= tables:
        raise ValueError('EPA candidate and classification tables required')


def _load_facilities(db):
    _check_schema(db)
    return list(db.execute('SELECT candidate_id,naics_primary,naics_all,sector FROM epa_facility_classification ORDER BY candidate_id'))


def _summary(rows, labels):
    coverage = Counter()
    missing = Counter()
    invalid = Counter()
    mapping = []
    for candidate, primary, all_codes, sector in rows:
        parsed = codes(all_codes)
        if primary and primary not in parsed:
            invalid['primary_not_in_all_codes'] += 1
        if not parsed:
            invalid['missing_valid_codes'] += 1
        if primary in labels:
            coverage['primary_title'] += 1
        else:
            missing[primary or '(missing)'] += 1
        if parsed and all(code in labels for code in parsed):
            coverage['all_titles'] += 1
        for code in parsed:
            mapping.append((candidate, code, '2017', int(code==primary)))
    return mapping, {
        'facilities': len(rows),
        'primary_title_coverage': coverage['primary_title'],
        'all_codes_title_coverage': coverage['all_titles'],
        'missing_primary_title': len(rows)-coverage['primary_title'],
        'unmapped_primary_codes': [{'code':k,'facilities':v} for k,v in missing.most_common(100)],
        'classification_anomalies': dict(invalid),
        'facility_naics_links': len(mapping),
        'reference_codes': len(labels),
    }


def run(database='runtime/epa_facility_candidates.sqlite', reference=None,
        source_url=None, census_metadata=False, apply=False, audit=False,
        vintage='2017', opener=urlopen):
    path = Path(database).resolve()
    if not path.is_file():
        raise FileNotFoundError(path)
    if sum([reference is not None, census_metadata])>1:
        raise ValueError('Choose one reference source')
    if vintage != '2017':
        raise ValueError('This pipeline requires the 2017 NAICS vintage; no automatic crosswalk')
    if reference is not None:
        if not source_url or not source_url.startswith('https://'):
            raise ValueError('Official HTTPS source URL required')
        raw = Path(reference).read_bytes()
        labels = parse_csv(raw)
        origin = source_url
    elif census_metadata:
        raw = fetch_metadata(opener)
        labels = parse_census_metadata(raw)
        origin = METADATA_URL
    else:
        raw = None
        labels = {}
        origin = None
    with closing(_connect_ro(path)) as db:
        rows = _load_facilities(db)
        if raw is None:
            if 'naics_official_labels' in {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}:
                labels = dict(db.execute("SELECT code,title FROM naics_official_labels WHERE vintage='2017'"))
    links, summary = _summary(rows, labels)
    summary.update({'mode':'apply' if apply else 'dry-run','reference_source':origin,
                    'reference_sha256':hashlib.sha256(raw).hexdigest() if raw else None})
    if apply:
        if raw is None and not labels:
            raise ValueError('No official reference labels to import; supply --reference or --census-metadata')
        with closing(sqlite3.connect(path)) as db:
            with db:
                db.execute(DDL)
                db.execute(MAP_DDL)
                db.execute(INDEX)
                if raw is not None:
                    db.executemany('''INSERT INTO naics_official_labels
                      (code,vintage,title,source_url,source_sha256) VALUES (?,?,?,?,?)
                      ON CONFLICT(code,vintage) DO UPDATE SET
                      title=excluded.title,source_url=excluded.source_url,
                      source_sha256=excluded.source_sha256''',
                      [(code,vintage,title,origin,summary['reference_sha256']) for code,title in labels.items()])
                db.execute("DELETE FROM epa_facility_naics_labels WHERE vintage='2017'")
                db.executemany('''INSERT INTO epa_facility_naics_labels
                     (candidate_id,code,vintage,is_primary) VALUES (?,?,?,?)''',links)
                db.execute('DROP VIEW IF EXISTS epa_facility_industry_enriched')
                db.execute(VIEW)
        summary['status']='imported'
    else:
        summary['status']='ready'
    summary['note']='Official NAICS labels describe registered industry codes, not proven facility activities.'
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database',type=Path,default=Path('runtime/epa_facility_candidates.sqlite'))
    parser.add_argument('--reference',type=Path)
    parser.add_argument('--source-url')
    parser.add_argument('--census-metadata',action='store_true')
    parser.add_argument('--audit',action='store_true')
    parser.add_argument('--apply',action='store_true')
    parser.add_argument('--output',type=Path)
    args = parser.parse_args()
    report = run(args.database,args.reference,args.source_url,args.census_metadata,args.apply,args.audit)
    result = json.dumps(report,ensure_ascii=False,indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True,exist_ok=True)
        args.output.write_text(result+'\n',encoding='utf-8')
    print(result)

if __name__=='__main__':
    main()
