"""SEC filing website evidence: conservative pending-only candidates."""
import argparse
from contextlib import closing
import hashlib
import json
from pathlib import Path
import re
import sqlite3
from urllib.parse import urlparse

_PATTERN = re.compile(r'(?i)(?:our\s+(?:corporate\s+)?(?:internet\s+address|website|web\s+site)\s+is|our\s+website\s+at|on\s+(?:the\s+)?(?:investor\s+relations\s+pages\s+of\s+)?our\s+website\s*,?)\s*[:\s]*(?:https?://)?(www\.[a-z0-9][a-z0-9.-]*\.[a-z]{2,})(?:/[^\s<>]*)?')

def extract_website(text):
    if not isinstance(text, str): return []
    result = []
    for match in _PATTERN.finditer(text):
        host = match.group(1).lower().rstrip('.,;:)')
        if host in ('www.sec.gov',) or not re.fullmatch(r'www\.[a-z0-9.-]+\.[a-z]{2,}', host): continue
        evidence = text[max(0, match.start()-100):min(len(text),match.end()+100)].strip()
        item = {'website_url': 'https://'+host, 'evidence_excerpt': evidence}
        if item['website_url'] not in {r['website_url'] for r in result}: result.append(item)
    return result

def audit(database, cache_dir, apply=False):
    dbpath=Path(database).resolve()
    uri=dbpath.as_uri()+'?mode='+('rw' if apply else 'ro')
    results=[]; mismatch=[]; website=[]
    with closing(sqlite3.connect(uri,uri=True,timeout=20)) as db:
        rows=db.execute('SELECT cik,filing_url,source_sha256,review_status FROM company_sec_business_candidates').fetchall()
        for cik,url,sha,status in rows:
            cik=str(cik).zfill(10)
            path=Path(cache_dir)/(cik+'.json')
            if not path.is_file(): mismatch.append({'cik':cik,'reason':'cache_missing'});continue
            try: record=json.loads(path.read_text(encoding='utf-8'))
            except (ValueError, OSError): mismatch.append({'cik':cik,'reason':'cache_unreadable'});continue
            if (record.get('cik')!=cik or record.get('filing_url')!=url or record.get('source_sha256')!=sha):
                mismatch.append({'cik':cik,'reason':'identity_or_source_mismatch'});continue
            results.append({'cik':cik,'filing_url':url,'cache_match':True,'review_status':status})
            if status != 'pending': continue
            for item in extract_website(record.get('excerpt','')):
                website.append({'cik':cik,'filing_url':url,'source_sha256':sha,**item})
        inserted=0;existing=0
        if apply:
            with db:
                db.execute('''CREATE TABLE IF NOT EXISTS company_sec_website_candidates (
                  cik TEXT NOT NULL, filing_url TEXT NOT NULL, website_url TEXT NOT NULL,
                  source_sha256 TEXT NOT NULL, evidence_excerpt TEXT NOT NULL,
                  review_status TEXT NOT NULL DEFAULT 'pending',
                  PRIMARY KEY(cik,filing_url,website_url))''')
                for item in website:
                    before=db.total_changes
                    db.execute('''INSERT OR IGNORE INTO company_sec_website_candidates
                      (cik,filing_url,website_url,source_sha256,evidence_excerpt,review_status)
                      VALUES (?,?,?,?,?,'pending')''',
                      (item['cik'],item['filing_url'],item['website_url'],item['source_sha256'],item['evidence_excerpt']))
                    if db.total_changes>before:inserted+=1
                    else:existing+=1
    return {'mode':'apply' if apply else 'dry_run','db_candidates':len(rows),
            'matched_cache':len(results),'mismatches':mismatch,'website_candidates':website,
            'inserted':inserted,'existing':existing,'approved':0,'identity_linked':False,
            'note':'Filing mentions are unverified website candidates; no public profile updates.'}

def get_website_candidates(database,cik):
    if not re.fullmatch(r'\d{1,10}',str(cik)):raise ValueError('Invalid CIK')
    cik=str(cik).zfill(10)
    with closing(sqlite3.connect(Path(database).resolve().as_uri()+'?mode=ro',uri=True)) as db:
        exists=db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='company_sec_website_candidates'").fetchone()
        if not exists:return {'cik':cik,'candidates':[]}
        has_history=db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='company_sec_website_verification_history'").fetchone()
        if has_history:
            rows=db.execute('''SELECT w.website_url,w.filing_url,w.review_status,
              (SELECT h.network_status FROM company_sec_website_verification_history h
               WHERE h.cik=w.cik AND h.filing_url=w.filing_url AND h.website_url=w.website_url
               ORDER BY h.checked_at DESC, h.id DESC LIMIT 1),
              (SELECT h.evidence_type FROM company_sec_website_verification_history h
               WHERE h.cik=w.cik AND h.filing_url=w.filing_url AND h.website_url=w.website_url
               ORDER BY h.checked_at DESC, h.id DESC LIMIT 1)
              FROM company_sec_website_candidates w WHERE w.cik=? ORDER BY w.filing_url LIMIT 20''',(cik,)).fetchall()
        else:
            rows=[(*r,None,None) for r in db.execute('''SELECT website_url,filing_url,review_status FROM company_sec_website_candidates
                            WHERE cik=? ORDER BY filing_url LIMIT 20''',(cik,)).fetchall()]
    return {'cik':cik,'candidates':[{'website_url':r[0],'filing_url':r[1],
            'review_status':r[2],'latest_network_status':r[3],'evidence_type':r[4], 'published':False,'identity_confirmed':False} for r in rows]}

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--db',default='runtime/epa_facility_candidates.sqlite')
    p.add_argument('--cache-dir',default='runtime/company_official/sec_business_v2')
    p.add_argument('--apply',action='store_true');p.add_argument('--out')
    args=p.parse_args();result=audit(args.db,args.cache_dir,args.apply)
    data=json.dumps(result,ensure_ascii=False,indent=2)
    if args.out:
        target=Path(args.out);target.parent.mkdir(parents=True,exist_ok=True);target.write_text(data+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k not in ('website_candidates','mismatches')},ensure_ascii=False))
if __name__=='__main__':main()
