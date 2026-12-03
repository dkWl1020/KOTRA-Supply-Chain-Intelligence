import json
import tempfile
import unittest
from pathlib import Path
from ingest.geography_v6 import collect
from api.workspace_geography import boundary


class GeographyTests(unittest.TestCase):
    def test_incomplete_source_does_not_publish_manifest(self):
        with tempfile.TemporaryDirectory()as t:
            root=Path(t)
            with self.assertRaises(ValueError):collect(root,lambda u:b'{"type":"FeatureCollection","features":[]}')
            self.assertFalse((root/'runtime/v6_geography/manifest.json').exists())

    def test_missing_cache_is_explicit(self):
        with tempfile.TemporaryDirectory()as t:
            self.assertFalse(boundary(Path(t),'US-CA-NORTH')['ready'])
