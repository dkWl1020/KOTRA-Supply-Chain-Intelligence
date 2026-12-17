"""Read-only exact-code CBP regional comparisons with explicit partial coverage."""
import re
import sqlite3
from contextlib import closing
from pathlib import Path
from ingest.phase12_cbp_bulk import REGIONS, YEARS, source_url


def series(path, naics='00'):
    if not re.fullmatch(r'\d{2,6}|31-33|44-45|48-49',naics): raise ValueError('Invalid exact NAICS code')
    path=Path(path).resolve()
    result={'naics':naics,'naics_vintage':2017,'regions':REGIONS,'rows':[], 'note':'CBP employer establishments; missing county/code is unknown, not zero. Published county subtotal only; no parent/child summation.'}
    if not path.is_file(): return dict(result,status='not_available')
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='phase12_cbp_county'").fetchone():
            regional = path.with_name('regional_cbp.sqlite')
            if path.name == 'kotra.sqlite' and regional.is_file():
                from ingest.phase12_cbp_bulk import verify_scope
                verify_scope(db)
                return series(regional, naics)
            return dict(result,status='not_imported')
        totals={(y,r):n for y,r,n in db.execute("SELECT year,region_id,COUNT(*) FROM phase12_cbp_county WHERE naics_code='00' GROUP BY year,region_id")}
        data={(row[0],row[1]):row[2:] for row in db.execute('''SELECT year,region_id,COUNT(*),COUNT(establishments),SUM(establishments),COUNT(employment),SUM(employment),COUNT(annual_payroll_thousands),SUM(annual_payroll_thousands) FROM phase12_cbp_county WHERE naics_code=? GROUP BY year,region_id''',(naics,))}
        for y in YEARS:
            for r in REGIONS:
                expected=totals.get((y,r),0); found,ec,es,jc,js,pc,ps=data.get((y,r),(0,0,None,0,None,0,None))
                row={'year':y,'region_id':r,'published_counties':expected,'matched_counties':found,'source_url':source_url(y)}
                for name,count,value in [('establishments',ec,es),('employment',jc,js),('annual_payroll_thousands',pc,ps)]:
                    row[name+'_reported_subtotal']=value; row[name+'_reported_counties']=count
                    row[name]=value if expected and found==expected and count==expected else None
                result['rows'].append(row)
    return dict(result,status='ok')
