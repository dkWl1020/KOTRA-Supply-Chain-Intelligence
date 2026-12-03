import io
import json
import tempfile
import unittest
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from ingest.economic_history import collect, collect_history, _validate_bls, _validate_bea


class Response(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


class EconomicHistoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def test_bls_archive_and_duplicate(self):
        def opener(req, timeout):
            return Response(b'area_fips,year,annual_avg_emplvl\n53000,2023,100\n')
        first = collect(root=self.root, source='bls', year=2023, states=['WA'], opener=opener)
        second = collect(root=self.root, source='bls', year=2023, states=['WA'], opener=opener)
        self.assertEqual(first[0]['status'], 'inserted')
        self.assertEqual(second[0]['status'], 'duplicate')
        self.assertEqual(first[0]['rows'], 1)

    def test_bls_rejects_html_and_mismatched_area(self):
        with self.assertRaises(ValueError):
            _validate_bls(b'<html>not csv</html>', '53000')
        with self.assertRaises(ValueError):
            _validate_bls(b'area_fips,year,annual_avg_emplvl\n41000,2023,100\n', '53000')

    def test_bea_credentials_not_archived(self):
        (self.root / '.env').write_text('BEA_API_KEY=test-secret-key\n')
        def opener(req, timeout):
            self.assertEqual(parse_qs(urlparse(req.full_url).query)['UserID'], ['test-secret-key'])
            body = {'BEAAPI': {'Results': {'Data': [{'TimePeriod': '2023', 'GeoFips': '53000', 'DataValue': '123'}]}}}
            return Response(json.dumps(body).encode())
        rows = collect(root=self.root, source='bea', year=2023, states=['WA'], opener=opener)
        self.assertEqual(rows[0]['rows'], 1)
        self.assertNotIn('test-secret-key', str(rows))
        import sqlite3
        from contextlib import closing
        with closing(sqlite3.connect(self.root / 'runtime' / 'raw_imports.sqlite')) as conn:
            urls = conn.execute('SELECT first_source_url FROM raw_imports').fetchall()
        self.assertNotIn('test-secret-key', str(urls))

    def test_bea_rejects_error_and_mismatch(self):
        with self.assertRaises(ValueError):
            _validate_bea(b'{"BEAAPI":{"Results":{"Error":"invalid"}}}', 2023, 'WA')
        with self.assertRaises(ValueError):
            _validate_bea(b'{"BEAAPI":{"Results":{"Data":[{"TimePeriod":"2022","GeoFIPS":"53000"}]}}}', 2023, 'WA')

    def test_history_continues(self):
        def fake(**kwargs):
            if kwargs['year'] == 2022:
                raise ValueError('failed')
            return [{'year': kwargs['year'], 'state': kwargs['states'][0], 'status': 'inserted'}]
        result = collect_history(root=self.root, source='bls', start_year=2022, end_year=2023,
                                 states=['WA'], collector=fake)
        self.assertEqual([x['status'] for x in result], ['failed', 'inserted'])


if __name__ == '__main__':
    unittest.main()
