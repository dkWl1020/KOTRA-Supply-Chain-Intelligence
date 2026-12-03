import csv
import io
import sqlite3
import tempfile
import unittest
import zipfile
from contextlib import closing
from pathlib import Path
from ingest.phase12_cbp_bulk import CA, STATES, run, code, protected
from api.phase12_economy import series


class Phase12Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name); self.db=self.root/'test.sqlite'
        with closing(sqlite3.connect(self.db)) as db:
            db.executescript('CREATE TABLE regions(region_id,fips); CREATE TABLE region_memberships(research_region_id,member_region_id,valid_to);')
            db.executemany('INSERT INTO regions VALUES (?,?)',[(x,x) for x in CA]); db.executemany('INSERT INTO region_memberships VALUES (?,?,NULL)',[('US-CA-NORTH',x) for x in CA]); db.commit()
        self.archive=self.root/'cbp23co.zip'
        self.make_archive()

    def make_archive(self,duplicate=False):
        buf=io.StringIO(); w=csv.writer(buf); w.writerow(['FIPSTATE','FIPSCTY','NAICS','EMPFLAG','EMP_NF','EMP','AP_NF','AP','EST'])
        for f in sorted(CA|{s+'001' for s in STATES}|{'06037','53003'}):
            w.writerow([f[:2],f[2:],'------','','G','20','H','100','5'])
        w.writerow(['53','001','334413','S','S','0','S','0','3']); w.writerow(['53','001','334---','','G','99','G','999','10'])
        if duplicate:w.writerow(['53','001','334413','','G','1','G','1','1'])
        with zipfile.ZipFile(self.archive,'w') as z:z.writestr('cbp23co.txt',buf.getvalue())

    def test_dry_apply_repeat_and_partial(self):
        dry=run(self.db,self.root,(2023,)); self.assertEqual(dry['years'][0]['counties']['US-CA-NORTH'],48)
        self.assertEqual(series(self.db)['status'],'not_imported')
        run(self.db,self.root,(2023,),True); run(self.db,self.root,(2023,),True)
        data=series(self.db,'334413'); wa=next(x for x in data['rows'] if x['year']==2023 and x['region_id']=='US-WA')
        self.assertIsNone(wa['establishments']); self.assertEqual(wa['establishments_reported_subtotal'],3); self.assertIsNone(wa['employment_reported_subtotal'])
        allwa=next(x for x in series(self.db)['rows'] if x['year']==2023 and x['region_id']=='US-WA'); self.assertEqual(allwa['employment'],40)
        with closing(sqlite3.connect(self.db)) as db:self.assertEqual(db.execute('SELECT COUNT(*) FROM phase12_cbp_county WHERE county_fips="06037"').fetchone()[0],0)

    def test_invalid_archive_preserves_old_rows(self):
        run(self.db,self.root,(2023,),True); self.make_archive(True)
        with self.assertRaises(ValueError):run(self.db,self.root,(2023,),True)
        self.assertEqual(series(self.db)['status'],'ok')

    def test_scope_mismatch(self):
        with closing(sqlite3.connect(self.db)) as db:db.execute('DELETE FROM region_memberships WHERE member_region_id=?',(next(iter(CA)),));db.commit()
        with self.assertRaises(ValueError):run(self.db,self.root,(2023,),True)

    def test_code_and_suppression(self):
        self.assertEqual(code('31----'),'31-33');self.assertEqual(code('334///'),'334');self.assertIsNone(protected('0','S',''));self.assertEqual(protected('0','G',''),0)
        with self.assertRaises(ValueError):series(self.db,'33%')
