import csv
import io
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from api.workspace_admin import preview,commit,batches


class IntakeTests(unittest.TestCase):
    def data(self,**changes):
        row={'candidate_id':'fixture','record_type':'company','name':'Explicit offline test fixture','region_id':'US-WA',
             'source_url':'https://example.invalid/fixture','source_title':'Fixture','source_publisher':'Test',
             'evidence_excerpt':'Synthetic test data; never operational.'};row.update(changes)
        stream=io.StringIO();writer=csv.DictWriter(stream,fieldnames=row);writer.writeheader();writer.writerow(row)
        return {'csv':stream.getvalue(),'filename':'fixture.csv'}

    def test_preview_commit_idempotent_unverified(self):
        with tempfile.TemporaryDirectory()as t:
            path=Path(t)/'intake.sqlite';root=Path(__file__).resolve().parents[1]
            result=preview(path,root,self.data());self.assertTrue(result['commit_allowed'])
            self.assertEqual(batches(path)['rows'][0]['status'],'preview')
            for _ in range(2):self.assertEqual(commit(path,result)['operational_records_changed'],0)
            with closing(sqlite3.connect(path))as db:
                self.assertEqual(db.execute('SELECT COUNT(*),MIN(verification_status) FROM intake_candidates').fetchone(),(1,'unverified'))
                self.assertEqual(db.execute('PRAGMA quick_check').fetchone()[0],'ok')

    def test_invalid_source_cannot_commit(self):
        with tempfile.TemporaryDirectory()as t:
            path=Path(t)/'intake.sqlite';result=preview(path,Path(__file__).resolve().parents[1],self.data(source_url='javascript:alert(1)'))
            self.assertFalse(result['commit_allowed'])
            with self.assertRaises(ValueError):commit(path,result)

    def test_size_and_unknown_batch_rejected(self):
        with tempfile.TemporaryDirectory()as t:
            path=Path(t)/'intake.sqlite'
            with self.assertRaises(ValueError):preview(path,Path(t),{'csv':'a'*1000001})
            with self.assertRaises(ValueError):commit(path,{'sha256':'0'*64})
