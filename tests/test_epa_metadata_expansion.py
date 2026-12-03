import csv
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from ingest.epa_auto_validation_import import DDL as BASE_DDL
from ingest.epa_metadata_import import run
from ingest.epa_facility_platform import query, detail
from ingest.epa_facility_candidates import _candidate, FIELDS

class ExpansionTests(unittest.TestCase):
    def test_candidate_metadata_and_filter(self):
        fields={'name':'FAC_NAME','fips':'FAC_FIPS_CODE','id':'REGISTRY_ID',
                'lat':None,'lon':None,'naics':'FAC_NAICS','oid':'OBJECTID',
                'address_fields':['FAC_STREET','FAC_CITY']}
        a={'FAC_NAME':'Example Works','FAC_FIPS_CODE':'53001','REGISTRY_ID':'123',
           'FAC_NAICS':'334413','OBJECTID':42,'FAC_STREET':'12 Test St','FAC_CITY':'Seattle'}
        row=_candidate(a,fields,'WA',0,set())
        self.assertEqual(row['naics_codes'],'334413')
        self.assertEqual(row['address'],'12 Test St, Seattle')
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);directory=root/'inputs';directory.mkdir()
            for state in ('wa','or','id','wy','mt','ak'):
                p=directory/f'epa_{state}_manufacturing.csv'
                with p.open('w',newline='',encoding='utf-8') as f:
                    writer=csv.DictWriter(f,fieldnames=FIELDS);writer.writeheader()
                    if state=='wa':writer.writerow(row)
                p.with_suffix('.json').write_text(json.dumps({'truncated':False,'manufacturing_only':True}))
            with (directory/'epa_ca_manufacturing_complete.csv').open('w',newline='',encoding='utf-8') as f:
                csv.DictWriter(f,fieldnames=FIELDS).writeheader()
            dbpath=root/'epa.sqlite'
            with closing(sqlite3.connect(dbpath)) as db:
                with db:
                    db.execute(BASE_DDL)
                    db.execute('''INSERT INTO epa_facility_candidates VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
                        (row['candidate_id'],row['name'],row['region_id'],row['source_url'],row['source_title'],row['source_publisher'],row['evidence_excerpt'],None,None,'','test','a'*64,'auto_validated',0))
            self.assertEqual(run(directory,dbpath)['with_naics'],1)
            self.assertEqual(run(directory,dbpath,True)['status'],'imported')
            self.assertEqual(run(directory,dbpath,True)['status'],'imported')
            self.assertEqual(query(dbpath,naics='334413')['total'],1)
            self.assertEqual(detail(dbpath,row['candidate_id'])['address'],'12 Test St, Seattle')
            self.assertEqual(query(dbpath,naics='311')['total'],0)

if __name__=='__main__': unittest.main()
