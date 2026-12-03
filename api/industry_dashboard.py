"""Read-only CBP industry aggregation for the seven KOTRA regions."""
import re
import sqlite3
from contextlib import closing
from pathlib import Path

REGIONS = ('US-WA', 'US-OR', 'US-ID', 'US-WY', 'US-MT', 'US-AK', 'US-CA-NORTH')


def overview(database, *, year=2023, naics='00'):
    if type(year) is not int or not 1990 <= year <= 2100:
        raise ValueError('Invalid year')
    if not isinstance(naics, str) or not re.fullmatch(r'(?:00|\d{2,6})', naics):
        raise ValueError('Invalid NAICS')
    path = Path(database).resolve()
    if not path.is_file():
        raise FileNotFoundError(str(path))
    with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)) as db:
        db.row_factory = sqlite3.Row
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='cbp_county_industry'").fetchone():
            return {'status':'not_imported', 'year':year, 'naics':naics, 'regions':[]}
        years = [x[0] for x in db.execute('SELECT DISTINCT year FROM cbp_county_industry ORDER BY year DESC')]
        rows = [dict(r) for r in db.execute('''SELECT region_id, COUNT(DISTINCT county_fips) AS counties,
            SUM(establishments) AS establishments,
            SUM(employment) AS employment,
            SUM(annual_payroll_thousands) AS annual_payroll_thousands,
            SUM(CASE WHEN establishments IS NULL THEN 1 ELSE 0 END) AS establishments_missing,
            SUM(CASE WHEN employment IS NULL THEN 1 ELSE 0 END) AS employment_missing,
            SUM(CASE WHEN annual_payroll_thousands IS NULL THEN 1 ELSE 0 END) AS payroll_missing
            FROM cbp_county_industry WHERE year=? AND naics_code=?
            GROUP BY region_id''', (year, naics))]
    found = {r['region_id']:r for r in rows}
    return {'status':'ok', 'year':year, 'naics':naics, 'available_years':years,
            'regions':[found.get(region, {'region_id':region,'counties':0,'establishments':None,
                       'employment':None,'annual_payroll_thousands':None,'establishments_missing':0,
                       'employment_missing':0,'payroll_missing':0}) for region in REGIONS],
            'units':{'establishments':'establishments','employment':'persons','annual_payroll_thousands':'thousand USD'},
            'note':'CBP is aggregate business statistics, not EPA facility counts. Suppressed values remain missing.'}
