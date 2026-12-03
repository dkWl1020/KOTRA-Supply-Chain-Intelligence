import json
from pathlib import Path
import tempfile
import unittest
from ingest.sec_business_review import assess
from ingest.sec_business_review_cli import run


class BusinessReviewTests(unittest.TestCase):
    def test_preface_removed_only_from_review_copy(self):
        preface = 'Cautionary Statement Regarding Forward-Looking Statements\n' + ('Risk language. ' * 30)
        body = 'Overview\n' + ('AMD designs processors. ' * 35)
        result = assess({'excerpt': preface + '\n' + body, 'filing_url': 'https://www.sec.gov/Archives/x', 'source_sha256': 'a'*64})
        self.assertTrue(result['review_excerpt'].startswith('Overview'))
        self.assertIn('preface_excluded_from_review_copy', result['review_flags'])
        self.assertEqual(result['review_status'], 'pending_human_review')

    def test_ambiguous_preface_not_silently_dropped(self):
        result = assess({'excerpt': 'Forward-looking statements\n' + 'Business text ' * 80})
        self.assertIn('preface_boundary_unresolved', result['review_flags'])
        self.assertTrue(result['review_excerpt'].startswith('Forward-looking'))

    def test_source_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            source, output = Path(tmp)/'src', Path(tmp)/'dst'
            source.mkdir()
            record = {'cik': '0000001750', 'excerpt': 'Business text ' * 100}
            path = source/'0000001750.json'
            path.write_text(json.dumps(record), encoding='utf-8')
            report = run(source, output)
            self.assertEqual(report['processed'], 1)
            self.assertEqual(json.loads(path.read_text()), record)
            self.assertEqual(json.loads((output/path.name).read_text())['review_status'], 'pending_human_review')


if __name__ == '__main__':
    unittest.main()
