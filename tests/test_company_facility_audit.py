import csv
import tempfile
import unittest
from pathlib import Path
from ingest.company_facility_audit import audit


class CatalogAuditTests(unittest.TestCase):
    def make_catalog(self, root, bad=False):
        data = Path(root) / 'data'
        data.mkdir()
        fixtures = {
            'companies.csv': (['company_id', 'name_en', 'website', 'parent_company_id'], [['CO-1', 'Example', 'https://example.org', '']]),
            'facilities.csv': (['facility_id', 'operator_company_id', 'owner_company_id', 'region_id', 'latitude', 'longitude', 'coordinate_source'], [['FAC-1', 'MISSING' if bad else 'CO-1', '', 'US-WA', '', '', '']]),
            'regions.csv': (['region_id'], [['US-WA']]),
            'sources.csv': (['source_id'], [['SRC-1']]),
            'evidence.csv': (['record_type', 'record_id', 'source_id', 'review_status'], [['companies', 'CO-1', 'SRC-1', 'source_read'], ['facilities', 'FAC-1', 'SRC-1', 'source_read']]),
        }
        for name, (fields, rows) in fixtures.items():
            with (data / name).open('w', newline='', encoding='utf-8') as stream:
                writer = csv.writer(stream)
                writer.writerow(fields)
                writer.writerows(rows)

    def test_clean(self):
        with tempfile.TemporaryDirectory() as root:
            self.make_catalog(root)
            self.assertEqual(audit(root)['issue_total'], 0)

    def test_unknown_operator(self):
        with tempfile.TemporaryDirectory() as root:
            self.make_catalog(root, bad=True)
            self.assertEqual(audit(root)['issue_counts']['facility_unknown_company'], 1)

    def test_missing_file_and_limit(self):
        with tempfile.TemporaryDirectory() as root:
            with self.assertRaises(FileNotFoundError):
                audit(root)
            with self.assertRaises(ValueError):
                audit(root, 0)
