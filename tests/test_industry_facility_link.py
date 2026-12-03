import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from ingest.epa_facility_platform import query, map_points


class IndustryFacilityLinkTests(unittest.TestCase):
    def test_naics_prefix_and_map_agree(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'facilities.sqlite'
            with closing(sqlite3.connect(path)) as db:
                with db:
                    db.execute('CREATE TABLE epa_facility_candidates (candidate_id TEXT, name TEXT, region_id TEXT, latitude REAL, longitude REAL, address TEXT, source_url TEXT, status TEXT, manufacturing_confirmed INTEGER)')
                    db.execute('CREATE TABLE epa_facility_metadata (candidate_id TEXT, naics_codes TEXT, registry_id TEXT, county_fips TEXT, epa_object_id TEXT, address TEXT)')
                    for ident, name, code in [('EPA-'+'a'*16, 'Micron Technology', '334413'), ('EPA-'+'b'*16, 'Other', '1334413'), ('EPA-'+'c'*16, 'Micron Paint', '325510')]:
                        db.execute('INSERT INTO epa_facility_candidates VALUES (?,?,?,?,?,?,?,?,?)', (ident,name,'US-WA',47.,-122.,'', 'https://epa.gov','auto_validated',0))
                        db.execute('INSERT INTO epa_facility_metadata (candidate_id,naics_codes) VALUES (?,?)', (ident,code))
            found = query(path, naics='334')
            mapped = map_points(path, naics='334')
            self.assertEqual(found['total'], 1)
            self.assertEqual(len(mapped['rows']), 1)
            self.assertEqual(found['rows'][0]['name'], 'Micron Technology')

    def test_invalid_naics_rejected(self):
        with self.assertRaises(ValueError):
            map_points('absent.sqlite', naics='334%')
