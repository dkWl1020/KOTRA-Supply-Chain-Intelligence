import unittest
from scripts.phase10g_quality_audit import assess

class QualityAuditTests(unittest.TestCase):
    def test_flags_toc_and_preserves_pending(self):
        r=assess({'cik':'0000001750','excerpt':'Table of Contents Item 1 Business Item 1A Risk Factors Item 2 Properties', 'extraction_status':'review_required', 'source_sha256':'a'*64,'filing_url':'https://www.sec.gov/Archives/a'})
        self.assertIn('possible_table_of_contents',r['flags'])
        self.assertEqual(r['decision'],'manual_review_required')
    def test_long_excerpt_still_requires_review(self):
        r=assess({'cik':'0000001750','excerpt':'Our operations and business activities. '*30, 'extraction_status':'review_required','source_sha256':'b'*64,'filing_url':'https://www.sec.gov/Archives/b'})
        self.assertEqual(r['flags'],[])
        self.assertEqual(r['decision'],'manual_review_required')
