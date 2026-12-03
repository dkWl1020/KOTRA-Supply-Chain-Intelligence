"""Read-only economic time series. Never mix state and county aggregates."""
import sqlite3
from contextlib import closing

REGIONS = ('US-WA','US-OR','US-ID','US-WY','US-MT','US-AK','US-CA-NORTH')
METRICS = ('gdp','annual_avg_employment','annual_avg_weekly_wage')


def economic_series(db_path, region, metric='gdp', series_key=None, start_year=None, end_year=None):
    if region not in REGIONS:
        raise ValueError('Unknown research region')
    if metric not in METRICS:
        raise ValueError('Unsupported economic metric')
    if series_key is not None and (not isinstance(series_key,str) or len(series_key)>80 or not series_key or not all(c.isalnum() or c in ':-_' for c in series_key)):
        raise ValueError('Invalid series key')
    for year in (start_year,end_year):
        if year is not None and (type(year) is not int or not 1900<=year<=2100):
            raise ValueError('Invalid year')
    if start_year is not None and end_year is not None and start_year>end_year:
        raise ValueError('Invalid year range')
    source = 'bea' if metric=='gdp' else 'bls'
    table = 'economic_county_observations' if region=='US-CA-NORTH' else 'economic_observations'
    from pathlib import Path
    with closing(sqlite3.connect(Path(db_path).resolve().as_uri()+'?mode=ro',uri=True)) as db:
        exists = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(table,)).fetchone()
        if not exists:
            return {'region_id':region,'metric':metric,'rows':[],'note':'Economic data have not been imported'}
        db.row_factory=sqlite3.Row
        where=['region_id=?','source=?','metric=?']
        args=[region,source,metric]
        if series_key is None:
            if source=='bea':series_key='CAGDP1:1'
            else:
                return {'region_id':region,'metric':metric,'rows':[], 'note':'Select an exact BLS industry/ownership/aggregation series_key to avoid double counting.'}
        where.append('series_key=?');args.append(series_key)
        if start_year is not None:where.append('year>=?');args.append(start_year)
        if end_year is not None:where.append('year<=?');args.append(end_year)
        sql='SELECT year,value,unit,verification_status,source_url,raw_sha256'+(',county_fips' if region=='US-CA-NORTH' else '')+' FROM '+table+' WHERE '+' AND '.join(where)+' ORDER BY year'+(',county_fips' if region=='US-CA-NORTH' else '')
        records=[dict(r) for r in db.execute(sql,args)]
    if region!='US-CA-NORTH':
        return {'region_id':region,'metric':metric,'series_key':series_key,'rows':records,'note':'Unverified source observations; BLS series dimensions are not interchangeable.'}
    if metric=='gdp' and any('chained' in r['unit'] or r['unit']=='bea_unit_unconfirmed' for r in records):
        return {'region_id':region,'metric':metric,'series_key':series_key,'rows':records,
                'aggregation_available':False,'note':'Chained-dollar county GDP is not additive. County observations are preserved; no North48 total is inferred.'}
    if metric=='annual_avg_weekly_wage':
        return {'region_id':region,'metric':metric,'series_key':series_key,'rows':records,'note':'County weekly wages cannot be summed or averaged without proper employment weighting.'}
    # Only publish Northern California aggregate when all 48 counties have values.
    grouped={}
    for r in records:grouped.setdefault(r['year'],[]).append(r)
    output=[]
    for year,group in sorted(grouped.items()):
        fips={r['county_fips'] for r in group}
        complete=len(group)==48 and len(fips)==48 and all(r['value'] is not None for r in group)
        output.append({'year':year,'value':sum(r['value'] for r in group) if complete else None,
                       'unit':group[0]['unit'],'county_count':len(fips),'complete':complete,
                       'verification_status':'verified' if complete and all(r['verification_status']=='verified' for r in group) else 'unverified'})
    return {'region_id':region,'metric':metric,'series_key':series_key,'rows':output,
            'note':'Northern California sum only with complete 48-county coverage; incomplete years are null. Unverified unless all components verified.'}
