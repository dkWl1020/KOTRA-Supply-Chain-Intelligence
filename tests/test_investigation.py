import copy
import json
import tempfile
import unittest
import shutil
import subprocess
from contextlib import closing
from pathlib import Path

from api import investigation, research, research_analysis


class InvestigationTests(unittest.TestCase):
    def test_browser_paths_dates_and_ics(self):
        if not shutil.which('node'):
            self.skipTest('Node is required for browser read-model tests')
        script = (investigation.ROOT / 'web/workspace-investigation-model.js').read_text(encoding='utf8')
        script += """
const assert=require('assert'),scSupplyTypes=new Set(['supply']);
const c={entities:['a','b','future','expired'].map(id=>({id})),facilities:[{related_company_id:'b',region_id:'US-CA-BAY9'}],products:[],relationships:[
{from:'a',to:'b',type:'supply',evidence:[{url:'https://official.example'}]},
{from:'a',to:'future',type:'supply',valid_from:'2099-01-01',evidence:[{}]},
{from:'a',to:'expired',type:'supply',valid_to:'2000-01-01',evidence:[{}]}]};
const issue={company_ids:['a'],product_ids:[],region_ids:[],status:'historical',assessment:{level:'alert'}};
assert.deepEqual(ivPaths(c,issue).map(p=>p.company_id),['a','b']);
assert.equal(ivIssueRisk(issue),null);assert(ivMatch(issue,{region:'US-CA-NORTH'},c));
assert(!ivMatch(issue,{risk:'normal'},c));assert(ivMatch(issue,{risk:'unknown'},c));
const ics=ivIcs([{id:'one',date:'2028-07-20',title:'가'.repeat(80)+',;\\n끝',sources:[{url:'https://official.example'}]}]);
assert(ics.includes('DTEND;VALUE=DATE:20280721'));assert(ics.includes('\\\\,\\\\;\\\\n'));assert(ics.split('\\r\\n').every(s=>Buffer.byteLength(s)<=75));
assert.throws(()=>ivIcs([{date:'2026-02-30'}]));console.log('OK');
"""
        result = subprocess.run(['node','-e',script], capture_output=True, text=True, encoding='utf8')
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_temporal_and_source_contract(self):
        data = investigation.load(as_of='2026-12-02')
        self.assertTrue({'ISS-BOEING-IAM-2024','ISS-FAA-7379-2024','ISS-MICRON-IDAHO-CAPACITY-ENERGY','ISS-CHIPS-GUARDRAILS','ISS-FDA-FOOD-TRACEABILITY'} <= {i['id'] for i in data['issues']})
        for issue in data['issues']:
            self.assertGreaterEqual(len(issue['articles']), 2)
            self.assertIsNone(issue['assessment']['level'])
            for fact in issue['facts']:
                self.assertEqual(fact['source_ids'], [s['id'] for s in fact['sources']])
        food = next(i for i in data['issues'] if i['kind'] == 'food')
        self.assertEqual(food['calendar'][0]['days'], 596)
        self.assertIn('집행', food['calendar'][0]['title'])
        self.assertIn('제안', food['facts'][1]['text'])
        historic = [i for i in data['issues'] if i['status'] == 'historical']
        self.assertTrue({'ISS-BOEING-IAM-2024','ISS-FAA-7379-2024','ISS-TRIDENT-RECALL-2021'} <= {i['id'] for i in historic})
        self.assertTrue(all('현재 경보에서 제외' in i['assessment']['reason'] for i in historic))
        self.assertTrue(all(i['documented_historical_impacts'][0]['sources'] for i in historic))

    def test_personal_backup_validation_and_safe_report_html(self):
        if not shutil.which('node'):
            self.skipTest('Node required')
        script = (investigation.ROOT / 'web/workspace-investigation-reports.js').read_text(encoding='utf8')
        script += """
const assert=require('assert');function esc(s){return String(s??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');}function safeUrl(s){return String(s).startsWith('https://')?s:'';}
const valid={format:'kotra-notebook-v1',notebook:{items:[],reports:[]},calendar_notes:{'2026-12':'private'},interests:[]};
assert(ivValidateBackup(valid));assert.throws(()=>ivValidateBackup({...valid,calendar_notes:{'__invalid':'bad'}}));
assert.throws(()=>ivValidateBackup({...valid,analysis:[{question:'bad',result:{sections:[{}]}}]}));
const html=ivReportHtml({title:'<script>alert(1)</script>',sections:[{heading:'A',text:'<img onerror=bad>'}],charts:[{kind:'flow',heading:'visible',labels:['<bad>'],values:[5]},{kind:'flow',heading:'hidden',hidden:true,labels:[],values:[]}],tables:[],citations:[],limitations:[]});
assert(!html.includes('<script>'));assert(html.includes('&lt;script&gt;'));assert(html.includes('<svg'));assert(!html.includes('<h2>hidden</h2>'));assert(html.includes('&lt;img onerror=bad&gt;'));
"""
        result = subprocess.run(['node','-e',script], capture_output=True, text=True, encoding='utf8')
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_invalid_claim_or_date_rejected(self):
        original = json.loads((investigation.ROOT / 'data/issue_dossiers.json').read_text(encoding='utf8'))
        for mutation in ('source', 'date', 'duplicate'):
            data = copy.deepcopy(original)
            if mutation == 'source':
                data['issues'][0]['facts'][0]['source_ids'] = ['invented']
            elif mutation == 'date':
                data['issues'][0]['timeline'][0]['date'] = '2026-02-30'
            else:
                data['issues'].append(copy.deepcopy(data['issues'][0]))
            with tempfile.TemporaryDirectory() as folder:
                root = Path(folder)
                (root / 'data').mkdir()
                (root / 'data/issue_dossiers.json').write_text(json.dumps(data), encoding='utf8')
                with self.assertRaises(ValueError):
                    investigation.load(root)

    def test_issue_snapshot_analysis_report_immutable(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'research.sqlite'
            identifier = 'ISS-BOEING-IAM-2024'
            title, snap, urls = research.snapshot_item(None, None, 'sc_issue', identifier)
            self.assertGreaterEqual(len(urls), 2)
            with closing(research.connect(path)) as db, db:
                db.execute('INSERT INTO research_items(id,kind,entity_id,title,snapshot_json,source_urls_json,created_at) VALUES(?,?,?,?,?,?,?)',
                           ('a'*32, 'sc_issue', identifier, title, json.dumps(snap), json.dumps(urls), '2026-12-02'))
            result = research_analysis.analyze(path, {'question':'사실과 원문', 'item_ids':['a'*32]})
            self.assertEqual(result['sections'][0]['facts'][0]['text'], snap['facts'][0]['text'])
            self.assertEqual(result['sections'][0]['facts'][0]['citations'], snap['facts'][0]['sources'])
            report = research.create_report(path, {'title':'테스트', 'report_type':'desk_briefing','item_ids':['a'*32]})
            saved = research.read(path, report_id=report['id'])
            self.assertIn(snap['facts'][0]['text'], saved['document']['sections'][0]['text'])
            timeline=next(t for t in saved['document']['tables'] if '시간 흐름' in t['heading'])
            self.assertEqual(timeline['rows'][0][0], '2024-11-04')
            self.assertGreaterEqual(len(saved['document']['citations']), 2)


if __name__ == '__main__':
    unittest.main()
