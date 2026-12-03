import unittest
from pathlib import Path
from ingest.epa_facility_platform import ROOT, handler_factory

class CompatibleRoutesTests(unittest.TestCase):
    def test_dashboard_file(self):
        content=(ROOT/'web'/'platform_dashboard.html').read_text(encoding='utf-8')
        for route in ('/dashboard','/discovery','/supply-chain','/research'):
            self.assertIn(route,content)
    def test_server_routes(self):
        import inspect
        source=inspect.getsource(handler_factory)
        for route in ('/dashboard','/discovery','/supply-chain','/research','/api/platform/overview'):
            self.assertIn(route,source)
