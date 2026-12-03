"""Phase 10-M: read-only SEC website evidence and HTTPS diagnostics.

No candidate approval, identity linking, or DB writes are performed.
"""
import argparse
from contextlib import closing
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sqlite3
import ssl
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, build_opener, HTTPSHandler, HTTPRedirectHandler

class SafeRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urlparse(newurl).scheme != 'https':
            raise ValueError('non_https_redirect')
        return super().redirect_request(req, fp, code, msg, headers, newurl)

def inspect_url(url, timeout=8):
    parsed = urlparse(url)
    if parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password:
        return {'status':'invalid_url'}
    opener = build_opener(SafeRedirect(), HTTPSHandler(context=ssl.create_default_context()))
    req = Request(url, headers={'User-Agent':'KOTRA Website Verification (read-only)'}, method='HEAD')
    try:
        with opener.open(req, timeout=timeout) as response:
            final = response.geturl()
            return {'status':'reachable' if 200 <= response.status < 400 else 'http_error',
                    'http_status':response.status,'final_url':final,
                    'same_host':urlparse(final).hostname == parsed.hostname}
    except HTTPError as exc:
        return {'status':'http_error','http_status':exc.code}
    except (URLError,TimeoutError,OSError,ValueError) as exc:
        return {'status':'network_error','error_type':type(exc).__name__}

def classify_evidence(excerpt, url):
    text = ' '.join((excerpt or '').split()).lower()
    host = (urlparse(url).hostname or '').lower()
    if not host or host not in text:
        return 'insufficient_excerpt'
    if re.search(r'\bour (?:corporate )?(?:internet address|website|web site) is\b|\badditional information about .{1,90} is available on our website at\b', text):
        return 'explicit_self_reference'
    return 'contextual_website_mention'

def audit(db_path, online=False, timeout=8):
    path=Path(db_path).resolve()
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as db:
        table=db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='company_sec_website_candidates'").fetchone()
        if not table: raise RuntimeError('website candidate table missing')
        rows=db.execute('SELECT cik,filing_url,website_url,source_sha256,evidence_excerpt,review_status FROM company_sec_website_candidates ORDER BY cik,website_url').fetchall()
        output=[]
        for cik,filing,url,sha,evidence,status in rows:
            valid_cik=bool(re.fullmatch(r'\d{10}',str(cik)))
            filing_host=urlparse(filing).hostname
            valid_filing=urlparse(filing).scheme=='https' and filing_host=='www.sec.gov' and urlparse(filing).path.startswith('/Archives/edgar/data/')
            valid_sha=bool(re.fullmatch(r'[a-f0-9]{64}',str(sha)))
            entry={'cik':cik,'website_url':url,'filing_url':filing,'review_status':status,
                   'valid_cik':valid_cik,'valid_sec_filing_url':valid_filing,'valid_sha256':valid_sha,
                   'evidence_type':classify_evidence(evidence,url),'verification_status':'pending_human_review'}
            entry['network']=inspect_url(url,timeout) if online else {'status':'not_checked'}
            output.append(entry)
    return {'mode':'read_only_website_verification','generated_at_utc':datetime.now(timezone.utc).isoformat(),
            'online':online,'total':len(output),'auto_approved':0,'database_modified':False,'items':output}

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--db',default='runtime/epa_facility_candidates.sqlite')
    p.add_argument('--out',required=True)
    p.add_argument('--online',action='store_true')
    p.add_argument('--timeout',type=float,default=8)
    a=p.parse_args()
    result=audit(a.db,a.online,a.timeout)
    target=Path(a.out);target.parent.mkdir(parents=True,exist_ok=True)
    target.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'total':result['total'],'online':result['online'],'auto_approved':0,'report':str(target)}))
if __name__=='__main__': main()
