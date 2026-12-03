import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from contextlib import closing
from ingest.events_v6 import collect,usgs_rows,fr_rows
from api.workspace_events import events,detail
from api.ews_rules import assess


class EventTests(unittest.TestCase):
    def test_source_parsing_and_no_inferred_impact(self):
        data={'type':'FeatureCollection','features':[{'id':'test','geometry':{'coordinates':[-122,47,10]},'properties':{'title':'Fixture','time':1700000000000,'url':'https://earthquake.usgs.gov/earthquakes/eventpage/test'}}]}
        r=usgs_rows(data);self.assertEqual(len(r),1);self.assertIn('피해',r[0][7])
        data['features'][0]['properties']['url']='https://attacker.invalid'
        with self.assertRaises(ValueError):usgs_rows(data)

    def test_collection_idempotence_and_source_failure_preserves_rows(self):
        with tempfile.TemporaryDirectory()as t:
            root=Path(t);p=root/'events.sqlite'
            def fetch(url):
                if 'usgs.gov' in url:return b'{"type":"FeatureCollection","features":[]}'
                return json.dumps({'results':[{'document_number':'2026-test','title':'Fixture regulation','publication_date':'2026-01-01','html_url':'https://www.federalregister.gov/documents/fixture'}]}).encode()
            collect(p,root/'raw',fetch);collect(p,root/'raw',fetch)
            self.assertEqual(events(p,{'scope':'all'})['total'],1)
            def fail(url):raise OSError('offline')
            report=collect(p,root/'raw',fail);self.assertTrue(all(v['status']=='failed' for v in report.values()))
            self.assertEqual(events(p,{'scope':'all'})['total'],1)
            self.assertIsNone(detail(p,'unknown'))
            with closing(sqlite3.connect(p))as db:self.assertEqual(db.execute('PRAGMA quick_check').fetchone()[0],'ok')

    def test_ews_unknown_is_not_normal_and_history_excluded(self):
        self.assertIsNone(assess({})['level'])
        impact={'verified':True,'target_id':'fixture','evidence_ids':['e1'],'severity':.9}
        self.assertEqual(assess({},impact)['level'],'alert')
        self.assertIsNone(assess({'is_replay':1},impact)['level'])
        self.assertIsNone(assess({'expires_at':'2000-01-01T00:00:00Z'},impact)['level'])
        self.assertEqual([assess({},{**impact,'severity':v})['level']for v in(0,.2,.5,.8)],['normal','watch','caution','alert'])


if __name__=='__main__':unittest.main()
