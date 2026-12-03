"""Read-only public summary of existing local datasets."""
import sqlite3
from contextlib import closing
from pathlib import Path
from ingest.epa_facility_platform import summary

TABLES = ('companies', 'relationships', 'routes', 'events', 'regulations', 'alerts', 'reports')

def overview(facility_db, economic_db):
    result = {'facilities': summary(facility_db), 'economic': {}, 'tables': {}}
    p = Path(economic_db)
    if not p.is_file():
        result['economic_error'] = 'Economic database unavailable'
        return result
    with closing(sqlite3.connect(p.resolve().as_uri() + '?mode=ro', uri=True)) as db:
        existing = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        for name in TABLES:
            result['tables'][name] = db.execute('SELECT COUNT(*) FROM "' + name + '"').fetchone()[0] if name in existing else None
    return result
