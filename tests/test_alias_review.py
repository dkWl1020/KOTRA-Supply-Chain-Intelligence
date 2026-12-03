import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from ingest.curate import _create
from ingest.alias_review import review_alias


class AliasReviewTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        runtime = self.root / 'runtime'
        runtime.mkdir()
        self.path = runtime / 'candidates.sqlite'
        with closing(sqlite3.connect(self.path)) as db:
            _create(db)
            with db:
                db.execute("INSERT INTO candidate_entities VALUES (1,'company','SK hynix','sk hynix','unverified','2026-01-01')")
                db.execute("INSERT INTO candidate_entities VALUES (2,'company','Micron','micron','unverified','2026-01-01')")
                db.execute("INSERT INTO candidate_aliases VALUES ('company','sk hynix',1,'SK hynix')")
                db.execute("INSERT INTO candidate_aliases VALUES ('company','micron',2,'Micron')")

    def decide(self, **kw):
        args = dict(root=self.root, entity_type='company', candidate_id=1, alias='SK하이닉스',
                    decision='approve', reviewer='reviewer', reason='Official corporate site', evidence_ref='SRC-1')
        args.update(kw)
        return review_alias(**args)

    def test_approval_maps_and_audits(self):
        self.assertTrue(self.decide()['mapped'])
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("SELECT candidate_id FROM candidate_aliases WHERE normalized_alias='sk하이닉스'").fetchone()[0], 1)
            self.assertEqual(db.execute('SELECT count(*) FROM alias_review_log').fetchone()[0], 1)

    def test_rejection_is_audited_without_mapping(self):
        self.decide(decision='reject')
        with closing(sqlite3.connect(self.path)) as db:
            self.assertIsNone(db.execute("SELECT candidate_id FROM candidate_aliases WHERE normalized_alias='sk하이닉스'").fetchone())
            self.assertEqual(db.execute("SELECT decision FROM alias_review_log").fetchone()[0], 'reject')

    def test_conflict_fails_closed(self):
        with self.assertRaisesRegex(ValueError, 'already assigned'):
            self.decide(alias='Micron')
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute('SELECT count(*) FROM alias_review_log').fetchone()[0], 0)

    def test_invalid_reviewer_and_type(self):
        with self.assertRaises(ValueError):
            self.decide(reviewer=' ')
        with self.assertRaises(ValueError):
            self.decide(entity_type='facility')

    def test_duplicate_approval_keeps_single_mapping_and_logs_reviews(self):
        self.decide()
        self.decide(reason='Second verification')
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM candidate_aliases WHERE normalized_alias='sk하이닉스'").fetchone()[0], 1)
            self.assertEqual(db.execute('SELECT count(*) FROM alias_review_log').fetchone()[0], 2)


if __name__ == '__main__':
    unittest.main()
