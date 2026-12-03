import csv
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from ingest.epa_auto_validation_import import run, inputs


class AutoImportTests(unittest.TestCase):
    def test_dry_run_apply_and_idempotence(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for i, path in enumerate(inputs(root)):
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open('w', newline='', encoding='utf-8') as f:
                    w = csv.DictWriter(f, fieldnames=['candidate_id','record_type','name','region_id','source_url','source_title','source_publisher','evidence_excerpt'])
                    w.writeheader()
                    w.writerow(dict(candidate_id=f'EPA-{i:016x}',record_type='facilities',name=f'Facility {i}',region_id='US-CA-NORTH' if i == 6 else 'US-'+('WA','OR','ID','WY','MT','AK')[i],source_url='https://echogeo.epa.gov/a',source_title='EPA',source_publisher='EPA',evidence_excerpt='EPA record'))
                if i < 6:
                    path.with_suffix('.json').write_text(json.dumps({'truncated':False,'manufacturing_only':True}))
            db = root / 'db.sqlite'
            self.assertEqual(run(root, db)['valid_unique_candidates'],7)
            self.assertFalse(db.exists())
            self.assertEqual(run(root, db, True)['inserted'],7)
            self.assertEqual(run(root, db, True)['inserted'],0)
            with closing(sqlite3.connect(db)) as conn:
                self.assertEqual(conn.execute('SELECT COUNT(*) FROM epa_facility_candidates').fetchone()[0],7)
                self.assertEqual(conn.execute('SELECT SUM(manufacturing_confirmed) FROM epa_facility_candidates').fetchone()[0],0)

    def test_missing_sources_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaises(FileNotFoundError):
                run(temp, Path(temp)/'db.sqlite', True)


if __name__ == '__main__':
    unittest.main()
