import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from contextlib import closing
from ingest.cbp_industry import parse, endpoint, import_archives, DDL
from api.industry_cbp import industry_summary


class CBPTests(unittest.TestCase):
    def payload(self, state='53', county='001'):
        return json.dumps([['NAME','NAICS2017','ESTAB','EMP','PAYANN','state','county'],
                           ['Test','334', '5','100','2000',state,county]]).encode()

    def test_parse_and_california_filter(self):
        self.assertEqual(len(parse(self.payload('06','001'),2023,'CA',endpoint(2023,'CA'))),1)
        with self.assertRaises(ValueError):
            parse(self.payload('06','037'),2023,'CA',endpoint(2023,'CA'))

    def test_bad_schema(self):
        with self.assertRaises(ValueError):
            parse(b'<html>error</html>',2023,'WA',endpoint(2023,'WA'))

    def test_import_and_readonly_query(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            folder=root/'runtime'/'cbp_raw';folder.mkdir(parents=True)
            from ingest.cbp_industry import STATES
            for state, code in STATES.items():
                (folder/f'cbp_2023_{state}.json').write_bytes(self.payload(code))
            db=root/'cbp.sqlite'
            self.assertEqual(import_archives(root,2023,db)['records'],7)
            self.assertFalse(db.exists())
            self.assertEqual(import_archives(root,2023,db,True)['status'],'imported')
            self.assertEqual(industry_summary(db,year=2023,region='US-WA',naics='334')['rows'][0]['establishments'],5)
            self.assertEqual(import_archives(root,2023,db,True)['records'],7)

if __name__=='__main__':unittest.main()
