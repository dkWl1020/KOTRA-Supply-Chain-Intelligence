"""Read-only event catalog with explicit history, freshness, and uncertainty."""
from contextlib import closing
from datetime import datetime,timedelta,timezone
from pathlib import Path
from .workspace_data import open_readonly


def events(path,params):
    q=params.get('q','').strip();source=params.get('source','');scope=params.get('scope','recent')
    if len(q)>160 or source not in ('','USGS','Federal Register') or scope not in ('recent','history','all'):raise ValueError('Invalid event filters')
    if not Path(path).is_file():return {'rows':[],'total':0,'ready':False,'scope':scope}
    where=[];args=[]
    if q:where.append('(title LIKE ? OR description LIKE ?)');args += ['%'+q+'%']*2
    if source:where.append('source=?');args.append(source)
    cutoff=(datetime.now(timezone.utc)-timedelta(days=30)).isoformat()[:10]
    if scope in ('recent','history'):
        where.append('COALESCE(occurred_at,published_at) '+('>=' if scope=='recent' else '<')+' ?');args.append(cutoff)
    clause=' WHERE '+' AND '.join(where)if where else''
    limit=int(params.get('limit',50));offset=int(params.get('offset',0))
    if not 1<=limit<=100 or offset<0:raise ValueError('Invalid pagination')
    with closing(open_readonly(path)) as db:
        total=db.execute('SELECT COUNT(*) FROM official_events'+clause,args).fetchone()[0]
        rows=[dict(r)for r in db.execute('SELECT id,source,title,event_type,occurred_at,published_at,source_url,description,latitude,longitude,source_alert FROM official_events'+clause+' ORDER BY COALESCE(occurred_at,published_at) DESC,id LIMIT ? OFFSET ?',args+[limit,offset])]
    for row in rows:
        row['ews']={'level':None,'confidence':'unverified','reason':'개별 기업의 직접 영향·노출 근거를 확인하지 않았습니다.'}
        row['impact_status']='not_established'
    return {'rows':rows,'total':total,'ready':True,'scope':scope,'offset':offset,'limit':limit,'note':'Recent means source date within 30 days, not ongoing or confirmed business impact.'}


def detail(path,event_id):
    if not isinstance(event_id,str) or len(event_id)>100:raise ValueError('Invalid event ID')
    if not Path(path).is_file():return None
    with closing(open_readonly(path)) as db:
        row=db.execute('SELECT * FROM official_events WHERE id=?',(event_id,)).fetchone()
    if row:
        from .ews_rules import assess
        item=dict(row);item['ews']=assess(item);return item
    return None
