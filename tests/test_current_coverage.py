"""Current common guidance is available without fabricating 91 regional incidents."""
import csv
import json
import shutil
import subprocess
import unittest
from pathlib import Path
from api import investigation, risk_analysis

ROOT = Path(__file__).resolve().parents[1]


class CurrentCoverageTests(unittest.TestCase):
    def test_uranium_issuer_is_not_umatilla_electric(self):
        reference = json.loads((ROOT/'data/supply_chain_reference.json').read_text(encoding='utf8'))
        companies = {n['id']:n for n in reference['entities']}
        self.assertIn('Uranium Energy', companies['CO-URANIUMENERGY']['name_en'])
        self.assertNotEqual(companies['CO-URANIUMENERGY']['official_url'], companies['CO-UEC']['official_url'])
        issue = next(i for i in investigation.load()['issues'] if i['id']=='ISS-UEC-WY-CAPACITY')
        self.assertEqual(issue['company_ids'], ['CO-URANIUMENERGY'])
        self.assertFalse(any('CO-URANIUMENERGY' in (e['from'],e['to']) for e in reference['relationships']))

    def test_new_sources_and_conditional_actions(self):
        issues = investigation.load(as_of='2026-12-09')['issues']
        new = [i for i in issues if any(s['id'].startswith('P43-') for s in i['articles'])]
        self.assertEqual(len(new), 9)
        for issue in new:
            self.assertEqual(issue['status'], 'monitoring')
            self.assertGreaterEqual(len({s['url'] for s in issue['articles']}), 2)
            self.assertFalse(issue['calendar'])
            self.assertEqual(len(issue['actions']), 3)
            result = risk_analysis.assess_issue(issue, {'entities':[], 'relationships':[], 'products':[]})
            self.assertFalse(result['alert_eligible'])
            self.assertIsNone(result['risk_level'])
            self.assertTrue(all(a['applicability'] and a['verification_url'] in {s['url'] for s in a['sources']}
                                for a in result['actions']))
        lookup = {i['id']:i for i in new}
        self.assertIn('제안', lookup['ISS-MINING-SILICA-STATUS']['facts'][1]['text'])
        self.assertIn('무기한 유예', lookup['ISS-MINING-SILICA-STATUS']['facts'][0]['text'])
        self.assertEqual(lookup['ISS-WILLOW-PROJECT']['company_ids'], ['CO-CONOCO'])
        self.assertFalse(lookup['ISS-OPTICAL-EXPORT']['company_ids'])

    @unittest.skipUnless(shutil.which('node'), 'Node required')
    def test_all_regions_industries_and_historical_separation(self):
        script = r"""
const fs=require('fs'),vm=require('vm'),assert=require('assert/strict');
vm.runInThisContext(fs.readFileSync('web/workspace-investigation-model.js','utf8'));
const d=JSON.parse(fs.readFileSync('data/issue_dossiers.json','utf8'));
const c={entities:[],relationships:[],facilities:[],products:[]},scSupplyTypes=new Set();
const industries=fs.readFileSync('data/industries.csv','utf8').trim().split(/\r?\n/).slice(1).map(l=>l.split(',')[0]);
assert.equal(industries.length,13);let cells=0;
for(const region of ['US-CA-NORTH','US-WA','US-OR','US-ID','US-WY','US-MT','US-AK'])for(const industry of industries){
 const g=ivHomeGroups(d.issues,{region,industry},c);
 assert(g.local.length+g.common.length>0,region+' '+industry);
 assert(g.local.every(ivCurrent));assert(g.common.every(ivCurrent));assert(g.history.every(i=>!ivCurrent(i)));
 assert(g.local.every(i=>i.scope_type!=='national_policy_context'));
 assert(g.common.some(i=>i.id==='ISS-SUPPLIER-CYBER'));
 cells++;
}
assert.equal(cells,91);
assert(!ivHomeGroups(d.issues,{region:'US-WY',industry:'IND-PHOTO'},c).local.length);
assert(ivHomeGroups(d.issues,{region:'US-WY',industry:'IND-PHOTO'},c).common.some(i=>i.id==='ISS-OPTICAL-EXPORT'));
"""
        result = subprocess.run(['node', '-e', script], cwd=ROOT, capture_output=True,
                                text=True, encoding='utf8')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
