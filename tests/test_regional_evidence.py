"""Regional additions retain temporal, entity and source applicability boundaries."""
import json
import unittest
from pathlib import Path
from api import investigation, risk_analysis


class RegionalEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.issues = investigation.load(as_of='2026-12-09')['issues']
        cls.new = [i for i in cls.issues if any(s['id'].startswith('P42-') for s in i['articles'])]

    def test_all_seven_regions_have_source_bound_dossiers(self):
        self.assertEqual(len(self.new), 8)
        regions = {r for i in self.new for r in i['region_ids']}
        self.assertEqual(regions, {'US-CA-NORTH','US-WA','US-OR','US-ID','US-WY','US-MT','US-AK'})
        for issue in self.new:
            with self.subTest(issue=issue['id']):
                self.assertGreaterEqual(len({s['url'] for s in issue['articles']}), 2)
                self.assertEqual(len(issue['actions']), 3)
                self.assertFalse(issue.get('documented_impact'))
                data = {'entities':[{'id':c,'name':c} for c in issue['company_ids']],
                        'products':[], 'relationships':[]}
                result = risk_analysis.assess_issue(issue, data, as_of='2026-12-09')
                self.assertFalse(result['alert_eligible'])
                self.assertIsNone(result['risk_level'])
                urls = {s['url'] for s in issue['articles']}
                self.assertTrue(all(a['verification_url'] in urls and a['applicability'] for a in result['actions']))

    def test_history_dates_and_unattributed_sector_rule(self):
        lookup = {i['id']:i for i in self.new}
        for key in ['SIBANYE-MT-2024','TRIDENT-AK-PLANTS-2024','LAMB-ID-POTATO-2025']:
            self.assertEqual(lookup['ISS-'+key]['status'], 'historical')
            self.assertFalse(lookup['ISS-'+key]['calendar'])
        self.assertFalse(lookup['ISS-OREGON-EAB-WOOD']['company_ids'])
        self.assertIn('모든 제재목', lookup['ISS-OREGON-EAB-WOOD']['actions'][0]['applicability'])
        self.assertFalse(lookup['ISS-UEC-WY-CAPACITY']['product_ids'])
        self.assertIn('특정 아이다호 공장 사고', lookup['ISS-LAMB-ID-POTATO-2025']['actions'][0]['applicability'])
        for issue in self.new:
            for source in issue['articles']:
                if source['id'] in ('P42-LAMB-ANNUAL','P42-INTEL-ANNUAL','P42-MT-REPORT'):
                    self.assertIsNone(source['published_at'])
