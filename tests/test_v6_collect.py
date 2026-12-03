import tempfile
import unittest
from pathlib import Path
from scripts.v6_collect import run


class CollectionRunnerTests(unittest.TestCase):
    def test_source_failure_journal_and_due_prevent_immediate_retry(self):
        with tempfile.TemporaryDirectory()as t:
            calls=[]
            def collector(database,raw):calls.append(database);return {'fixture':{'status':'failed','error':'offline fixture'}}
            self.assertEqual(run(t,collector=collector)['status'],'failed')
            self.assertEqual(run(t,collector=collector)['status'],'not_due')
            self.assertEqual(len(calls),1)
            self.assertIn('offline fixture',(Path(t)/'runtime/v6_operations/collection_history.jsonl').read_text())
