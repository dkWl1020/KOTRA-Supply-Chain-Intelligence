import json
from pathlib import Path
import tempfile
import unittest
from ingest.sec_excerpt_cleanup import clean_excerpt
from ingest.sec_excerpt_cleanup_cli import run


class CleanupTests(unittest.TestCase):
    def test_page_artifacts_removed_but_business_preserved(self):
        text = 'Business facts.\n\n2\n\nTable of Contents\n\nAdditional facts.'
        result = clean_excerpt(text)
        self.assertIn('Business facts.', result['cleaned_excerpt'])
        self.assertIn('Additional facts.', result['cleaned_excerpt'])
        self.assertNotIn('Table of Contents', result['cleaned_excerpt'])

    def test_forward_looking_flag_not_removed(self):
        result = clean_excerpt('Cautionary Forward-Looking Statements\n\nBusiness details')
        self.assertIn('forward_looking_preface_review', result['cleanup_flags'])
        self.assertIn('Cautionary', result['cleaned_excerpt'])

    def test_source_unchanged_and_pending(self):
        with tempfile.TemporaryDirectory() as root:
            src, dst = Path(root) / 'src', Path(root) / 'dst'
            src.mkdir()
            original = {'cik': '0000000001', 'excerpt': 'Hello\n\n1\n\nTable of Contents\n\nWorld'}
            (src / '0000000001.json').write_text(json.dumps(original), encoding='utf-8')
            report = run(src, dst)
            self.assertEqual(report['processed'], 1)
            self.assertEqual(json.loads((src / '0000000001.json').read_text()), original)
            self.assertEqual(json.loads((dst / '0000000001.json').read_text())['cleanup_status'], 'pending_review')


if __name__ == '__main__':
    unittest.main()
