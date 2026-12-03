import csv
import io
import tempfile
import unittest
import zipfile
from pathlib import Path
from ingest.bls_historical import collect_year
from ingest.economic_backfill import backfill

class FakeResponse(io.BytesIO):
    def __enter__(self): return self
    def __exit__(self,*args): self.close()

class HistoricalTests(unittest.TestCase):
    def test_zip_extracts_only_target_areas(self):
        buf=io.BytesIO()
        with zipfile.ZipFile(buf,'w') as z:
            z.writestr('1990.annual.by_area.csv',
                'area_fips,year,annual_avg_emplvl\n53000,1990,100\n06001,1990,200\n06025,1990,300\n01000,1990,400\n')
        with tempfile.TemporaryDirectory() as tmp:
            result=collect_year(root=tmp,year=1990,opener=lambda req,timeout:FakeResponse(buf.getvalue()))
            self.assertEqual({x['area'] for x in result['areas']},{'53000','06001'})
            self.assertEqual(result['archive_status'],'inserted')
            again=collect_year(root=tmp,year=1990,opener=lambda req,timeout:FakeResponse(buf.getvalue()))
            self.assertEqual(again['archive_status'],'duplicate')
    def test_legacy_bls_deferred(self):
        with tempfile.TemporaryDirectory() as tmp:
            result=backfill(root=tmp,sources=('bls',),start_year=1990,end_year=1990,
                            counties=['001'],dry_run=True)
            self.assertEqual(result['historical_bls_deferred'],7)
            self.assertEqual(result['planned'],0)
