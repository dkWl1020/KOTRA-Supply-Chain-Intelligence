import unittest
from ingest.company_review_console import handler_factory

class ConsoleTests(unittest.TestCase):
    def test_factory(self):
        cls=handler_factory('missing.sqlite','secret')
        self.assertTrue(hasattr(cls,'do_GET'))
        self.assertTrue(hasattr(cls,'do_POST'))
