"""Personal context, evidence selection and report provenance contracts."""
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class InvestigationFlowTests(unittest.TestCase):
    def node(self, body):
        if not shutil.which('node'):
            self.skipTest('Node required for browser state contracts')
        setup = r"""
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const values=new Map();let failKey='';
const context={URL,URLSearchParams,structuredClone,console,
localStorage:{getItem:k=>values.get(k)??null,setItem:(k,v)=>{if(k===failKey)throw Error('quota');values.set(k,v);},removeItem:k=>values.delete(k)},
document:{getElementById:()=>null},
ivName:(c,id)=>c.entities.find(n=>n.id===id)?.name||id,
ivProductName:(c,id)=>c.products.find(n=>n.product_id===id)?.product_name||id,
ivPaths:()=>[{edges:[{id:'ISSUE-EDGE'}]}],
IV_STATUS:{monitoring:'검토'},ivIssueSummary:i=>i.summary||i.title,riskActionTitle:a=>a.text,RISK_ACTION_LABELS:{analyst_recommended:'조사 권고'},
RISK_TASK_STATES:{acting:'대응 중',done:'완료'},
esc:s=>String(s??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;'),
ivCites:()=>'<a href="https://official.test">원문</a>'};
vm.createContext(context);vm.runInContext(fs.readFileSync('web/workspace-case.js','utf8'),context);
const run=code=>vm.runInContext(code,context),read=code=>JSON.parse(JSON.stringify(run(code)));
"""
        result = subprocess.run(['node', '-e', setup + body], cwd=ROOT,
                                capture_output=True, text=True, encoding='utf8')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_issue_switch_keeps_question_drafts_but_clears_stale_scope(self):
        self.node(r"""
run("var first={...caseEmpty(),issue:'ISS-ONE',company:'CO-OLD',product:'PRD-OLD',question:'private question'};var second=caseSelectIssue(first,{id:'ISS-TWO',company_ids:['CO-NEW']},{});");
assert.equal(run('second.company'),'');assert.equal(run('second.product'),'');assert.equal(run('second.question'),'');
assert.equal(run("caseSelectIssue(second,{id:'ISS-ONE',company_ids:[]},{}).question"),'private question');
assert.equal(run('first.company'),'CO-OLD');
const url=run("caseUrl('/supply-chain?hops=2',first)");assert(!url.includes('private'));assert(url.includes('issue=ISS-ONE'));assert(url.includes('company=CO-OLD'));
""")

    def test_many_issue_visits_preserve_written_questions_without_empty_drafts(self):
        self.node(r"""
run("var many=caseEmpty();for(let i=0;i<80;i++)many=caseSelectIssue(many,{id:'ISS-CASE-'+i},{});");
assert.equal(run('Object.keys(many.drafts).length'),0);
run("var legacy={...caseEmpty(),drafts:Object.fromEntries(Array.from({length:30},(_,i)=>['ISS-OLD-'+i,'']))};legacy.drafts['ISS-WRITTEN']='preserve private question';legacy.aiDrafts['ISS-WRITTEN|CO-ONE|']='preserve AI question';legacy=caseValidateState(legacy);");
assert.equal(run('Object.keys(legacy.drafts).length'),1);
assert.equal(run("legacy.drafts['ISS-WRITTEN']"),'preserve private question');
assert.equal(run("legacy.aiDrafts['ISS-WRITTEN|CO-ONE|']"),'preserve AI question');
run("var written=caseEmpty();for(let i=0;i<80;i++)written.drafts['ISS-SAVED-'+i]='question '+i;written=caseValidateState(written);");
assert.equal(run('Object.keys(written.drafts).length'),80);
assert.throws(()=>run("caseValidateState({...caseEmpty(),drafts:{'bad<script>':''}})"));
""")

    def test_basket_deduplicates_and_preserves_prior_selection_on_failure(self):
        self.node(r"""
run("caseRemember('a'.repeat(32));caseRemember('a'.repeat(32));");assert.equal(run('caseBasket().ids.length'),1);
const prior=values.get('kotra-investigation-basket-v1');failKey='kotra-investigation-basket-v1';
assert.throws(()=>run("caseRemember('b'.repeat(32))"));assert.equal(values.get(failKey),prior);
failKey='';assert.throws(()=>run("caseRemember('not-a-record-id')"));
run("var full={ids:Array.from({length:50},(_,i)=>i.toString(16).padStart(32,'0')),excluded:[],contexts:{}};caseWrite(CASE_BASKET_KEY,full)");
assert.throws(()=>run("caseRemember('f'.repeat(32))"));assert.equal(run('caseBasket().ids.length'),50);
""")

    def test_backup_merge_preserves_current_context_and_existing_items(self):
        self.node(r"""
run("caseSetQuestion('current private question');caseRemember('a'.repeat(32));var plan=caseBackupMergePlan({investigation_context:{...caseEmpty(),question:'imported'},investigation_basket:{ids:['a'.repeat(32),'b'.repeat(32)],excluded:[],contexts:{}}})");
assert.equal(run('plan.state.question'),'current private question');assert.equal(run('plan.basket.ids.length'),2);
assert.equal(run('caseBasket().ids.length'),1);run('caseApplyBackup(plan)');assert.equal(run('caseBasket().ids.length'),2);
assert.throws(()=>run("caseValidateState({issue:'<script>'})"));assert.throws(()=>run("caseValidateState({question:'x'.repeat(1001)})"));
assert.throws(()=>run("caseValidateBasket({ids:['bad'],excluded:[]})"));
""")

    def test_partial_backup_write_rolls_back_only_its_context_change(self):
        self.node(r"""
run("caseSetQuestion('preserve original');var plan={state:{...caseEmpty(),question:'incoming'},basket:{ids:[],excluded:[],contexts:{}}}");
const prior=values.get('kotra-investigation-context-v1');failKey='kotra-investigation-basket-v1';
assert.throws(()=>run('caseApplyBackup(plan)'));assert.equal(values.get('kotra-investigation-context-v1'),prior);
""")

    def test_report_personal_actions_are_scoped_and_separated_from_official_evidence(self):
        self.node(r"""
run("var data={catalog:{entities:[{id:'CO-ONE',name:'One'}],products:[]},issues:[{id:'ISS-ONE',title:'Official issue',status:'monitoring',company_ids:['CO-ONE'],actions:[{id:'a1',text:'Official conditional guidance'}]}]};var records={one:{issue_id:'ISS-ONE',action_id:'a1',status:'acting',owner:'Desk',note:'personal memo'},other:{issue_id:'ISS-TWO',action_id:'a2',note:'unrelated secret'}};var sections=caseReportSections({...caseEmpty(),issue:'ISS-ONE',question:'My question'},[{kind:'sc_risk',entity_id:'ISS-ONE||',snapshot_json:JSON.stringify({issue_id:'ISS-ONE'})}],records,data,true)");
const sections=read('sections');assert.deepEqual(sections.slice(0,3).map(s=>s.heading),['핵심 리스크','관련 기업','우선 대응']);assert(sections.some(s=>s.heading.includes('개인')));
assert(sections.find(s=>s.heading.includes('개인')).text.includes('Official conditional guidance'));assert(sections.find(s=>s.heading.includes('개인')).text.includes('personal memo'));assert(!JSON.stringify(sections).includes('unrelated secret'));
assert.equal(run("caseReportSections(caseEmpty(),[],records,data,false).length"),3);
""")

    def test_product_and_issue_emphasis_use_existing_edge_ids(self):
        self.node(r"""
run("var c={relationships:[{id:'ONE',product_id:'PRD-ONE',from:'CO-A',to:'CO-B'},{id:'TWO',product_id:'PRD-TWO',from:'CO-B',to:'CO-C'}]}");
assert.equal(run("[...caseRelevantEdges(c,{product:'PRD-ONE'},null)].join()"),'ONE');
assert.equal(run("[...caseRelevantEdges(c,{product:''},{id:'ISS-ONE'})].join()"),'ISSUE-EDGE');
assert.equal(run("[...caseRelevantEdges(c,{company:'CO-C'},null)].join()"),'TWO');
""")

    def test_model_metadata_is_collapsed_and_has_no_fake_reviewer_status(self):
        self.node(r"""
delete context.RISK_TASK_STATES;vm.runInContext(fs.readFileSync('web/workspace-risk.js','utf8'),context);
const markup=run("riskAiMarkup({provider:'gemini',model:'gemini-test',result:{findings:[{claim_id:'f1',interpretation:'Bounded interpretation',evidence_ids:['s1']}],priorities:[{action_id:'a1',reason:'Conditional',evidence_ids:['s1']}],questions:[]},limitations:['담당자 검토 전']},{sources:[{id:'s1',url:'https://official.test'}],facts:[{id:'f1',text:'Official fact',sources:[]}],actions:[{id:'a1',text:'Conditional guidance',sources:[]}]})");
assert(markup.includes('<details class="risk-ai-details"><summary>분석 정보</summary>'));
assert(!markup.includes('담당자 검토 전'));assert(!markup.includes('risk-ai-details" open'));assert(markup.includes('https://official.test'));
""")
