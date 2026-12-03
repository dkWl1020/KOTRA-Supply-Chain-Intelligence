import unittest,tempfile,sqlite3
from pathlib import Path
from contextlib import closing
from ingest.bea_units import unit_from_metadata
from api.dashboard import _matrix
from api.dashboard_sources import trend_change
from api.operations import allowed

class DashboardSourcesTests(unittest.TestCase):
    def test_bea_declared_units_not_guessed(self):
        self.assertEqual(unit_from_metadata({}, {'CL_UNIT':'Thousands of chained 2017 dollars'}),'thousand_chained_2017_usd')
        self.assertEqual(unit_from_metadata({'UnitOfMeasure':'Millions of dollars'},{}),'million_current_usd')
        self.assertEqual(unit_from_metadata({},{}),'bea_unit_unconfirmed')

    def test_nonfinite_changes_are_not_serialized_as_statistics(self):
        from api.dashboard import delta
        self.assertIsNone(delta(float('inf'),100))
        self.assertIsNone(delta(100,float('nan')))

    def test_calendar_year_comparison_not_previous_observation(self):
        self.assertIsNone(trend_change([{'period':'2025-01','value':100},{'period':'2025-02','value':110}]))
        self.assertAlmostEqual(trend_change([{'period':'2024-01','value':100},{'period':'2025-01','value':110}]),10)
        self.assertIsNone(trend_change([{'period':'2024-01','value':0},{'period':'2025-01','value':110}]))

    def test_matrix_growth_uses_same_published_county_code_pairs(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'test.sqlite'
            with closing(sqlite3.connect(p)) as db,db:
                db.execute('CREATE TABLE phase12_cbp_county(year,region_id,county_fips,naics_code,employment)')
                db.executemany('INSERT INTO phase12_cbp_county VALUES (?,?,?,?,?)',[
                    (2023,'US-WA','53001','00',100),(2023,'US-WA','53003','00',100),
                    (2022,'US-WA','53001','334413',100),(2023,'US-WA','53001','334413',120),
                    (2023,'US-WA','53003','334413',900),(2022,'US-WA','53003','333242',None)])
            before=p.read_bytes();row=_matrix(str(p),p.stat().st_mtime_ns,2023,'employment')[0];c=next(c for c in row['cells']if c['region']=='US-WA')
            self.assertEqual(c['reported_subtotal'],1020)
            self.assertEqual(c['cohort_current'],120);self.assertEqual(c['cohort_previous'],100)
            self.assertEqual(c['cohort_count'],1);self.assertAlmostEqual(c['change'],20)
            self.assertEqual(c['status'],'partial');self.assertIsNone(c['value'])
            self.assertEqual(before,p.read_bytes())

    def test_viewer_can_read_dashboard_but_not_write(self):
        self.assertTrue(allowed('viewer','GET','/api/dashboard/summary'))
        self.assertFalse(allowed('viewer','POST','/api/dashboard/summary'))
