'Monthly Census snapshots and Federal Register leads for review.'
import datetime as dt
import json
from urllib.parse import urlencode, urlsplit
from urllib.request import urlopen
from api.product_intelligence import HS, read_period
from scripts.collect_product_trade import ROOT, collect


def policies():
    url = 'https://www.federalregister.gov/api/v1/documents.json?' + urlencode({
        'conditions[term]': 'semiconductor', 'per_page': 30, 'order': 'newest'})
    with urlopen(url, timeout=30) as response:
        rows = json.loads(response.read(4000000))['results']
    now = dt.datetime.now(dt.timezone.utc)
    items = []
    for row in rows:
        link = urlsplit(row['html_url'])
        if link.scheme != 'https' or link.hostname != 'www.federalregister.gov':
            continue
        items.append({k:row.get(k) for k in ('title','html_url','publication_date','effective_on','document_number')})
    if not items:
        raise ValueError('No policy documents')
    folder = ROOT/'runtime/policy_review'
    folder.mkdir(exist_ok=True,parents=True)
    with (folder/now.strftime('%Y%m%dT%H%M%S%f.json')).open('x',encoding='utf8') as stream:
        json.dump(dict(source=url,retrieved_at=now.isoformat(),items=items,status='unverified'),stream)
    print('Policy leads',len(items))


def refresh(period):
    results=collect(period=period)
    folder=ROOT/'runtime/product_trade'/period
    if period=='2026-09':
        folder=folder.parent
    for code in HS.values():
        if sum(r['hs6']==code and r['status'] in ('cached','downloaded') for r in results)!=2:
            continue
        item=read_period(folder,code)
        if item['period']!=period or item['world_total'] is None or not item['rows']:
            raise ValueError('Incomplete trade data')
        if period!='2026-09':
            (folder/(code+'.ready')).touch()
    return len(results)==10 and all(r['status'] in ('cached','downloaded') for r in results)


def run():
    today=dt.date.today().replace(day=1)
    month=(today-dt.timedelta(days=1)).replace(day=1)-dt.timedelta(days=1)
    errors=[]
    for task in (policies,lambda:refresh(month.strftime('%Y-%m'))):
        try:
            if task() is False:
                errors.append('Incomplete snapshots')
        except Exception as exc:
            errors.append(type(exc).__name__)
    if errors:
        raise RuntimeError(str(errors))


def schedule():
    # Run in the local app process only. Never queue a second concurrent run.
    import threading
    import time
    def worker():
        stamp=ROOT/'runtime/last_refresh_ok'
        while True:
            if not stamp.exists() or time.time()-stamp.stat().st_mtime>=7*86400:
                try:
                    run()
                    stamp.touch()
                except Exception as exc:
                    print('Public refresh failed',type(exc).__name__,flush=True)
            time.sleep(86400)
    threading.Thread(target=worker,daemon=True).start()


if __name__=='__main__':
    run()
