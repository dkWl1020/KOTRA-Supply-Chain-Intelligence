import unittest
from pathlib import Path

PAGE = Path(__file__).resolve().parents[1] / "web" / "epa_facility_explorer.html"

class ExplorerClarityTests(unittest.TestCase):
    def test_no_coordinate_counts_or_scatterplot(self):
        text = PAGE.read_text(encoding="utf-8")
        self.assertNotIn("좌표 분포", text)
        self.assertNotIn("좌표 있음", text)
        self.assertNotIn("x.geocoded", text)
        self.assertNotIn("<svg", text)

    def test_search_detail_and_source_still_present(self):
        text = PAGE.read_text(encoding="utf-8")
        for item in ("/api/epa/summary", "/api/epa/facilities", "/api/epa/detail", "openstreetmap.org", "EPA 원본 자료 보기"):
            self.assertIn(item, text)

if __name__ == "__main__":
    unittest.main()
