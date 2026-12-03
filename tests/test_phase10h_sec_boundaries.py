import unittest
from ingest.sec_business_enrichment import extract_candidate

class BoundaryTests(unittest.TestCase):
    def test_full_section_no_4000_character_cutoff(self):
        raw = ('<html><p>Item 1. Business</p><p>' + 'Operations and products. '*300 +
               '</p><p>Item 1A. Risk Factors</p><p>Not part of business.</p></html>').encode()
        result = extract_candidate(raw)
        self.assertEqual(result['extraction_status'], 'review_required')
        self.assertGreater(len(result['excerpt']), 4000)
        self.assertNotIn('Not part of business', result['excerpt'])
    def test_toc_does_not_override_actual_body(self):
        raw = ('<html><p>Table of Contents</p><p>Item 1. Business</p><p>Item 1A. Risk Factors</p>'
               '<p>Item 1. Business</p><p>' + 'Real operations. '*100 +
               '</p><p>Item 1A. Risk Factors</p></html>').encode()
        result = extract_candidate(raw)
        self.assertEqual(result['extraction_status'], 'review_required')
        self.assertIn('Real operations', result['excerpt'])
    def test_ambiguous_or_missing_boundary_never_approved(self):
        raw = b'<html><p>Item 1. Business</p><p>Some text but no end heading.</p></html>'
        self.assertEqual(extract_candidate(raw)['extraction_status'], 'ambiguous_boundaries')
    def test_multiple_full_sections_are_ambiguous(self):
        body = '<p>Item 1. Business</p><p>' + 'Business operations. '*100 + '</p><p>Item 1A. Risk Factors</p>'
        self.assertEqual(extract_candidate(('<html>'+body+body+'</html>').encode())['extraction_status'], 'ambiguous_boundaries')

if __name__ == '__main__': unittest.main()
