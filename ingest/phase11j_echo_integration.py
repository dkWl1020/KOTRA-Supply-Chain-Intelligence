"""Materialize EPA ECHO DFR evidence; never infer ownership from facility names."""
import argparse
import json
import re
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path
from urllib.parse import urlsplit, parse_qs

PROFILE = 'frs_echo_facility_profile'
CODES = 'frs_echo_industry_codes'
RAW = 'frs_echo_external_evidence'
DDL = (
    '''CREATE TABLE IF NOT EXISTS frs_echo_facility_profile (
    registry_id TEXT PRIMARY KEY, response_sha256 TEXT NOT NULL,
    fetched_at_utc TEXT NOT NULL, profile_json TEXT NOT NULL)''',
    '''CREATE TABLE IF NOT EXISTS frs_echo_industry_codes (
    registry_id TEXT NOT NULL, scheme TEXT NOT NULL, code TEXT NOT NULL,
    PRIMARY KEY(registry_id,scheme,code))''',
    'CREATE INDEX IF NOT EXISTS idx_echo_industry_lookup ON frs_echo_industry_codes(scheme,code,registry_id)',
)


def objects(value):
    return [x for x in value if isinstance(x, dict)] if isinstance(value, list) else []


def obj(value):
    return value if isinstance(value, dict) else {}


def text(value):
    return str(value).strip() if isinstance(value, (str, int, float)) and not isinstance(value, bool) else ''


def fields(row, keys):
    return {k: text(row.get(k)) for k in keys if text(row.get(k))}


def extract(row):
    rid = row['registry_id']
    if row['fetch_status'] != 'downloaded' or row['http_status'] != 200 or row['review_status'] == 'rejected':
        raise ValueError('not_usable')
    if not re.fullmatch(r'[0-9]{12}', rid) or not re.fullmatch(r'[a-f0-9]{64}', row['response_sha256'] or ''):
        raise ValueError('invalid_provenance')
    url = urlsplit(row['endpoint_url'])
    if (url.scheme, url.netloc, url.path) != ('https','echodata.epa.gov','/echo/dfr_rest_services.get_dfr') or parse_qs(url.query).get('p_id') != [rid]:
        raise ValueError('invalid_endpoint')
    try:
        result = obj(obj(json.loads(row['response_json'])).get('Results'))
    except (TypeError, ValueError):
        raise ValueError('invalid_json') from None
    if result.get('Message') != 'Success' or text(result.get('RegistryID')) != rid:
        raise ValueError('response_not_matching_success')
    permits = objects(result.get('Permits'))
    # The FRS record must explicitly identify the requested site.
    if not any(p.get('EPASystem') == 'FRS' and text(p.get('SourceID')) == rid for p in permits):
        raise ValueError('missing_matching_frs_permit')
    permit_keys = ('EPASystem','SourceID','Statute','FacilityName','FacilityStreet','FacilityCity',
                   'FacilityState','FacilityZip','FacilityCountyName','FacilityStatus','ExpDate','Universe')
    records = []
    seen = set()
    for p in permits:
        record = fields(p, permit_keys)
        if not record.get('EPASystem') or not record.get('SourceID'):
            continue
        key = json.dumps(record, sort_keys=True)
        if key not in seen:
            records.append(record); seen.add(key)
    valid_sources = {(p['EPASystem'],p['SourceID']) for p in records}
    codes = {}
    for scheme, pattern in (('NAICS',r'[0-9]{2,6}'), ('SIC',r'[0-9]{4}')):
        found = []
        seen = set()
        def add(p, raw, description=''):
            system, source = text(p.get('EPASystem')), text(p.get('SourceID'))
            if (system, source) not in valid_sources:
                return
            for code in re.split(r'[,;|/\s]+', text(raw)):
                if not re.fullmatch(pattern, code):
                    continue
                key = (code, system, source, description)
                if key not in seen:
                    found.append({'code':code,'system':system,'source_id':source,'description':description}); seen.add(key)
        for section in objects(obj(result.get(scheme)).get('Sources')):
            for p in objects(section.get(scheme+'Codes')):
                add(p,p.get(scheme+'Code'),text(p.get(scheme+'Desc')))
        for p in permits:
            add(p,p.get(scheme))
        codes[scheme] = sorted(found,key=lambda p:(p['code'],p['system'],p['source_id'],p['description']))
    compliance = [fields(p, ('Statute','CurrentStatus','LastInspection','Inspections','QtrsInNC','QtrsInSNC','TotalPenalties'))
                  for p in objects(obj(result.get('EnforcementComplianceSummaries')).get('Summaries'))]
    dates = [fields(p,('EPASystem','SystemExtractDate')) for p in objects(obj(result.get('SystemExtractDates')).get('Dates'))]
    spatial = obj(result.get('SpatialMetadata'))
    geo = fields(spatial,('Latitude83','Longitude83','CollectionMethod','ReferencePoint','CalculatedAccuracy','CoordinateSourceSystem','CoordinateSourceSystemId')) if text(spatial.get('RegistryID')) == rid else {}
    return {'registry_id':rid,'source_url':'https://echo.epa.gov/detailed-facility-report?fid='+rid,
            'endpoint_url':row['endpoint_url'],'response_sha256':row['response_sha256'],
            'fetched_at_utc':row['fetched_at_utc'],'permits':records,'naics':codes['NAICS'],'sic':codes['SIC'],
            'industry_label':text(result.get('Industries')),'compliance': [p for p in compliance if p],
            'system_extract_dates':[p for p in dates if p], 'reported_coordinates':geo,
            'ownership_verified':False,'operator_verified':False,'manufacturing_verified':False,
            'note':'EPA ECHO reported facility/permit names and industry codes; not verified ownership, operation or manufacturing. Coordinates not substituted.'}


def available(db):
    return {PROFILE,CODES,RAW} <= {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def get_profile(db, rid):
    if not available(db):
        return None
    row = db.execute('''SELECT p.profile_json FROM frs_echo_facility_profile p
        JOIN frs_echo_external_evidence r ON r.registry_id=p.registry_id AND r.response_sha256=p.response_sha256
        WHERE p.registry_id=? AND r.fetch_status='downloaded' AND r.http_status=200 AND r.review_status!='rejected' ''',(rid,)).fetchone()
    return json.loads(row[0]) if row else None


def run(path, apply=False):
    path=Path(path).resolve(strict=True)
    with closing(sqlite3.connect(path if apply else path.as_uri()+'?mode=ro',uri=not apply,timeout=30)) as db:
        db.row_factory=sqlite3.Row
        # One transaction: snapshot, extraction, replacement of derived tables only.
        with db:
            db.execute('BEGIN IMMEDIATE' if apply else 'BEGIN')
            stats=Counter(); invalid=Counter(); profiles=[]; codes=[]
            rows=db.execute('''SELECT r.*, f.registry_id AS known_registry, e.naics_json AS old_naics,
                e.industry_status AS old_status FROM frs_echo_external_evidence r
                LEFT JOIN frs_national_facility f ON f.registry_id=r.registry_id
                LEFT JOIN frs_facility_enrichment e ON e.registry_id=r.registry_id ORDER BY r.registry_id''')
            for row in rows:
                stats['raw_rows']+=1
                if row['known_registry'] is None:
                    invalid['unknown_registry']+=1; continue
                try:
                    p=extract(row)
                except ValueError as exc:
                    invalid[str(exc)]+=1; continue
                rid=p['registry_id']; stats['valid_profiles']+=1
                profiles.append((rid,p['response_sha256'],p['fetched_at_utc'],json.dumps(p,ensure_ascii=False)))
                for scheme in ('NAICS','SIC'):
                    unique={r['code'] for r in p[scheme.lower()]}
                    codes.extend((rid,scheme,c) for c in sorted(unique))
                    stats['with_'+scheme.lower()]+=bool(unique)
                naics={c['code'] for c in p['naics']}; old=set(json.loads(row['old_naics'] or '[]'))
                stats['with_additional_naics_codes']+=bool(naics-old)
                stats['frs_unknown_with_echo_naics']+=row['old_status']=='unknown' and bool(naics)
                stats['frs_unknown_with_echo_sic_only']+=row['old_status']=='unknown' and not naics and bool(p['sic'])
                stats['with_non_frs_permit']+=any(x['EPASystem']!='FRS' for x in p['permits'])
                stats['with_compliance_summary']+=bool(p['compliance'])
            if apply:
                if not profiles:
                    raise ValueError('No valid ECHO profiles; refusing replacement')
                for sql in DDL: db.execute(sql)
                db.execute('DELETE FROM frs_echo_industry_codes')
                db.execute('DELETE FROM frs_echo_facility_profile')
                db.executemany('INSERT INTO frs_echo_facility_profile VALUES (?,?,?,?)',profiles)
                db.executemany('INSERT INTO frs_echo_industry_codes VALUES (?,?,?)',codes)
    return {'mode':'apply' if apply else 'dry_run','counts':dict(stats),'invalid_reasons':dict(invalid),
            'industry_code_rows':len(codes),'written_profiles':len(profiles) if apply else 0,
            'operator_candidates_created':0,'ownership_links_created':0,'original_tables_modified':False,
            'note':'No operator/ownership fields mapped; facility names are not legal entity evidence. FRS classifications unchanged.'}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db',required=True); parser.add_argument('--out',required=True); parser.add_argument('--apply',action='store_true')
    args=parser.parse_args(); result=run(args.db,args.apply)
    out=Path(args.out); out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result,indent=2))

if __name__=='__main__': main()
