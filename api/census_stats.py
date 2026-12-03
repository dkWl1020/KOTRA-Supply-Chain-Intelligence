"""Read-only, explicitly unverified Census ACS observations for the dashboard."""
import sqlite3
from contextlib import closing

REGIONS = ('US-WA','US-OR','US-ID','US-WY','US-MT','US-AK','US-CA-NORTH')
METRICS = ('population','median_household_income')


def census_series(db_path, region, metric='population', start_year=None, end_year=None):
    if region not in REGIONS:
        raise ValueError('Unknown research region')
    if metric not in METRICS:
        raise ValueError('Unsupported Census metric')
    for value in (start_year, end_year):
        if value is not None and (not isinstance(value, int) or not 2009 <= value <= 2100):
            raise ValueError('Invalid year')
    if start_year is not None and end_year is not None and start_year > end_year:
        raise ValueError('Invalid year range')
    with closing(sqlite3.connect(db_path)) as db:
        exists = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='census_acs_observations'").fetchone()
        if not exists:
            return {'region_id': region, 'metric': metric, 'rows': [], 'verification_status': 'unverified', 'note': 'Census observations have not been imported'}
        db.row_factory = sqlite3.Row
        where = 'region_id=?'
        args = [region]
        if start_year is not None:
            where += ' AND year>=?'; args.append(start_year)
        if end_year is not None:
            where += ' AND year<=?'; args.append(end_year)
        # Income is a median, so summing county medians is invalid. Expose county
        # observations for that metric; population can be summed across counties.
        if metric == 'population':
            sql = f"""SELECT year, COUNT(*) AS county_count, COUNT(population) AS valid_count,
                SUM(population) AS value,
                SUM(CASE WHEN verification_status='verified' THEN 1 ELSE 0 END) AS verified_count
                FROM census_acs_observations WHERE {where} GROUP BY year ORDER BY year"""
            data = []
            for r in db.execute(sql,args):
                item=dict(r)
                item['value'] = item['value'] if item['county_count']==item['valid_count'] else None
                item['verification_status'] = 'verified' if item['verified_count']==item['county_count'] else 'unverified'
                data.append(item)
            unit = 'persons'
        else:
            sql = f"""SELECT year,county_fips,county_name,median_household_income AS value,
                verification_status FROM census_acs_observations WHERE {where}
                ORDER BY year,county_fips LIMIT 10000"""
            data=[dict(r) for r in db.execute(sql,args)]
            unit = 'USD (county median, not additive)'
    return {'region_id':region,'metric':metric,'unit':unit,'rows':data,
            'note':'ACS 5-year overlapping estimates; raw observations are not automatically verified. County medians must not be summed.'}
