import csv
import json
import tempfile
import unittest
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from ingest.epa_california_completion import run
from ingest.epa_facility_candidates import BASE, collect


class Response:
    def __init__(self, data): self.data = json.dumps(data).encode()
    def __enter__(self): return self
    def __exit__(self, *args): return False
    def read(self, n): return self.data


class Tests(unittest.TestCase):
    def opener(self, request, timeout):
        u = request.full_url
        if u == BASE + '?f=json': return Response({'layers': [{'id': 4}]})
        if u == BASE + '/4?f=json':
            return Response({'objectIdField': 'OBJECTID', 'maxRecordCount': 10,
                             'fields': [{'name': x} for x in ['OBJECTID', 'FAC_NAME', 'FAC_STATE', 'FAC_FIPS_CODE']]})
        q = parse_qs(urlsplit(u).query)
        self.assertIn("FAC_FIPS_CODE='06001'", q['where'][0])
        if 'returnCountOnly' in q: return Response({'count': 1})
        return Response({'features': [{'attributes': {'OBJECTID': 1, 'FAC_NAME': 'Factory',
                                                     'FAC_STATE': 'CA', 'FAC_FIPS_CODE': '06001'}}]})

    def test_county_server_filter(self):
        r = collect(state='CA', county_fips='06001', opener=self.opener)
        self.assertEqual(len(r['rows']), 1)
        with self.assertRaises(ValueError):
            collect(state='CA', county_fips='06037', opener=self.opener)

    def test_resume_and_partial(self):
        calls = []
        def fake(**kw):
            calls.append(kw['county_fips'])
            return {'rows': [{'candidate_id': 'EPA-1', 'name': 'Factory'}],
                    'total_matches': 1, 'fetched_features': 1, 'truncated': False,
                    'retrieved_at': '2026-11-19', 'source': 'https://example.com'}
        with tempfile.TemporaryDirectory() as t:
            a = run(output_dir=t, counties=['001'], collector=fake)
            self.assertTrue(a['complete'])
            b = run(output_dir=t, counties=['001'], collector=fake)
            self.assertEqual(b['results'][0]['status'], 'skipped_complete')
            self.assertEqual(len(calls), 1)
            meta = Path(t) / 'ca_counties_manufacturing' / '06001.json'
            data = json.loads(meta.read_text())
            data['truncated'] = True
            meta.write_text(json.dumps(data))
            run(output_dir=t, counties=['001'], collector=fake)
            self.assertEqual(len(calls), 2)

if __name__ == '__main__': unittest.main()
