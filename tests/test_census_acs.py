import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ingest.census_acs import collect, parse_response, NORTH_CA, BAY9


class Response(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


class CensusACSTests(unittest.TestCase):
    def test_ca_partition(self):
        self.assertTrue(BAY9 <= NORTH_CA)
        self.assertEqual((len(NORTH_CA), len(BAY9)), (48, 9))
        payload = json.dumps([['NAME','B01003_001E','B19013_001E','state','county'],
                              ['Sacramento','100','70000','06','067'],
                              ['Alameda','200','80000','06','001'],
                              ['Los Angeles','300','90000','06','037']]).encode()
        rows = parse_response(payload, 'CA', 2024)
        self.assertEqual([r['region_id'] for r in rows], ['US-CA-NORTH','US-CA-NORTH'])

    def test_north_ca_boundary_and_wyoming(self):
        from ingest.census_acs import STATES
        self.assertEqual(STATES['WY'], '56')
        self.assertIn('019', NORTH_CA)  # Fresno
        self.assertIn('085', NORTH_CA)  # Santa Clara
        self.assertNotIn('037', NORTH_CA)  # Los Angeles
        self.assertNotIn('079', NORTH_CA)  # San Luis Obispo
        payload = json.dumps([['NAME','B01003_001E','B19013_001E','state','county'],
                              ['Laramie','100','70000','56','021']]).encode()
        self.assertEqual(parse_response(payload, 'WY', 2024)[0]['region_id'], 'US-WY')

    def test_reject_cross_state(self):
        payload = json.dumps([['NAME','B01003_001E','B19013_001E','state','county'],
                              ['Other','100','70000','41','001']]).encode()
        with self.assertRaises(ValueError):
            parse_response(payload, 'WA', 2024)

    def test_collect_idempotent_raw(self):
        payload = json.dumps([['NAME','B01003_001E','B19013_001E','state','county'],
                              ['King','100','-666666666','53','033']]).encode()
        def fake_open(req, timeout):
            self.assertEqual(timeout, 30)
            return Response(payload)
        with tempfile.TemporaryDirectory() as tmp:
            first = collect(root=tmp, states=['WA'], opener=fake_open)
            second = collect(root=tmp, states=['WA'], opener=fake_open)
            self.assertEqual(first[0]['county_count'], 1)
            self.assertEqual(first[0]['raw']['status'], 'inserted')
            self.assertEqual(second[0]['raw']['status'], 'duplicate')
            self.assertEqual(second[0]['normalized']['status'], 'duplicate')
            self.assertTrue((Path(tmp)/'runtime'/'raw_imports.sqlite').exists())

    def test_invalid_year(self):
        with self.assertRaises(ValueError):
            collect(root='.', year=2028, states=['WA'])


if __name__ == '__main__':
    unittest.main()
