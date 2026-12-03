import tempfile
import unittest
from pathlib import Path
from scripts.phase09c_api_connection_audit import scan


class APIConnectionAuditTests(unittest.TestCase):
    def test_static_scan(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'web').mkdir()
            (root / 'api').mkdir()
            (root / 'web' / 'app.js').write_text('fetch("/api/companies")', encoding='utf-8')
            (root / 'api' / 'server.py').write_text('if path == "/api/companies":\n    pass\n', encoding='utf-8')
            result = scan(root)
            self.assertIn('/api/companies', result['frontend_api_url_literals'])
            self.assertIn('/api/companies', result['backend_api_route_literals'])
            self.assertEqual(result['frontend_urls_without_matching_backend_literal'], [])

    def test_unmatched_is_only_a_hint(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'web').mkdir()
            (root / 'web' / 'app.js').write_text('fetch("/api/missing")', encoding='utf-8')
            result = scan(root)
            self.assertEqual(result['frontend_urls_without_matching_backend_literal'], ['/api/missing'])
            self.assertIn('not proof', result['limitations'][1])


if __name__ == '__main__':
    unittest.main()
