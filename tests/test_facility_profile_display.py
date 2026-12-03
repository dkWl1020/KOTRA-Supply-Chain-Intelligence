import unittest
from unittest.mock import patch
from ingest.epa_facility_platform import _industry_label, _county_and_industry

class ProfileDisplayTests(unittest.TestCase):
    def test_known_industry_and_fallback(self):
        self.assertEqual(_industry_label('311710'), '수산물 가공 및 보존업')
        self.assertEqual(_industry_label('334413'), '반도체 및 관련 소자 제조업')
        self.assertIsNone(_industry_label('999999'))

    def test_optional_db_absence(self):
        with patch('ingest.epa_facility_platform.ECONOMIC_DB') as db:
            db.is_file.return_value = False
            self.assertEqual(_county_and_industry('US-AK', '02060', '311710'), {'county_name': None, 'regional_industry': None})
