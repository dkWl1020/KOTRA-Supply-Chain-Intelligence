"""Regression tests for normalized SEC profile field mapping."""
import importlib.util
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts' / 'phase10a_company_coverage.py'
spec = importlib.util.spec_from_file_location('phase10a_company_coverage', SCRIPT)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


class SecMappingTests(unittest.TestCase):
    def test_meaningful_nested_values(self):
        self.assertFalse(mod.has_value({'street1': '', 'city': None}))
        self.assertTrue(mod.has_value({'street1': '', 'city': 'Seattle'}))
        self.assertFalse(mod.has_value(['', None, {}]))
        self.assertTrue(mod.has_value(['', 'A']))

    def test_normalized_fields_and_missing_values(self):
        with tempfile.TemporaryDirectory() as directory:
            db_path = Path(directory) / 'test.sqlite'
            with closing(sqlite3.connect(db_path)) as conn:
                conn.execute('CREATE TABLE company_sec_profiles (profile_json TEXT, source_url TEXT)')
                profiles = [
                    {'cik': '123', 'name': 'Example', 'sic_description': 'Semiconductors',
                     'entity_type': 'operating', 'business_address': {'city': 'Seattle'},
                     'mailing_address': {'city': ''}, 'former_names': [], 'website': ''},
                    {'cik': '456', 'name': 'Other', 'sic_description': ' ',
                     'business_address': {'city': None}, 'mailing_address': {'city': 'Portland'},
                     'former_names': [{'name': 'Old Co'}]},
                ]
                conn.executemany('INSERT INTO company_sec_profiles VALUES (?, ?)',
                                 [(json.dumps(p), 'https://example.org') for p in profiles])
                conn.commit()
            result = mod.audit(db_path)['sec_profile_fields']
            self.assertEqual(result['valid_json'], 2)
            self.assertEqual(result['fields']['sic_description']['populated'], 1)
            self.assertEqual(result['fields']['business_address']['populated'], 1)
            self.assertEqual(result['fields']['mailing_address']['populated'], 1)
            self.assertEqual(result['fields']['former_names']['populated'], 1)
            self.assertEqual(result['fields']['website']['populated'], 0)
            self.assertNotIn('sicDescription', result['fields'])


if __name__ == '__main__':
    unittest.main()
