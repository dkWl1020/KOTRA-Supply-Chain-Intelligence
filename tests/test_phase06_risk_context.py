import unittest
from ingest.figma_event_feed import events

class Phase06RiskContextTests(unittest.TestCase):
    def test_related_impact_source_fields(self):
        rows = events(limit=200)["rows"]
        self.assertTrue(rows)
        self.assertTrue(any(r["related"] for r in rows))
        for r in rows:
            self.assertTrue(all("type" in x and "id" in x for x in r["related"]))

    def test_keyword_and_type_filter(self):
        rows = events(limit=200)["rows"]
        first = rows[0]
        self.assertTrue(all(r["type"] == first["type"] for r in events(event_type=first["type"])["rows"]))
        self.assertTrue(any(r["id"] == first["id"] for r in events(query=first["title"])["rows"]))

    def test_explicit_industry_only(self):
        rows = events(industry="IND-AERO")["rows"]
        self.assertTrue(rows)
        self.assertTrue(all(any(i["type"] == "industries" and i["id"] == "IND-AERO" for i in r["related"]) for r in rows))

    def test_reject_overlong_query(self):
        with self.assertRaises(ValueError): events(query="x" * 121)
