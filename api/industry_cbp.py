"""Read-only CBP county-industry summaries. Never infer individual companies."""
import re
import sqlite3
from contextlib import closing
from pathlib import Path

REGIONS = ('US-WA','US-OR','US-ID','US-WY','US-MT','US-AK','US-CA-NORTH')


def industry_summary(database, *, year=2023, region=None, naics='33', limit=100):
    if region is not None and region not in REGIONS:
        raise ValueError('Invalid region')
    if not re.fullmatch(r'\d{2,6}', naics):
        raise ValueError('Invalid NAICS')
    if type(year) is not int or not 2022 <= year <= 2100 or type(limit) is not int or not 1 <= limit <= 500:
        raise ValueError('Invalid year or limit')
    path = Path(database).resolve()
    if not path.is_file():
        raise FileNotFoundError(path)
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro', uri=True)) as db:
        db.row_factory = sqlite3.Row
        exists = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='cbp_county_industry'").fetchone()
        if not exists:
            return {'year': year, 'naics': naics, 'rows': [], 'status': 'not_imported'}
        where = 'year=? AND naics_code=?'
        params = [year, naics]
        if region:
            where += ' AND region_id=?'
            params.append(region)
        rows = [dict(x) for x in db.execute('''SELECT region_id,county_fips,naics_code,
            establishments,employment,annual_payroll_thousands FROM cbp_county_industry
            WHERE '''+where+' ORDER BY region_id,county_fips LIMIT ?', [*params, limit])]
    return {'year':year,'naics':naics,'region':region,'rows':rows,'status':'ok',
            'note':'CBP is aggregate county/industry data, not a facility count.'}
