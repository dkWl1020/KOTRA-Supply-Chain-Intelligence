import csv
import io
import sqlite3
import tempfile
import unittest
import zipfile
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from api import research, workspace_data
from ingest import state_registry


class StateRegistryTests(unittest.TestCase):
    def test_local_build_and_report(self):
        # Isolated fixtures. No network, operational database or real facility claims.
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            db = root/'index.sqlite'
            data = io.StringIO()
            header = ('REGISTRY_ID STATE_CODE PRIMARY_NAME NAICS_CODES NAICS_CODE_DESCRIPTIONS '
                      'COUNTY_NAME LOCATION_ADDRESS CITY_NAME POSTAL_CODE SITE_TYPE_NAME '
                      'FRS_FACILITY_DETAIL_REPORT_URL LATITUDE83 LONGITUDE83').split()
            writer = csv.writer(data)
            writer.writerow(header)
            for rid, lat in [('000000000001', '44'), ('000000000002', '')]:
                writer.writerow([rid, 'OR', 'TEST ONLY', '334111, 334413', '', '', '', '', '', '',
                                 'https://example.org/', lat, '-120'])
            with zipfile.ZipFile(root/'or.zip', 'w') as z:
                z.writestr('STATE_SINGLE_OR.CSV', data.getvalue())
            with patch.object(state_registry, 'STATES', ('or',)):
                state_registry.build(root, db)
                with self.assertRaises(FileExistsError):
                    state_registry.build(root, db)
            params = dict(q='test', state='OR', naics='3344', bbox='-123,42,-117,46')
            result = workspace_data.map_data(db, params)
            self.assertEqual(result['total'], 1)
            self.assertEqual(workspace_data.map_data(db, dict(params, state='WA'))['total'], 0)
            self.assertEqual(workspace_data.browse(db, dict(kind='facilities', q='test'))['total'], 2)
            facility = workspace_data.facility(db, result['rows'][0]['registry_id'])
            self.assertEqual(facility['organizations'], [])
            self.assertIn('334413', research.saved_detail('facility', facility))
            notebook = root/'notebook.sqlite'
            item = research.save(notebook, db, root/'core.sqlite',
                                 {'kind':'facility','entity_id':facility['registry_id']})
            report = research.create_report(notebook, {'item_ids':[item['id']]})
            with closing(sqlite3.connect(notebook)) as conn:
                import json
                doc = json.loads(conn.execute('SELECT document_json FROM research_reports WHERE id=?',
                                              (report['id'],)).fetchone()[0])
                self.assertIn('334413', doc['sections'][0]['text'])
                self.assertEqual(doc['charts'][0]['points'][0]['latitude'], 44)
            with closing(sqlite3.connect(db)) as conn:
                self.assertEqual(conn.execute('SELECT records,points FROM registry_import').fetchone(), (2,1))
