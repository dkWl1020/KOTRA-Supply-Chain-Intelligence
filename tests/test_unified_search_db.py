import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from ingest.unified_search_db import apply, audit, search, campus

class UnifiedSearchTests(unittest.TestCase):
    def test_full_coverage_and_campus(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'db.sqlite'
            with closing(sqlite3.connect(path)) as db:
                with db:
                    db.execute('CREATE TABLE facility_unified_mart (registry_id TEXT, facility_name TEXT, street TEXT, city TEXT, county TEXT, state TEXT, postal TEXT, site_type TEXT, source_url TEXT)')
                    db.execute('CREATE TABLE facility_unified_organization (registry_id TEXT, group_id TEXT)')
                    db.execute('CREATE TABLE frs_organization_name_groups (group_id TEXT, display_name TEXT)')
                    db.executemany('INSERT INTO facility_unified_mart VALUES (?,?,?,?,?,?,?,?,?)',[
                        ('1','INTEL CORP','2501 NE CENTURY BLVD','HILLSBORO','WASHINGTON','OR','97124','STATIONARY','url'),
                        ('2','INTEL RONLER','2501 NE CENTURY BLVD','HILLSBORO','WASHINGTON','OR','97124','STATIONARY','url'),
                        ('3','INTELICOAT','OTHER RD','PORTLAND','MULTNOMAH','OR','97217','STATIONARY','url')])
                    db.execute("INSERT INTO frs_organization_name_groups VALUES ('g','INTEL CORPORATION')")
                    db.execute("INSERT INTO facility_unified_organization VALUES ('1','g')")
            self.assertEqual(audit(path)['facilities'],3)
            self.assertEqual(audit(path)['campus_candidate_groups'],1)
            self.assertEqual(apply(path)['facilities'],3)
            self.assertEqual(search(path,query='Intel')['total'],2)
            self.assertEqual(search(path,query='INTEL CORP')['total'],1)
            self.assertEqual(search(path,organization='INTEL')['total'],1)
            self.assertEqual(len(campus(path,'1')['rows']),2)
            self.assertEqual(apply(path)['facilities'],3)
    def test_validation(self):
        with self.assertRaises(ValueError): search('missing.sqlite',naics='bad')
        with self.assertRaises(ValueError): search('missing.sqlite',limit=True)
