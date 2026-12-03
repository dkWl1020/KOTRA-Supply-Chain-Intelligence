import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from api.strategic_industry_intelligence import overview, load_mapping

class StrategicIntelligenceTests(unittest.TestCase):
    def test_13_industries_and_no_double_count(self):
        with tempfile.TemporaryDirectory() as temp:
            db_path = Path(temp) / 'sample.sqlite'
            with closing(sqlite3.connect(db_path)) as db:
                db.execute('CREATE TABLE cbp_county_industry(year INTEGER, region_id TEXT, naics_code TEXT, establishments INTEGER, employment INTEGER)')
                db.executemany('INSERT INTO cbp_county_industry VALUES (?,?,?,?,?)', [
                    (2022, 'US-WA', '334413', 2, 10),
                    (2023, 'US-WA', '334413', 3, 15),
                    (2023, 'US-WA', '334', 500, 5000),
                    (2023, 'US-OR', '334413', 1, None),
                ])
                db.commit()
            r = overview(db_path, year=2023, region='US-WA')
            self.assertEqual(len(r['industries']), 13)
            semi = next(x for x in r['industries'] if x['industry_id'] == 'IND-SEMI')
            self.assertEqual(semi['employment'], 15)
            self.assertEqual(semi['employment_change_pct'], 50.0)
            all_regions = overview(db_path, year=2023)
            semi_all = next(x for x in all_regions['industries'] if x['industry_id'] == 'IND-SEMI')
            self.assertEqual(semi_all['missing_employment'], 1)
            self.assertIsNone(semi_all['employment_change_pct'])
    def test_mapping_nonoverlap_and_readonly(self):
        names, mapping = load_mapping()
        self.assertEqual(len(names), 13)
        self.assertEqual(len(set(code for _, code in mapping)), len(mapping))
        self.assertEqual(overview('/nonexistent/database.sqlite')['status'], 'not_available')
