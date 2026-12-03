"""Read-only evidence search; results are not verified supplier relationships."""
from contextlib import closing
import json
from ingest.supply_evidence import connect, PATTERNS, LAYERS


def browse(database, kind='sec', q='', category='', offset=0, limit=40):
    if kind not in ('sec','port','rail','air') or category not in ('',*PATTERNS): raise ValueError('Invalid evidence filter')
    offset=max(0,int(offset)); limit=min(100,max(1,int(limit)))
    q=str(q).strip()[:200]; needle='%'+q.replace('\\','\\\\').replace('%','\\%').replace('_','\\_')+'%'
    with closing(connect(database,True)) as db:
        db.row_factory=__import__('sqlite3').Row
        tables={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not {'phase13_sec_business','phase13_sec_mentions','phase13_freight'}<=tables:
            return {'rows':[],'total':0,'ready':False}
        if kind=='sec':
            base="FROM phase13_sec_mentions m JOIN phase13_sec_business b ON b.cik=m.cik WHERE b.status='text_candidate'"
            values=[]
            if category: base+=' AND m.category=?'; values.append(category)
            if q: base+=" AND (b.issuer_name LIKE ? ESCAPE '\\' OR b.cik LIKE ? ESCAPE '\\' OR m.excerpt LIKE ? ESCAPE '\\')"; values.extend([needle]*3)
            sql='SELECT b.cik,b.issuer_name,b.filing_url,b.filing_date,b.sha256,m.category,m.excerpt '+base+' ORDER BY b.cik,m.category,m.ordinal'
        else:
            base='FROM phase13_freight WHERE kind=?'; values=[kind]
            if q: base+=" AND (name LIKE ? ESCAPE '\\' OR state LIKE ? ESCAPE '\\' OR attributes_json LIKE ? ESCAPE '\\')"; values.extend([needle]*3)
            sql='SELECT * '+base+' ORDER BY name,object_id'
        total=db.execute('SELECT COUNT(*) '+base,values).fetchone()[0]
        rows=[dict(r) for r in db.execute(sql+' LIMIT ? OFFSET ?',(*values,limit,offset))]
        for r in rows:
            if kind=='sec': r['relationship_verified']=False
            else: r['attributes']=json.loads(r.pop('attributes_json'))
        return {'rows':rows,'total':total,'ready':True,'offset':offset,'limit':limit,
                'scope':'SEC issuer evidence, not local facility identity' if kind=='sec' else 'National source inventory; no inferred transport routes or regional allocation'}
