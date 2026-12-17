"""From the repository root run python -m scripts.rebuild_public_data.

Requires the initialized prototype core DB. Downloads EPA FRS state single
archives and Census CBP / TIGERweb data. Never overwrites a published DB.
"""
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path

from ingest import geography_v6, phase12_cbp_bulk, state_registry


def rebuild(root):
    runtime = root/'runtime'
    core = runtime/'kotra.sqlite'
    staging = runtime/'registry-build'
    registry = runtime/'epa_facility_candidates.sqlite'
    regional = runtime/'regional_cbp.sqlite'
    if not core.is_file():
        raise FileNotFoundError('Initialize the prototype core database first')
    if not (runtime/'v6_geography/manifest.json').exists():
        geography_v6.collect(root)
    if not registry.exists():
        state_registry.build(staging, registry, download=True)
    if not regional.exists():
        with tempfile.TemporaryDirectory(dir=runtime) as folder:
            path = Path(folder)/'regional.sqlite'
            with closing(sqlite3.connect(core.as_uri()+'?mode=ro', uri=True)) as src:
                phase12_cbp_bulk.verify_scope(src)
                with closing(sqlite3.connect(path)) as dst:
                    # Only the scope tables are needed for validating the import.
                    dst.execute('CREATE TABLE regions(region_id,fips)')
                    dst.execute('CREATE TABLE region_memberships(research_region_id,member_region_id,valid_to)')
                    dst.executemany('INSERT INTO regions VALUES(?,?)',
                                    src.execute('SELECT region_id,fips FROM regions'))
                    dst.executemany('INSERT INTO region_memberships VALUES(?,?,?)', src.execute(
                        'SELECT research_region_id,member_region_id,valid_to FROM region_memberships'))
                    dst.commit()
            phase12_cbp_bulk.run(path, staging/'cbp', apply=True, fetch=True)
            regional.hardlink_to(path)
    print('Existing databases preserved. Public data files are present.')


if __name__ == '__main__':
    rebuild(Path(__file__).resolve().parents[1])
