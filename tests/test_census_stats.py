
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from api.census_stats import census_series
from ingest.census_db import DDL


class CensusSeriesTests(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "db.sqlite"

        # Explicitly close SQLite connection on Windows.
        with closing(sqlite3.connect(self.path)) as db:
            with db:
                db.execute(DDL)

                for county, pop, income in [
                    ("53001", 100, 50000),
                    ("53003", 200, 90000),
                ]:
                    db.execute(
                        """
                        INSERT INTO census_acs_observations (
                            year,
                            county_fips,
                            county_name,
                            region_id,
                            population,
                            median_household_income,
                            raw_sha256,
                            source_url
                        )
                        VALUES (2024, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            county,
                            county,
                            "US-WA",
                            pop,
                            income,
                            "a" * 64,
                            "https://api.census.gov/",
                        ),
                    )

    def tearDown(self):
        self.tmp.cleanup()

    def test_population_sum_and_unverified(self):
        result = census_series(self.path, "US-WA")

        self.assertEqual(result["rows"][0]["value"], 300)
        self.assertEqual(
            result["rows"][0]["verification_status"],
            "unverified",
        )

    def test_income_not_aggregated(self):
        result = census_series(
            self.path,
            "US-WA",
            "median_household_income",
        )

        self.assertEqual(
            [row["value"] for row in result["rows"]],
            [50000, 90000],
        )

    def test_bad_region_and_metric(self):
        with self.assertRaises(ValueError):
            census_series(self.path, "US-CA")

        with self.assertRaises(ValueError):
            census_series(self.path, "US-WA", "bad")

    def test_missing_table(self):
        empty = Path(self.tmp.name) / "empty.sqlite"

        self.assertEqual(
            census_series(empty, "US-WA")["rows"],
            [],
        )


if __name__ == "__main__":
    unittest.main()
