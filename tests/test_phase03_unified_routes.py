import unittest
from pathlib import Path
from ingest import epa_facility_platform as platform

class Phase03RoutesTests(unittest.TestCase):
    def test_page_exists(self):
        page = Path(platform.ROOT) / 'web' / 'unified_explorer.html'
        self.assertTrue(page.is_file())
        self.assertIn('/api/unified/search', page.read_text(encoding='utf-8'))
    def test_handler_routes(self):
        import inspect
        source = inspect.getsource(platform.handler_factory)
        self.assertIn('/api/unified/search', source)
        self.assertIn('/api/unified/campus', source)
