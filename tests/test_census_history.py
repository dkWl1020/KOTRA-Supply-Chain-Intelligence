import io
import json
import tempfile
import unittest
from datetime import datetime, timezone
from urllib.error import HTTPError

from ingest.census_acs import collect_history, collect


class Response(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


class CensusHistoryTests(unittest.TestCase):
    def test_history_skips_missing_and_continues(self):
        payload = json.dumps([['NAME', 'B01003_001E', 'B19013_001E', 'state', 'county'],
                              ['King', '100', '80000', '53', '033']]).encode()
        def opener(req, timeout):
            if '/2009/' in req.full_url:
                raise HTTPError(req.full_url, 404, 'Not found', None, None)
            return Response(payload)
        with tempfile.TemporaryDirectory() as root:
            rows = collect_history(root=root, states=['WA'], start_year=2009,
                                   end_year=2010, opener=opener)
            self.assertEqual([r['status'] for r in rows], ['unavailable', 'collected'])
            self.assertEqual(rows[1]['county_count'], 1)

    def test_server_error_is_not_mislabelled_unavailable(self):
        def fake_collector(**kwargs):
            raise HTTPError('https://example.org', 429, 'Rate limit', None, None)
        rows = collect_history(root='.', states=['WA'], start_year=2009,
                               end_year=2009, collector=fake_collector)
        self.assertEqual(rows[0]['status'], 'failed')

    def test_html_error_is_reported_with_preview_and_not_stored(self):
        with tempfile.TemporaryDirectory() as folder:
            rows = collect_history(root=folder, states=['WA'], start_year=2024,
                                   end_year=2024,
                                   opener=lambda req, timeout: Response(b'<html>Access denied</html>'))
            self.assertEqual(rows[0]['status'], 'failed')
            self.assertIn(
                'Census API returned HTML instead of JSON',
                rows[0]['error']
            )
            self.assertNotIn('Access denied', rows[0]['error'])
            self.assertFalse(__import__('pathlib').Path(folder, 'runtime', 'raw_imports.sqlite').exists())

    def test_empty_response_is_reported(self):
        with tempfile.TemporaryDirectory() as folder:
            rows = collect_history(root=folder, states=['WA'], start_year=2024,
                                   end_year=2024, opener=lambda req, timeout: Response(b''))
            self.assertEqual(rows[0]['status'], 'failed')
            self.assertIn('Empty Census API response', rows[0]['error'])

    def test_invalid_range(self):
        with self.assertRaises(ValueError):
            collect_history(root='.', start_year=2008, end_year=2009)
        with self.assertRaises(ValueError):
            collect_history(root='.', start_year=2009,
                            end_year=datetime.now(timezone.utc).year + 1)

    def test_single_year_supports_2009(self):
        payload = json.dumps([['NAME', 'B01003_001E', 'B19013_001E', 'state', 'county'],
                              ['King', '100', '80000', '53', '033']]).encode()
        with tempfile.TemporaryDirectory() as root:
            rows = collect(root=root, year=2009, states=['WA'],
                           opener=lambda req, timeout: Response(payload))
            self.assertEqual(rows[0]['year'], 2009)


if __name__ == '__main__':
    unittest.main()
