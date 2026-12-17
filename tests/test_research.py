"""Checkpoint verification for the unfinished server research integration."""
import io
import json
import sqlite3
import tempfile
import unittest
import zipfile
from contextlib import closing
from pathlib import Path
from xml.etree import ElementTree
from unittest.mock import patch

from api import research
from api.document_export import export_html, export_docx


class ResearchTests(unittest.TestCase):
    def test_backups_survive_identical_timestamps(self):
        path = self.path.parent / 'rapid.sqlite'
        with patch.object(research, 'datetime') as clock:
            clock.now.return_value.strftime.return_value = '20261216T120000000000'
            for _ in range(3):
                with closing(research.connect(path)):
                    pass
        self.assertEqual(len(list(path.parent.glob('backups/rapid_*.sqlite'))), 2)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / 'research.sqlite'
        with closing(research.connect(self.path)) as db, db:
            db.execute('''INSERT INTO research_items(id,kind,entity_id,title,snapshot_json,source_urls_json,created_at)
                          VALUES(?,?,?,?,?,?,?)''', ('a'*32,'event','fixture','시험 사건','{"description":"시험 자료"}',
                           '["https://example.invalid/source"]','2026-11-30T00:00:00Z'))

    def test_product_snapshot_in_basket_and_report(self):
        snapshot = {'company_names': {'x': 'Fixture A', 'y': 'Fixture B'},
                    'relationships': [{'from': 'x', 'to': 'y', 'type': 'fixture',
                                       'type_name': '시험 관계', 'product': '시험 품목'}],
                    'scope_note': '시험 범위'}
        with closing(research.connect(self.path)) as db, db:
            db.execute("UPDATE research_items SET kind='sc_product', snapshot_json=?, note='시험 메모'",
                       (json.dumps(snapshot),))
        row = research.read(self.path)['rows'][0]
        self.assertNotIn('snapshot_json', row)
        self.assertIn('Fixture A → Fixture B', row['detail'])
        saved = research.create_report(self.path, {'title': '시험', 'item_ids': [row['id']]})
        doc = research.read(self.path, report_id=saved['id'])['document']
        for value in ('시험 관계', '시험 품목', '시험 범위', '시험 메모'):
            self.assertIn(value, doc['sections'][0]['text'])
        self.assertEqual(doc['citations'][0]['url'], 'https://example.invalid/source')

    def test_note_conflict_soft_delete_and_restore(self):
        item='a'*32
        research.edit_item(self.path,item,{'version':1,'note':'조사 메모','tags':'검토'})
        with self.assertRaises(research.Conflict):
            research.edit_item(self.path,item,{'version':1,'note':'오래된 편집'})
        research.edit_item(self.path,item,{'version':2,'deleted':1})
        self.assertEqual(research.read(self.path)['rows'][0]['deleted'],1)
        research.edit_item(self.path,item,{'version':3,'deleted':0})
        self.assertEqual(research.read(self.path)['rows'][0]['note'],'조사 메모')

    def test_report_revisions_preserve_snapshot(self):
        created=research.create_report(self.path,{'item_ids':['a'*32],'title':'기업 조사'})
        first=research.read(self.path,report_id=created['id'])
        fingerprint=first['document']['dataset_snapshot_sha256']
        research.edit_item(self.path,'a'*32,{'version':1,'note':'나중 메모'})
        self.assertNotIn('나중 메모',json.dumps(first['document'],ensure_ascii=False))
        research.edit_report(self.path,created['id'],{'version':1,'sections':[{'heading':'수정','text':'사용자 메모'}]})
        with self.assertRaises(research.Conflict):
            research.edit_report(self.path,created['id'],{'version':1,'sections':[]})
        current=research.read(self.path,report_id=created['id'])
        self.assertEqual(current['document']['dataset_snapshot_sha256'],fingerprint)
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM research_report_versions').fetchone()[0],2)

    def test_exports_escape_html_and_keep_valid_ooxml(self):
        created=research.create_report(self.path,{'item_ids':['a'*32],'title':'<script>시험</script>'})
        doc=research.read(self.path,report_id=created['id'])['document']
        self.assertNotIn(b'<script>',export_html(doc))
        with zipfile.ZipFile(io.BytesIO(export_docx(doc))) as z:
            for name in z.namelist():
                if name.endswith(('.xml','.rels')):
                    ElementTree.fromstring(z.read(name))
            text=z.read('word/document.xml').decode('utf8')
            self.assertIn('시험',text)
            self.assertIn('https://example.invalid/source',text)

    def test_read_does_not_create_database(self):
        missing=Path(self.tmp.name)/'missing.sqlite'
        self.assertEqual(research.read(missing),{'rows':[]})
        self.assertFalse(missing.exists())

    def test_chart_selection_keeps_evidence_and_rejects_invalid_index(self):
        created=research.create_report(self.path,{'item_ids':['a'*32],'title':'차트 선택'})
        doc=research.read(self.path,report_id=created['id'])['document']
        doc['charts']=[{'heading':'보존 차트','labels':['A'],'values':[1]}]
        with closing(sqlite3.connect(self.path))as db,db:
            db.execute('UPDATE research_reports SET document_json=? WHERE id=?',(json.dumps(doc),created['id']))
        with self.assertRaises(ValueError):research.edit_report(self.path,created['id'],{'version':1,'sections':doc['sections'],'chart_indices':[True]})
        research.edit_report(self.path,created['id'],{'version':1,'sections':doc['sections'],'chart_indices':[]})
        current=research.read(self.path,report_id=created['id'])['document']
        self.assertEqual(current['source_snapshots'],doc['source_snapshots'])
        self.assertEqual(current['charts'][0]['values'],[1])
        self.assertNotIn('보존 차트',export_html(current).decode('utf8'))

    def test_saved_network_retains_selected_date_and_whole_path(self):
        edge={'id':'edge','from':'A','to':'B','type':'supply','evidence':[{'url':'https://example.invalid/contract'}]}
        catalog={'entities':[{'id':'A','name':'공급사'},{'id':'B','name':'고객사'}],'facilities':[]}
        graph={'nodes':catalog['entities'],'edges':[edge],'as_of':'2024-01-02','hops':3,'direction':'downstream'}
        with patch('api.supply_chain_data.catalog',return_value=catalog),patch('api.supply_chain_data.network',return_value=graph)as network:
            title,snapshot,urls=research.snapshot_item('unused','unused','sc_network','A|3|downstream|supply|2024-01-02')
        network.assert_called_once_with('unused','A',3,'downstream',as_of='2024-01-02',relation='supply')
        self.assertEqual(snapshot['relationships'],[edge]);self.assertEqual(urls,['https://example.invalid/contract'])
        self.assertEqual(snapshot['company_names']['B'],'고객사')

    def test_comparison_snapshot_preserves_missing_and_embeds_chart(self):
        with self.assertRaises(ValueError):research.snapshot_item('unused','unused','comparison','00|establishments|2023|US-WA|US-WA|US-OR')
        payload={'rows':[{'year':2023,'region_id':r,'source_url':'https://example.invalid/cbp','establishments':v,
                         'matched_counties':1,'published_counties':2}for r,v in [('US-WA',None),('US-OR',5)]]}
        with patch('api.phase12_economy.series',return_value=payload):
            item=research.save(self.path,'unused','unused',{'kind':'comparison','entity_id':'00|establishments|2023|US-WA|US-OR'})
        created=research.create_report(self.path,{'item_ids':[item['id']],'title':'비교'})
        doc=research.read(self.path,report_id=created['id'])['document']
        self.assertEqual(doc['charts'][0]['values'],[None,5])
        self.assertEqual(doc['tables'][0]['rows'][0][1],'미확인')
        # A real 2:1 PNG keeps the fixture compatible with image-aspect validation.
        import struct,zlib
        def chunk(kind,data):return struct.pack('>I',len(data))+kind+data+struct.pack('>I',zlib.crc32(kind+data)&0xffffffff)
        png=b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',2,1,8,2,0,0,0))+chunk(b'IDAT',zlib.compress(b'\0'+b'\0'*6))+chunk(b'IEND',b'')
        with patch('api.document_export.chart_png',return_value=png):
            self.assertIn(b'data:image/png;base64',export_html(doc))
            with zipfile.ZipFile(io.BytesIO(export_docx(doc)))as z:
                self.assertEqual(z.read('word/media/chart1.png'),png)
                document=ElementTree.fromstring(z.read('word/document.xml'))
                extent=document.find('.//{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}extent')
                self.assertAlmostEqual(int(extent.attrib['cx'])/int(extent.attrib['cy']),2,places=5)
                for name in z.namelist():
                    if name.endswith(('.xml','.rels')):ElementTree.fromstring(z.read(name))


if __name__=='__main__':
    unittest.main()
