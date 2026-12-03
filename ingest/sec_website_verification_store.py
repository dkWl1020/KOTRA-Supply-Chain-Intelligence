# Import prior Phase 10-M audit as immutable observations, never approvals.
import argparse
from contextlib import closing
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sqlite3
from urllib.parse import urlparse

ALLOWED_NETWORK = {'reachable','http_error','network_error','invalid_url','not_checked'}
ALLOWED_EVIDENCE = {'explicit_self_reference','contextual_website_mention','insufficient_excerpt'}

def import_report(database, report_path, apply=False):
    report = json.loads(Path(report_path).read_text(encoding='utf-8'))
    if report.get('mode') != 'read_only_website_verification' or report.get('database_modified') is not False or report.get('auto_approved') != 0:
        raise ValueError('Unexpected verification report')
    checked_at = report.get('generated_at_utc')
    if not isinstance(checked_at,str) or not checked_at:
        raise ValueError('Missing audit timestamp')
    items = report.get('items')
    if not isinstance(items,list): raise ValueError('Missing audit items')
    uri = Path(database).resolve().as_uri() + ('?mode=rw' if apply else '?mode=ro')
    with closing(sqlite3.connect(uri,uri=True,timeout=30)) as db:
        rows = db.execute('SELECT cik,filing_url,website_url,source_sha256,review_status FROM company_sec_website_candidates').fetchall()
        lookup = {(str(c),f,w):(sha,status) for c,f,w,sha,status in rows}
        accepted=[]; rejected=[]; seen=set()
        for item in items:
            if not isinstance(item,dict): rejected.append('malformed_item');continue
            cik=item.get('cik'); filing=item.get('filing_url'); website=item.get('website_url')
            key=(cik,filing,website)
            if key in seen: rejected.append('duplicate_in_report');continue
            seen.add(key)
            known=lookup.get(key)
            net=item.get('network') or {}
            net_status=net.get('status')
            evidence=item.get('evidence_type')
            if (not known or known[1]!='pending' or not all(item.get(k) is True for k in ('valid_cik','valid_sec_filing_url','valid_sha256'))
                or net_status not in ALLOWED_NETWORK or evidence not in ALLOWED_EVIDENCE):
                rejected.append({'cik':cik,'reason':'candidate_or_evidence_mismatch'});continue
            accepted.append((cik,filing,website,known[0],checked_at,evidence,net_status,
                             net.get('http_status'),net.get('final_url')))
        if rejected: raise ValueError('Report mismatch: '+json.dumps(rejected))
        inserted=0;existing=0
        if apply:
            with db:
                db.execute('''CREATE TABLE IF NOT EXISTS company_sec_website_verification_history (
                  id INTEGER PRIMARY KEY, cik TEXT NOT NULL, filing_url TEXT NOT NULL,
                  website_url TEXT NOT NULL, source_sha256 TEXT NOT NULL,
                  checked_at TEXT NOT NULL, evidence_type TEXT NOT NULL,
                  network_status TEXT NOT NULL, http_status INTEGER, final_url TEXT,
                  UNIQUE(cik,filing_url,website_url,checked_at))''')
                for row in accepted:
                    before=db.total_changes
                    db.execute('''INSERT OR IGNORE INTO company_sec_website_verification_history
                      (cik,filing_url,website_url,source_sha256,checked_at,evidence_type,network_status,http_status,final_url)
                      VALUES (?,?,?,?,?,?,?,?,?)''',row)
                    if db.total_changes>before:inserted+=1
                    else:existing+=1
    return {'mode':'apply' if apply else 'dry_run','matched':len(accepted),'inserted':inserted,
            'existing':existing,'approved':0,'identity_linked':False,'candidate_status_unchanged':True}

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--db',default='runtime/epa_facility_candidates.sqlite')
    p.add_argument('--report',required=True)
    p.add_argument('--out',required=True)
    p.add_argument('--apply',action='store_true')
    args=p.parse_args()
    result=import_report(args.db,args.report,args.apply)
    path=Path(args.out);path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result))
if __name__=='__main__':main()
