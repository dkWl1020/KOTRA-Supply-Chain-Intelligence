"""SEC 10-K business-text candidate collection, never automatic identity verification.

Use --collect for a small pilot, --apply to store *unreviewed* candidate excerpts.
Requires KOTRA_SEC_USER_AGENT with a contact email for network access.
"""
import argparse
from contextlib import closing
from datetime import datetime, timezone
from html.parser import HTMLParser
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import time
from urllib.request import Request, urlopen

SEC_BASE = 'https://data.sec.gov/submissions/CIK{}.json'

def _cik(value):
    value = str(value).strip()
    if not value.isdigit() or not 0 < int(value) or len(value) > 10:
        raise ValueError('Invalid CIK')
    return value.zfill(10)

def _check_submission(raw, cik):
    data = json.loads(raw)
    if not isinstance(data, dict) or _cik(data.get('cik', '')) != cik:
        raise ValueError('SEC CIK mismatch')
    return data

DEFAULT_DB = Path('runtime/epa_facility_candidates.sqlite')
DEFAULT_CACHE = Path('runtime/company_official/sec_business')
ARCHIVE = 'https://www.sec.gov/Archives/edgar/data/{}/{}/{}'

class _Text(HTMLParser):
    def __init__(self):
        super().__init__(); self.parts=[]; self.hidden=0
    def handle_starttag(self, tag, attrs):
        if tag in ('script','style'): self.hidden+=1
        if tag in ('p','div','br','h1','h2','h3','tr'): self.parts.append('\n')
    def handle_endtag(self, tag):
        if tag in ('script','style') and self.hidden: self.hidden-=1
        if tag in ('p','div','h1','h2','h3','tr'): self.parts.append('\n')
    def handle_data(self, data):
        if not self.hidden: self.parts.append(data)

def latest_10k(submissions):
    recent=(submissions.get('filings') or {}).get('recent') or {}
    fields=('form','accessionNumber','primaryDocument','filingDate')
    values=[recent.get(k) or [] for k in fields]
    for form, accession, document, date in zip(*values):
        if form != '10-K': continue
        if not re.fullmatch(r'\d{10}-\d{2}-\d{6}',str(accession)): continue
        if not re.fullmatch(r'[A-Za-z0-9_.-]+',str(document)) or '..' in document: continue
        return {'accession':accession,'document':document,'filing_date':date}
    return None

# Deliberately conservative: ambiguous headings are not publishable descriptions.
_ITEM1 = re.compile(r"(?im)^\s*item\s+1\s*[.\-:]?\s*(?:business|description of business)\s*$")
_ITEM1A = re.compile(r"(?im)^\s*item\s+1a\s*[.\-:]?\s*risk\s+factors\s*$")
_OTHER_ITEM = re.compile(r"(?im)^\s*item\s+(?:1b|1c|2)\s*[.\-:]?\s*[^\n]{0,100}$")

def extract_candidate(raw):
    """Return a complete, bounded Item 1 candidate or an explicit non-success.

    Never select a heading merely because it is last; that can select the TOC.
    The result remains pending human review even when boundaries look plausible.
    """
    text = raw.decode('utf-8', 'replace')
    if '<html' in text[:10000].lower() or '<div' in text[:10000].lower():
        parser = _Text(); parser.feed(text); text = ''.join(parser.parts)
    text = re.sub(r'[ \t\r]+', ' ', text)
    text = re.sub(r'\n{3,}', '\n\n', text)
    starts = list(_ITEM1.finditer(text))
    if not starts:
        return {'excerpt': '', 'extraction_status': 'not_found', 'extraction_flags': ['item1_not_found']}
    candidates = []
    for start in starts:
        endings = [m for pattern in (_ITEM1A, _OTHER_ITEM) for m in pattern.finditer(text, start.end())]
        if not endings:
            continue
        end = min(endings, key=lambda m: m.start())
        body = text[start.end():end.start()].strip()
        if len(body) >= 300 and not re.search(r'(?i)table of contents', body[:400]):
            candidates.append((start, end, body))
    if len(candidates) != 1:
        return {'excerpt': '', 'extraction_status': 'ambiguous_boundaries',
                'extraction_flags': ['item1_candidates_'+str(len(candidates))]}
    start, end, body = candidates[0]
    if len(body) > 100000:
        return {'excerpt': '', 'extraction_status': 'section_too_large',
                'extraction_flags': ['section_exceeds_100000_chars']}
    return {'excerpt': body, 'extraction_status': 'review_required',
            'extraction_flags': [], 'section_length': len(body),
            'section_start': start.end(), 'section_end': end.start(),
            'boundary_heading': end.group().strip()}

def _fetch(url, agent, max_bytes=8_000_000):
    req=Request(url,headers={'User-Agent':agent,'Accept-Encoding':'identity'})
    with urlopen(req,timeout=35) as response: raw=response.read(max_bytes+1)
    if len(raw)>max_bytes: raise ValueError('Response too large')
    return raw

def collect(database=DEFAULT_DB, cache_dir=DEFAULT_CACHE, limit=3, agent=None, delay=0.3):
    if not 1<=limit<=10: raise ValueError('Pilot limit must be 1..10')
    agent=agent or os.environ.get('KOTRA_SEC_USER_AGENT','')
    if '@' not in agent or len(agent)<10: raise ValueError('Set KOTRA_SEC_USER_AGENT (organization + email)')
    cache_dir=Path(cache_dir);cache_dir.mkdir(parents=True,exist_ok=True)
    with closing(sqlite3.connect(f'file:{Path(database).resolve().as_posix()}?mode=ro',uri=True)) as db:
        ciks=[r[0] for r in db.execute('SELECT cik FROM company_sec_profiles ORDER BY cik LIMIT ?', (limit,))]
    results=[]
    for cik in ciks:
        cik=_cik(cik);out=cache_dir/(cik+'.json')
        if out.exists():
            results.append({'cik':cik,'status':'cached'});continue
        try:
            submission_raw=_fetch(SEC_BASE.format(cik),agent)
            submission=_check_submission(submission_raw,cik)
            filing=latest_10k(submission)
            if not filing:
                results.append({'cik':cik,'status':'no_recent_10k'});continue
            url=ARCHIVE.format(int(cik),filing['accession'].replace('-',''),filing['document'])
            raw=_fetch(url,agent)
            candidate=extract_candidate(raw)
            record={'cik':cik,'filing_url':url,'filing_date':filing['filing_date'],
                    'source_sha256':hashlib.sha256(raw).hexdigest(),
                    'collected_at':datetime.now(timezone.utc).isoformat(),**candidate}
            tmp=out.with_suffix('.tmp');tmp.write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding='utf-8');tmp.replace(out)
            results.append({'cik':cik,'status':candidate['extraction_status']})
        except (OSError,ValueError,KeyError,TypeError) as exc:
            results.append({'cik':cik,'status':'failed','error':type(exc).__name__})
        if delay: time.sleep(delay)
    return {'mode':'collect','results':results,'cache_dir':str(cache_dir)}

def apply(database=DEFAULT_DB,cache_dir=DEFAULT_CACHE):
    records=[]
    for path in sorted(Path(cache_dir).glob('*.json')):
        try:
            record=json.loads(path.read_text(encoding='utf-8'))
            cik=_cik(record['cik'])
            if path.stem!=cik or record.get('extraction_status')!='review_required':continue
            if not record.get('filing_url','').startswith('https://www.sec.gov/Archives/'):continue
            records.append(record)
        except (ValueError,KeyError,TypeError):continue
    with closing(sqlite3.connect(database)) as db:
        with db:
            db.execute('''CREATE TABLE IF NOT EXISTS company_sec_business_candidates (
              cik TEXT NOT NULL, filing_url TEXT NOT NULL, filing_date TEXT,
              excerpt TEXT NOT NULL, source_sha256 TEXT NOT NULL,
              collected_at TEXT NOT NULL, review_status TEXT NOT NULL DEFAULT 'pending',
              PRIMARY KEY(cik,filing_url))''')
            db.executemany('''INSERT OR IGNORE INTO company_sec_business_candidates
                (cik,filing_url,filing_date,excerpt,source_sha256,collected_at)
                SELECT ?,?,?,?,?,? WHERE EXISTS(SELECT 1 FROM company_sec_profiles WHERE cik=?)''',
                [(r['cik'],r['filing_url'],r['filing_date'],r['excerpt'],r['source_sha256'],r['collected_at'],r['cik']) for r in records])
            count=db.execute('SELECT COUNT(*) FROM company_sec_business_candidates').fetchone()[0]
    return {'mode':'apply','eligible_cache_records':len(records),'stored_candidates':count,
            'note':'Pending excerpts only; no automatic public business description or FRS identity link.'}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--db',default=str(DEFAULT_DB));p.add_argument('--cache-dir',default=str(DEFAULT_CACHE))
    p.add_argument('--limit',type=int,default=3);p.add_argument('--collect',action='store_true');p.add_argument('--apply',action='store_true')
    p.add_argument('--out');a=p.parse_args()
    if a.collect==a.apply:p.error('Choose exactly one of --collect or --apply')
    result=collect(a.db,a.cache_dir,a.limit) if a.collect else apply(a.db,a.cache_dir)
    output=json.dumps(result,ensure_ascii=False,indent=2)
    if a.out:
        path=Path(a.out);path.parent.mkdir(parents=True,exist_ok=True);path.write_text(output+'\n',encoding='utf-8')
    print(output)
if __name__=='__main__':main()
