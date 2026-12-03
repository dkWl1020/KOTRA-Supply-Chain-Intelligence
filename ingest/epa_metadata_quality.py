"""Read-only quality summary of enriched EPA metadata; does not mark facilities verified."""
import argparse
import json
import sqlite3
from contextlib import closing
from pathlib import Path


def inspect(database):
    database = Path(database).resolve()
    if not database.is_file():
        raise FileNotFoundError(database)
    with closing(sqlite3.connect(database.as_uri()+'?mode=ro',uri=True)) as db:
        db.row_factory=sqlite3.Row
        total=db.execute('SELECT COUNT(*) FROM epa_facility_candidates').fetchone()[0]
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='epa_facility_metadata'").fetchone():
            return {'facilities':total,'status':'metadata_not_imported'}
        row=db.execute('''SELECT COUNT(*) AS enriched,
            SUM(CASE WHEN address IS NOT NULL AND TRIM(address)<>'' THEN 1 ELSE 0 END) AS with_address,
            SUM(CASE WHEN registry_id IS NOT NULL AND TRIM(registry_id)<>'' THEN 1 ELSE 0 END) AS with_registry_id,
            SUM(CASE WHEN naics_codes IS NOT NULL AND TRIM(naics_codes)<>'' THEN 1 ELSE 0 END) AS with_naics,
            SUM(CASE WHEN naics_codes IS NOT NULL AND TRIM(naics_codes)<>''
                     AND naics_codes NOT GLOB '*[^0-9,; ]*' THEN 1 ELSE 0 END) AS simple_naics
            FROM epa_facility_metadata''').fetchone()
    return {'facilities':total,**dict(row),'status':'ok',
            'note':'Nonempty values are not proof of correct EPA identifiers or active manufacturing.'}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--database',type=Path,default=Path('runtime/epa_facility_candidates.sqlite'))
    a=p.parse_args()
    print(json.dumps(inspect(a.database),indent=2))

if __name__=='__main__':main()
