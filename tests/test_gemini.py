import json
import unittest
from unittest.mock import patch
from api import gemini


class GeminiTests(unittest.TestCase):
    def setUp(self):
        self.data = {'issue_id': 'ISS-BOEING-IAM-2024', 'consent': True, 'note': 'private-fixture'}

    def response(self, n):
        reply = {k: {'fact': n, 'text': 'fixture'} for k in ('conclusion', 'scenario', 'followup')}
        return {'candidates': [{'content': {'parts': [{'text': json.dumps(reply)}]}}]}

    @patch('api.gemini.generate')
    def test_missing_consent_or_key_stays_local(self, send):
        with patch.dict('os.environ', GEMINI_API_KEY=''):
            with self.assertRaises(ValueError):
                gemini.analyze(self.data)
        with patch.dict('os.environ', GEMINI_API_KEY='fixture'):
            with self.assertRaises(ValueError):
                gemini.analyze(dict(self.data, consent=False))
        send.assert_not_called()

    @patch.dict('os.environ', GEMINI_API_KEY='fixture')
    @patch('api.gemini.generate')
    def test_public_facts_only(self, send):
        send.return_value = self.response(0)
        result = gemini.analyze(self.data)
        request = json.dumps(send.call_args.args[0])
        self.assertNotIn('private-fixture', request)
        self.assertIn('historical', request)
        self.assertEqual(len(result['sections']), 3)
        self.assertEqual(result['sections'][0]['sources'][0]['status'], 'verified')

    @patch.dict('os.environ', GEMINI_API_KEY='fixture')
    @patch('api.gemini.generate')
    def test_unknown_citation_rejected(self, send):
        send.return_value = self.response(-1)
        with self.assertRaises(ValueError):
            gemini.analyze(self.data)
