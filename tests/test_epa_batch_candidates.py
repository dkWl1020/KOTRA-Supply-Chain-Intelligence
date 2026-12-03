import csv
import tempfile
import unittest
from pathlib import Path
from ingest.epa_batch_candidates import run


class BatchTests(unittest.TestCase):
    def test_separate_files_resume_and_force(self):
        calls = []
        def fake(**kw):
            calls.append(kw['state'])
            return {'rows': [{'candidate_id': 'EPA-' + kw['state'], 'name': 'Example'}],
                    'state': kw['state'], 'source': 'https://example.org',
                    'retrieved_at': '2026-01-01', 'total_matches': 2,
                    'fetched_features': 1, 'truncated': True, 'warning': 'unverified'}
        with tempfile.TemporaryDirectory() as temp:
            first = run(output_dir=temp, states=['WA', 'CA'], collector=fake)
            self.assertEqual(len(calls), 2)
            self.assertTrue(all(r['truncated'] for r in first))
            with (Path(temp) / 'epa_wa_all.csv').open(encoding='utf-8') as stream:
                self.assertEqual(len(list(csv.DictReader(stream))), 1)
            second = run(output_dir=temp, states=['WA', 'CA'], collector=fake)
            self.assertEqual(len(calls), 2)
            self.assertTrue(all(r['status'] == 'skipped_existing' for r in second))
            run(output_dir=temp, states=['WA'], collector=fake, force=True)
            self.assertEqual(len(calls), 3)

    def test_bad_inputs(self):
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaises(ValueError): run(output_dir=temp, states=['WA', 'WA'])
            with self.assertRaises(ValueError): run(output_dir=temp, page_size=0)
            with self.assertRaises(ValueError): run(output_dir=temp, max_records=True)


if __name__ == '__main__':
    unittest.main()
