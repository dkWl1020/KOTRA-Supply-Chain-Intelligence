import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from contextlib import closing
from ingest.frs_entity_resolution import run,lookup,facilities,normalize_name

class EntityTests(unittest.TestCase):
    def test_name(self):
        self.assertEqual(normalize_name('Acme, Inc.'),'ACME INC')
        self.assertNotEqual(normalize_name('Acme LLC'),normalize_name('Acme Inc'))

    def test_import_and_repeat_windows_safe(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'test.sqlite'
            with closing(sqlite3.connect(path)) as db:
                db.executescript('''CREATE TABLE frs_national_facility(registry_id TEXT PRIMARY KEY,primary_name TEXT,city TEXT,state TEXT,site_type TEXT,detail_url TEXT);
                CREATE TABLE frs_national_related(registry_id TEXT,kind TEXT,row_hash TEXT,payload_json TEXT,source_archive_sha256 TEXT);
                CREATE TABLE frs_national_import_log(archive_sha256 TEXT);''')
                db.execute("INSERT INTO frs_national_import_log VALUES ('sha')")
                for rid in ('1','2'):
                    db.execute('INSERT INTO frs_national_facility VALUES (?,?,?,?,?,?)',(rid,'Plant '+rid,'City','WA','Plant','https://epa.gov'))
                    db.execute('INSERT INTO frs_national_related VALUES (?,?,?,?,?)',(rid,'organization',rid,json.dumps({'ORG_NAME':'Acme, Inc.','AFFILIATION_TYPE':'OWNER'}),'sha'))
                db.commit()
            self.assertEqual(run(path)['name_groups'],1)
            self.assertEqual(run(path,True)['linked_rows'],2)
            self.assertEqual(run(path,True)['linked_rows'],2)
            g=lookup(path,'Acme')['rows'][0]
            self.assertEqual(g['facilities'],2)
            self.assertEqual(len(facilities(path,g['group_id'])['rows']),2)
