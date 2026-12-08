"""Version reviewed official source bytes; changes require review, never auto-alert.

Usage: python -m scripts.refresh_risk_sources --source-id ID --limit 3
All writes remain under ignored runtime/risk_sources. Does not initialize any DB.
"""
import argparse
import hashlib
import json
import os
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

ROOT=Path(__file__).resolve().parents[1]


def refresh(root=ROOT, identifiers=(), limit=3, opener=None):
    root=Path(root);reference=json.loads((root/'data/issue_dossiers.json').read_text(encoding='utf8'))
    sources=[s for s in reference['sources'] if not identifiers or s['id'] in identifiers]
    if set(identifiers)-{s['id'] for s in sources}:raise ValueError('Unknown reference source ID')
    if not 1<=limit<=20:raise ValueError('Refresh limit must be 1..20')
    folder=root/'runtime/risk_sources';folder.mkdir(parents=True,exist_ok=True)
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ');rows=[]
    for source in sources[:limit]:
        parsed=urlsplit(source['url'])
        if parsed.scheme!='https' or parsed.username or parsed.password:raise ValueError('Reviewed HTTPS URL required')
        agent='KOTRA-Source-Review/1.0'
        if parsed.hostname in ('sec.gov','www.sec.gov','data.sec.gov'):
            agent=os.environ.get('KOTRA_SEC_USER_AGENT')
            if not agent:
                rows.append({'source_id':source['id'],'status':'sec_identity_required'})
                continue
        request=urllib.request.Request(source['url'],headers={'User-Agent':agent,'Accept':'text/html,application/pdf;q=0.9'})
        try:
            with (opener or urllib.request.urlopen)(request,timeout=25) as response:
                redirected=urlsplit(response.geturl()) if hasattr(response,'geturl') else parsed
                if redirected.hostname!=parsed.hostname:raise ValueError('Cross-host redirect needs source review')
                raw=response.read(3_000_001)
            if len(raw)>3_000_000:raise ValueError('Source exceeds reviewed size bound')
            digest=hashlib.sha256(raw).hexdigest();identifier=hashlib.sha256(source['id'].encode()).hexdigest()[:16]
            previous=folder/(identifier+'.json');prior=json.loads(previous.read_text()) if previous.exists() else None
            artifact=folder/(identifier+'_'+digest+'.bin')
            if not artifact.exists():artifact.write_bytes(raw)
            row={'source_id':source['id'],'url':source['url'],'sha256':digest,'observed_at':stamp,
                 'status':'changed_needs_review' if prior and prior['sha256']!=digest else 'unchanged' if prior else 'first_snapshot_needs_review',
                 'artifact':artifact.name,'fact_extraction':'not_performed','public_alert_created':False}
            temporary=folder/(identifier+'.tmp');temporary.write_text(json.dumps(row,ensure_ascii=False,indent=2),encoding='utf8');temporary.replace(previous);rows.append(row)
        except urllib.error.HTTPError as exc:
            rows.append({'source_id':source['id'],'status':'blocked' if exc.code in (403,429) else 'http_error','http_status':exc.code})
            if exc.code in (403,429):break
        except Exception as exc:
            rows.append({'source_id':source['id'],'status':'fetch_failed','error_type':type(exc).__name__})
    report={'schema_version':1,'run_id':stamp,'rows':rows,'semantics':'Source-byte change candidates only; no new facts or alerts are automatically promoted.'}
    (folder/('run_'+stamp+'.json')).write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--source-id',action='append',default=[]);parser.add_argument('--limit',type=int,default=3)
    args=parser.parse_args();report=refresh(identifiers=args.source_id,limit=args.limit)
    print(json.dumps(report,ensure_ascii=False))
    raise SystemExit(1 if any(r['status'] in ('blocked','http_error','fetch_failed','sec_identity_required') for r in report['rows']) else 0)
