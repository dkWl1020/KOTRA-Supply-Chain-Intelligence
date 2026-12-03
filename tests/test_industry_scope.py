import unittest
from api.industry_scope import catalog

class IndustryScopeTests(unittest.TestCase):
    def test_official_universe_and_expansion(self):
        c=catalog();self.assertEqual(c['official_leaf_count'],1057)
        self.assertEqual(len(c['rows']),13)
        rows={r['id']:r for r in c['rows']}
        for r in rows.values():
            self.assertTrue(r['codes']);self.assertEqual(len(r['codes']),len(set(r['codes'])))
            self.assertTrue(r['scope_note'])
        self.assertIn('333242',rows['IND-SEMI']['codes'])
        self.assertIn('336419',rows['IND-AERO']['codes'])
        self.assertNotIn('336411',rows['IND-MFG']['codes'])
        self.assertNotIn('311710',rows['IND-FOOD']['codes'])
        self.assertIn('311710',rows['IND-FISH']['codes'])
        self.assertNotIn('211120',rows['IND-MINING']['codes'])
