import unittest
from ingest.figma_event_feed import events

class FigmaEventFeedTests(unittest.TestCase):
    def test_region_filter(self):
        all_events = events(limit=200)
        wa = events(region="US-WA")
        self.assertTrue(all(r["region"] == "US-WA" for r in wa["rows"]))
        self.assertLessEqual(wa["total"], all_events["total"])

    def test_no_invented_links_or_risk_scores(self):
        for event in events(limit=200)["rows"]:
            self.assertNotIn("risk_score", event)
            self.assertTrue(all(link["url"].startswith("https://") for link in event["sources"]))

    def test_invalid_region(self):
        with self.assertRaises(ValueError):
            events(region="INVALID")
