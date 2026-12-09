"""Official-source coverage must not manufacture alerts or universal obligations."""
import json
import unittest
from api import investigation, risk_analysis


class CompanyRiskCoverageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.issues = {i['id']: i for i in investigation.load(as_of='2026-12-08')['issues']}
        cls.ids = ['ISS-VESTAS-OFFSHORE-QUALITY', 'ISS-LONZA-SUPPLY-CONTINUITY',
                   'ISS-TRIDENT-RECALL-2021', 'ISS-AMD-EXPORT-LICENSES', 'ISS-MAERSK-SUEZ-ROUTING']

    def test_company_subjects_actions_and_no_invented_alerts(self):
        expected = ['CO-VESTAS','CO-LONZA','CO-TRIDENT','CO-AMD','CO-MAERSK']
        for identifier, company in zip(self.ids, expected):
            with self.subTest(company=company):
                issue = self.issues[identifier]
                self.assertEqual(issue['company_ids'], [company])
                self.assertFalse(issue['region_ids'])
                self.assertGreaterEqual(len({s['url'] for s in issue['articles']}), 2)
                self.assertIsNone(issue['assessment']['level'])
                data = {'entities':[{'id':company,'name':company}], 'products':[], 'relationships':[]}
                analysis = risk_analysis.assess_issue(issue, data, company=company, as_of='2026-12-08')
                self.assertFalse(analysis['alert_eligible'])
                self.assertIsNone(analysis['risk_level'])
                self.assertEqual(analysis['paths'][0]['basis'], 'issue_subject')
                self.assertEqual(analysis['impact_status'], 'historical_reference' if company=='CO-TRIDENT' else 'issue_subject')
                for action in analysis['actions']:
                    self.assertIn(action['action_type'], risk_analysis.ACTION_TYPES)
                    self.assertTrue(action['applicability'])
                    self.assertIn(action['verification_url'], {s['url'] for s in action['sources']})

    def test_historical_recall_lot_and_scheduled_voyages_stay_distinct(self):
        recall = self.issues['ISS-TRIDENT-RECALL-2021']
        self.assertEqual(recall['status'], 'historical')
        self.assertFalse(recall['calendar'])
        self.assertIn('GC101431', recall['facts'][0]['text'])
        self.assertIn('2023-01-14', recall['facts'][0]['text'])
        self.assertEqual(recall['timeline'][0]['date'], '2021-03-27')
        route = self.issues['ISS-MAERSK-SUEZ-ROUTING']
        self.assertEqual([r['date'] for r in route['calendar']], ['2026-12-20','2027-01-14'])
        self.assertTrue(all(r['temporal_status']=='upcoming' and '법정 기한 아님' in r['kind'] for r in route['calendar']))
        ops = next(s for s in self.issues['ISS-LONZA-SUPPLY-CONTINUITY']['articles'] if s['id']=='P36-LONZA-OPS')
        self.assertIsNone(ops['published_at'])
        self.assertIn('발행일 아님', self.issues['ISS-LONZA-SUPPLY-CONTINUITY']['timeline'][0]['kind'])


if __name__ == '__main__':
    unittest.main()
