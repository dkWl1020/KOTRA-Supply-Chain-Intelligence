import csv
import tempfile
import unittest
from pathlib import Path
from ingest.company_candidate_intake import review


class CandidateIntakeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / 'data').mkdir()
        self._csv('companies.csv', ['company_id', 'name_en'], [['CO-A', 'Example Corp']])
        self._csv('facilities.csv', ['facility_id', 'facility_name', 'region_id'], [['FAC-A', 'Example Plant', 'US-WA']])
        self._csv('regions.csv', ['region_id'], [['US-WA'], ['US-CA-NORTH']])

    def _csv(self, filename, fields, rows):
        with (self.root / 'data' / filename).open('w', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(fields)
            writer.writerows(rows)

    def _candidate(self, **changes):
        values = dict(candidate_id='NEW-1', record_type='company', name='New Corp', region_id='US-WA',
                      source_url='https://example.org/report', source_title='Report',
                      source_publisher='Agency', evidence_excerpt='The company operates in Washington.')
        values.update(changes)
        path = self.root / 'queue.csv'
        with path.open('w', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=list(values))
            writer.writeheader()
            writer.writerow(values)
        return path

    def test_valid_candidate_still_needs_review(self):
        report = review(self.root, self._candidate())
        self.assertEqual(report['candidates'][0]['status'], 'needs_review')
        self.assertFalse((self.root / 'data' / 'evidence.csv').exists())

    def test_existing_company_flagged(self):
        report = review(self.root, self._candidate(name='Example Corp'))
        self.assertEqual(report['candidates'][0]['possible_matches'], ['CO-A'])

    def test_invalid_source_and_region(self):
        report = review(self.root, self._candidate(source_url='file:///secret', region_id='US-CA'))
        self.assertEqual(report['candidates'][0]['status'], 'needs_correction')

    def test_epa_plural_facility_is_schema_valid_not_verified(self):
        report = review(self.root, self._candidate(
            record_type='facilities', name='Example Manufacturing Site',
            region_id='US-CA-NORTH',
            source_url='https://echogeo.epa.gov/arcgis/rest/services/ECHO/Facilities/MapServer/0',
            source_title='EPA ECHO facility map record',
            source_publisher='US EPA',
            evidence_excerpt='EPA listed facility Example Manufacturing Site.'))
        row = report['candidates'][0]
        self.assertEqual(row['record_type'], 'facility')
        self.assertEqual(row['status'], 'needs_review')
        self.assertEqual(report['schema_valid_count'], 1)
        self.assertEqual(report['verified_count'], 0)

    def test_plural_company_alias(self):
        report = review(self.root, self._candidate(record_type='companies'))
        self.assertEqual(report['candidates'][0]['record_type'], 'company')

    def test_invalid_type_still_rejected(self):
        report = review(self.root, self._candidate(record_type='warehouse'))
        self.assertEqual(report['candidates'][0]['status'], 'needs_correction')

    def test_invalid_limit(self):
        with self.assertRaises(ValueError):
            review(self.root, self._candidate(), 0)


if __name__ == '__main__':
    unittest.main()
