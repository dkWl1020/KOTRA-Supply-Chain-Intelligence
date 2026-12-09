"""Short display copy must preserve response instructions and source boundaries."""
import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class EditorialPresentationTests(unittest.TestCase):
    def test_reviewed_company_summaries_are_noun_phrases(self):
        data = json.loads((ROOT/'data/supply_chain_reference.json').read_text(encoding='utf8'))
        overviews = [n['profile']['overview'] for n in data['entities'] if n.get('profile',{}).get('overview')]
        self.assertGreaterEqual(len(overviews), 50)
        for text in overviews:
            self.assertNotRegex(text, r'(한다|된다|있다|이다)\.')
            self.assertNotIn('공개 자료에는', text)
            self.assertNotIn('entity로', text)

    @unittest.skipUnless(shutil.which('node'), 'Node required for display contract')
    def test_response_heading_does_not_remove_procedure_or_applicability(self):
        script = (ROOT/'web/workspace-risk.js').read_text(encoding='utf8')
        assertions = r"""
const assert=require('assert');
function esc(s){return String(s??'').replaceAll('<','&lt;').replaceAll('>','&gt;');}
function ivStorage(){return {};}
function ivCites(){return 'official source';}
function source(){return 'official procedure';}
const data=JSON.parse(require('fs').readFileSync('data/issue_dossiers.json','utf8'));
for(const issue of data.issues)for(const action of issue.actions){
 assert(RISK_ACTION_TITLES[action.id],action.id);
 const markup=riskActionMarkup(action,{issue_id:issue.id});
 assert(markup.includes('<h4>'+esc(RISK_ACTION_TITLES[action.id])+'</h4>'));
 assert(markup.includes(esc(action.text)));assert(markup.includes(esc(action.applicability)));
 assert(markup.includes('실행 절차·적용 조건'));
 assert(!markup.includes('<details open'));
}
const fallback={id:'future',text:'<unsafe>'};assert.equal(riskActionTitle(fallback),'<unsafe>');
"""
        run=subprocess.run(['node','-e',script+assertions],cwd=ROOT,capture_output=True,text=True,encoding='utf8')
        self.assertEqual(run.returncode,0,run.stdout+run.stderr)
