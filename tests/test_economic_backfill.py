import tempfile
import unittest
from pathlib import Path
from ingest.economic_backfill import backfill, jobs

class BackfillTests(unittest.TestCase):
    def test_seven_regions_only(self):
        rows=list(jobs(('bls',),2023,2023,['001','013']))
        self.assertEqual(len(rows),8)
        self.assertNotIn(('bls',2023,'CA','state'),rows)
        self.assertIn(('bls',2023,'06001','county'),rows)

    def test_dry_run_does_not_call_collector(self):
        with tempfile.TemporaryDirectory() as tmp:
            def forbidden(**kwargs):
                self.fail('Network called in dry-run')
            result=backfill(root=tmp,sources=('bea',),start_year=2023,end_year=2023,
                counties=['001'],dry_run=True,state_collector=forbidden,county_collector=forbidden)
            self.assertEqual(result['planned'],7)
            self.assertFalse((Path(tmp)/'runtime'/'economic_backfill.jsonl').exists())

    def test_success_failure_and_limit(self):
        with tempfile.TemporaryDirectory() as tmp:
            calls=[]
            def collect(**kwargs):
                calls.append(kwargs)
                if kwargs['states']==['OR']:
                    raise ValueError('key=secret')
                return [{'status':'inserted'}]
            result=backfill(root=tmp,sources=('bls',),start_year=2023,end_year=2023,
                counties=['001'],max_requests=3,delay=0,state_collector=collect)
            self.assertEqual((result['collected'],result['failed'],result['attempted']),(2,1,3))
            log=(Path(tmp)/'runtime'/'economic_backfill.jsonl').read_text()
            self.assertNotIn('secret',log)
            self.assertIn('ValueError',log)

    def test_invalid_county(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                backfill(root=tmp,counties=['025'],dry_run=True)
