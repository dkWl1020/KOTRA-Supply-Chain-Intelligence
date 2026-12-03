"""Phase 09-E: unified local server dispatch regression checks."""
import inspect
import unittest
from api.server import Handler
from ingest.epa_facility_platform import handler_factory


class UnifiedRouteTests(unittest.TestCase):
    def test_explorer_routes_delegated(self):
        source = inspect.getsource(Handler.handle_request)
        self.assertIn("handler_factory(explorer_db).do_GET(self)", source)
        for prefix in ("/api/companies/", "/api/epa/", "/api/unified/",
                       "/api/platform/", "/api/industry/"):
            self.assertIn(prefix, source)

    def test_existing_core_routes_preserved(self):
        source = inspect.getsource(Handler.handle_request)
        for route in ("/api/catalog", "/api/search", "/api/map",
                      "/api/analyze", "/api/reports", "/api/watchlists"):
            self.assertIn(route, source)
        self.assertIn("method == 'GET'", source)
        self.assertIn("origin=self.headers.get('Origin')", source)
        self.assertIn("handler_factory", inspect.getsource(handler_factory))
