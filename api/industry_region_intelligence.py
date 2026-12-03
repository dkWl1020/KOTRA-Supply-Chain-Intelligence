"""Read-only CBP two-digit NAICS comparison. No synthetic strategic-industry mapping."""
import re
import sqlite3
from contextlib import closing
from pathlib import Path
from api.industry_dashboard import REGIONS

SECTORS = {
    '11':'농림어업','21':'광업·자원','22':'전력·유틸리티','23':'건설업',
    '31':'제조업 (31)','32':'제조업 (32)','33':'제조업 (33)',
    '42':'도매업','44':'소매업 (44)','45':'소매업 (45)',
    '48':'운송업 (48)','49':'운송·창고업 (49)','51':'정보통신업',
    '52':'금융·보험','53':'부동산·임대','54':'전문·기술서비스',
    '55':'기업관리','56':'사업지원','61':'교육서비스','62':'보건·사회복지',
    '71':'예술·여가','72':'숙박·음식','81':'기타 서비스'
}

def overview(database, *, year=None, region=''):
    if region and region not in REGIONS:
        raise ValueError('Invalid region')
    if year is not None and (type(year) is not int or not 1990 <= year <= 2100):
        raise ValueError('Invalid year')
    path = Path(database).resolve()
    if not path.is_file():
        return {'status':'not_available','years':[],'sectors':[],'regions':[]}
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=10)) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='cbp_county_industry'").fetchone():
            return {'status':'not_imported','years':[],'sectors':[],'regions':[]}
        years=[r[0] for r in db.execute('SELECT DISTINCT year FROM cbp_county_industry WHERE year IS NOT NULL ORDER BY year DESC')]
        if not years:
            return {'status':'empty','years':[],'sectors':[],'regions':[]}
        selected=years[0] if year is None else year
        # 2-digit codes only; do not sum parent and child NAICS records.
        # NULL is not zero: suppression counts remain visible.
        sql="""SELECT region_id,naics_code,SUM(establishments),SUM(employment),
            SUM(CASE WHEN establishments IS NULL THEN 1 ELSE 0 END),
            SUM(CASE WHEN employment IS NULL THEN 1 ELSE 0 END)
            FROM cbp_county_industry WHERE year=? AND LENGTH(naics_code)=2
            AND naics_code GLOB '[0-9][0-9]'"""
        params=[selected]
        if region:
            sql+=' AND region_id=?';params.append(region)
        sql+=' GROUP BY region_id,naics_code'
        raw=list(db.execute(sql,params))
    sectors={}; regions={r:{'region_id':r,'establishments':0,'employment':0,'missing_establishments':0,'missing_employment':0,'sector_count':0} for r in REGIONS}
    for reg,code,est,emp,miss_e,miss_p in raw:
        if reg not in regions or code not in SECTORS:continue
        item=sectors.setdefault(code,{'code':code,'name':SECTORS[code],'establishments':0,'employment':0,'missing_establishments':0,'missing_employment':0,'regions':0})
        item['regions']+=1
        for target in (item,regions[reg]):
            target['establishments']+=est or 0
            target['employment']+=emp or 0
            target['missing_establishments']+=miss_e or 0
            target['missing_employment']+=miss_p or 0
        regions[reg]['sector_count']+=1
    return {'status':'ok','year':selected,'years':years,'region':region,
            'sectors':sorted(sectors.values(),key=lambda x:(-x['employment'],x['code'])),
            'regions':[regions[r] for r in REGIONS],
            'note':'Census CBP NAICS 2-digit categories. These are not the 13 KOTRA strategic industries. Suppressed cells are omitted from sums and counted separately; figures may be incomplete.'}
