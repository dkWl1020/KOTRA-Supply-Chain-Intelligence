"""Evidence-backed core incidents and dated regulations; no inferred business damages."""
from contextlib import closing
from datetime import date
from .workspace_data import open_readonly
from .supply_chain_data import https,network,reference

def activity(core_db,region='',company=''):
 with closing(open_readonly(core_db))as db:
  evidence={}
  for row in db.execute("SELECT e.record_id,e.support_type,e.review_status,s.url,s.title,s.published_at FROM evidence e JOIN sources s ON s.source_id=e.source_id WHERE e.record_type IN ('event','events','regulation','regulations')"):
   r=dict(row)
   if not https(r['url'])or r['review_status']=='rejected'or any(w in (r['support_type']or'').lower()for w in ('synthetic','fixture','hypothesis')):continue
   evidence.setdefault(r['record_id'],[]).append({'url':r['url'],'title':r['title'],'published_at':r['published_at']})
  impacts=[dict(r)for r in db.execute('SELECT * FROM event_impacts')]
  rows=[]
  for row in db.execute('SELECT * FROM events ORDER BY COALESCE(occurred_at,announced_at) DESC'):
   r=dict(row)
   if not evidence.get(r['event_id']):continue
   if region and r.get('location_ref')!=region:continue
   direct=[i for i in impacts if i['event_id']==r['event_id'] and i.get('assessment_status')=='documented_historical']
   if company and not any(i['target_type']=='companies'and i['target_id']==company for i in direct):continue
   r.update(sources=evidence[r['event_id']],impacts=direct,temporal_status='history' if r.get('is_replay') or r.get('event_status')in('historical','ended') else 'source_record',risk_level=None)
   rows.append(r)
  regulations=[dict(r)for r in db.execute('SELECT * FROM regulations') if evidence.get(r['regulation_id'])]
  for r in regulations:r['sources']=evidence[r['regulation_id']]
 return {'rows':rows,'regulations':regulations}

def detail(core_db,identifier):
 row=next((r for r in activity(core_db)['rows']if r['event_id']==identifier),None)
 if not row:raise ValueError('Unknown event')
 paths=[]
 for impact in row['impacts']:
  if impact['target_type']=='companies':
   try:paths.append({'assessment':impact['impact_description'],'temporal_status':row['temporal_status'],'network':network(core_db,impact['target_id'],2,'downstream',relation='supply')})
   except ValueError:continue
 return dict(row,paths=paths,path_semantics='관계망은 현재 기준의 별도 기업 관계입니다. 과거 사건의 실제 파급·현재 피해를 뜻하지 않습니다.')

def calendar(core_db,as_of=None):
 today=date.fromisoformat(as_of)if as_of else date.today();result=[]
 for r in activity(core_db)['regulations']:
  if r.get('status')in('cancelled','canceled','withdrawn'):continue
  for field,label in (('published_at','발표'),('effective_at','시행'),('expires_at','만료')):
   if not r.get(field):continue
   try:when=date.fromisoformat(r[field][:10])
   except ValueError:continue
   delta=(when-today).days
   result.append({'id':r['regulation_id']+':'+field,'title':r['title'],'kind':label,'date':when.isoformat(),'days':delta,'temporal_status':'upcoming' if delta>0 else 'today' if delta==0 else 'history','source_status':r.get('status'),'sources':r['sources']})
 ref=reference();sources={s['id']:s for s in ref['sources'] if https(s.get('url'))}
 for r in ref.get('calendar',[]):
  if r.get('status')in('cancelled','canceled','withdrawn'):continue
  when=date.fromisoformat(r['date']);delta=(when-today).days
  result.append(dict(r,days=delta,temporal_status='upcoming'if delta>0 else 'today'if delta==0 else 'history',sources=[sources[s]for s in r['source_ids']if s in sources]))
 return {'rows':sorted(result,key=lambda r:r['date']),'as_of':today.isoformat()}
