"""Read-only unified BLS observations, preferring modern QCEW on exact key overlap.

Historical rows retain their original dimensions. No stored row is deleted or
marked verified. Only size_code='0' historical rows can match modern QCEW.
"""
import argparse
import json
import sqlite3
from contextlib import closing
from pathlib import Path

MODERN_STATE = """SELECT year,region_id,NULL AS county_fips,series_key,metric,value,unit,
 'modern' AS selected_source FROM economic_observations WHERE source='bls'"""
MODERN_COUNTY = """SELECT year,region_id,county_fips,series_key,metric,value,unit,
 'modern' AS selected_source FROM economic_county_observations WHERE source='bls'"""
HISTORICAL = """SELECT h.year,h.region_id,
 CASE WHEN h.area_fips LIKE '06%' THEN h.area_fips ELSE NULL END AS county_fips,
 h.agglvl_code||':'||h.own_code||':'||h.industry_code AS series_key,
 h.metric,h.value,h.unit,'historical' AS selected_source
 FROM bls_historical_observations h
 WHERE h.size_code='0' AND NOT EXISTS (
 SELECT 1 FROM economic_observations m WHERE m.source='bls'
 AND h.area_fips NOT LIKE '06%' AND m.year=h.year AND m.region_id=h.region_id
 AND m.series_key=h.agglvl_code||':'||h.own_code||':'||h.industry_code
 AND m.metric=h.metric)
 AND NOT EXISTS (
 SELECT 1 FROM economic_county_observations c WHERE c.source='bls'
 AND h.area_fips LIKE '06%' AND c.year=h.year AND c.county_fips=h.area_fips
 AND c.series_key=h.agglvl_code||':'||h.own_code||':'||h.industry_code
 AND c.metric=h.metric)"""

VIEW_SQL = 'CREATE TEMP VIEW unified_bls_observations AS ' + ' UNION ALL '.join((MODERN_STATE, MODERN_COUNTY, HISTORICAL))


def connect_unified(path):
    """Caller owns the returned read-only connection and MUST close it."""
    path = Path(path).resolve()
    if not path.is_file():
        raise FileNotFoundError(path)
    db = sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)
    try:
        required = {'economic_observations','economic_county_observations','bls_historical_observations'}
        found = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not required <= found:
            raise ValueError('Missing BLS tables: ' + ', '.join(sorted(required-found)))
        db.execute(VIEW_SQL)
        db.execute('PRAGMA query_only=ON')
        return db
    except Exception:
        db.close()
        raise


def series(path, region, metric='annual_avg_employment', year=None, limit=1000):
    if region not in {'US-WA','US-OR','US-ID','US-WY','US-MT','US-AK','US-CA-NORTH'}:
        raise ValueError('Unknown region')
    if metric not in {'annual_avg_employment','annual_avg_weekly_wage'}:
        raise ValueError('Unknown metric')
    if not isinstance(limit,int) or not 1 <= limit <= 10000:
        raise ValueError('Invalid limit')
    with closing(connect_unified(path)) as db:
        sql = '''SELECT year,region_id,county_fips,series_key,metric,value,unit,selected_source
                 FROM unified_bls_observations WHERE region_id=? AND metric=?'''
        params = [region,metric]
        if year is not None:
            if not isinstance(year,int) or not 1900 <= year <= 2100:
                raise ValueError('Invalid year')
            sql += ' AND year=?'
            params.append(year)
        sql += ' ORDER BY year,county_fips,series_key LIMIT ?'
        params.append(limit)
        return [dict(zip(('year','region_id','county_fips','series_key','metric','value','unit','selected_source'),r))
                for r in db.execute(sql,params)]


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--db',type=Path,default=Path(__file__).resolve().parents[1]/'runtime'/'kotra.sqlite')
    p.add_argument('--region',required=True)
    p.add_argument('--metric',default='annual_avg_employment')
    p.add_argument('--year',type=int)
    p.add_argument('--limit',type=int,default=20)
    args=p.parse_args()
    print(json.dumps(series(args.db,args.region,args.metric,args.year,args.limit),indent=2))


if __name__=='__main__':
    main()
