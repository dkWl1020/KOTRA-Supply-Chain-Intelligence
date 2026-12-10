"""Current regional evidence must not become fabricated incidents or supply delivery."""
import json
import shutil
import subprocess
import unittest
from pathlib import Path
from api import investigation,risk_analysis

ROOT=Path(__file__).resolve().parents[1]

class RegionalCurrentExpansionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows={i['id']:i for i in investigation.load(as_of='2026-12-09')['issues'] if any(s['id'].startswith('P44-') for s in i['articles'])}

    def test_current_dossiers_have_scoped_sources_and_actions(self):
        self.assertEqual(len(self.rows),9)
        self.assertEqual({r for i in self.rows.values() for r in i['region_ids']},{'US-CA-NORTH','US-WA','US-OR','US-ID','US-WY','US-MT','US-AK'})
        for i in self.rows.values():
            with self.subTest(issue=i['id']):
                self.assertEqual(i['scope_type'],'regional_official_context')
                self.assertEqual(i['status'],'monitoring')
                self.assertFalse(i['calendar'])
                self.assertGreaterEqual(len({s['url'] for s in i['articles']}),2)
                result=risk_analysis.assess_issue(i,{'entities':[],'products':[],'relationships':[]})
                self.assertFalse(result['alert_eligible'])
                self.assertIsNone(result['risk_level'])
                self.assertEqual(len(result['actions']),3)
                self.assertTrue(all(a['applicability'] and a['verification_url'] in {s['url'] for s in a['sources']} for a in result['actions']))

    def test_observation_vintage_and_project_maturity(self):
        drought=self.rows['ISS-ID-OR-WATER-2026']
        self.assertTrue(any('일부 개선' in f['text'] for f in drought['facts']))
        self.assertFalse(drought['company_ids'])
        lonza=self.rows['ISS-LONZA-BEND-2026']
        self.assertFalse(lonza['product_ids'])
        self.assertIn('2029',lonza['facts'][0]['text'])
        self.assertIn('분무건조',lonza['facts'][0]['text'])
        self.assertIn('심사 중',self.rows['ISS-BRIDGER-PIPELINE-EIS']['scope_note'])
        self.assertIn('2024',self.rows['ISS-AK-COOK-GAS']['scope_note'])
        self.assertFalse(self.rows['ISS-AK-COOK-GAS']['documented_historical_impacts'])

    def test_pipeline_identity_and_actual_engineering_contract(self):
        ref=json.loads((ROOT/'data/supply_chain_reference.json').read_text(encoding='utf8'))
        nodes={n['id']:n for n in ref['entities']};edges={e['id']:e for e in ref['relationships']}
        self.assertNotEqual(nodes['CO-BRIDGER']['name_en'],nodes['CO-BRIDGERPIPELINE']['name_en'])
        self.assertEqual(self.rows['ISS-BRIDGER-PIPELINE-EIS']['company_ids'],['CO-BRIDGERPIPELINE'])
        self.assertFalse(any('CO-BRIDGERPIPELINE' in (e['from'],e['to']) for e in edges.values()))
        engineering=edges['SC44-FLUOR-XENERGY']
        self.assertEqual((engineering['from'],engineering['to'],engineering['type']),('CO-FLUOR','CO-XENERGY','service_supply'))
        self.assertEqual(engineering['realization'],'contracted')
        self.assertEqual(len(engineering['source_ids']),2)
        for key in ('SC44-AMAZON-ENW','SC44-XENERGY-ENW'):
            self.assertEqual(edges[key]['type'],'development_agreement')
            self.assertEqual(edges[key]['realization'],'planned')

    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_dashboard_prioritizes_local_sources_and_labels_common(self):
        script=r"""
const fs=require('fs'),vm=require('vm'),assert=require('assert/strict');
vm.runInThisContext(fs.readFileSync('web/workspace-investigation-model.js','utf8'));
vm.runInThisContext(fs.readFileSync('web/workspace-risk.js','utf8'));
const d=JSON.parse(fs.readFileSync('data/issue_dossiers.json','utf8'));
const c={entities:[],relationships:[],facilities:[],products:[]},scSupplyTypes=new Set();
let filters=new URLSearchParams({region:'US-WA',industry:'IND-ICT'});
function query(){return filters;} function esc(x){return String(x??'');}
function ivUrl(id){return '/issues/'+id;} function link(url,text){return '<a href="'+url+'">'+text+'</a>';}
const html=riskWatchline({...d,catalog:c});
assert(html.indexOf('ISS-WA-CASCADE-ENGINEERING')<html.indexOf('ISS-BIS-REMOTE-ACCESS-2026'));
assert(html.includes('지역 원문'));assert(html.includes('전국 공통·타지역'));
filters=new URLSearchParams({region:'US-WY',industry:'IND-PHOTO'});
assert(!riskWatchline({...d,catalog:c}).includes('지역 원문'));
"""
        run=subprocess.run(['node','-e',script],cwd=ROOT,capture_output=True,text=True,encoding='utf8')
        self.assertEqual(run.returncode,0,run.stdout+run.stderr)
