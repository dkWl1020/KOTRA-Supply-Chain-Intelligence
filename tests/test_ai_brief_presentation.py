import shutil
import subprocess
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


class AiBriefPresentationTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'Node required')
    def test_brief_sections_citations_long_text_and_escaping(self):
        script=(ROOT/'web/workspace-risk.js').read_text(encoding='utf8')
        script+=r"""
const assert=require('assert');function esc(s){return String(s??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;');}
function link(url,name){return '<a href="'+url+'">'+esc(name)+'</a>';}
function ivCites(rows){return rows.map(s=>link(s.url,s.title)).join('');}
const IV_STATUS={historical:'과거 사례'};
const s={id:'S',url:'https://official.test/source',title:'Official'};
const a={temporal_state:'historical',paths:[{company_id:'CO-X',company_name:'X',hops:0}],sources:[s],facts:[{id:'F',text:'Original fact',sources:[s]}],actions:[{id:'ACT-TRIDENT-PREPARE',text:'Full procedure',applicability:'Conditional only',sources:[s]}]};
const run={provider:'gemini',model:'test',result:{findings:[{claim_id:'F',interpretation:'<unsafe>'+('긴 해석 '.repeat(40)),evidence_ids:['S']}],priorities:[{action_id:'ACT-TRIDENT-PREPARE',reason:'조건부 대응',evidence_ids:['S']}],questions:[]}};
const html=riskAiMarkup(run,a);for(const heading of ['핵심 리스크','관련 기업','우선 대응'])assert(html.includes('<h3>'+heading+'</h3>'));
assert(html.indexOf('핵심 리스크')<html.indexOf('관련 기업'));assert(html.indexOf('관련 기업')<html.indexOf('우선 대응'));
assert(html.includes('https://official.test/source'));assert(html.includes('Full procedure'));assert(html.includes('Conditional only'));assert(html.includes('ai-long-text'));assert(html.includes('과거 사례'));assert(!html.includes('<unsafe>'));assert(html.includes('&lt;unsafe&gt;'));
function ivIssueSummary(){return '과거 로트 리콜';}const sections=riskAiReportSections(run,a);assert.deepEqual(sections.slice(0,3).map(s=>s.heading),['핵심 리스크','관련 기업','우선 대응']);assert(sections[0].text.length<100);assert(sections[3].text.includes(run.result.findings[0].interpretation));assert(sections[3].text.includes('https://official.test/source'));assert(!sections[2].text.includes('조건부 대응'));
const policy={...a,company_id:'CO-NVIDIA',paths:[]},catalog={entities:[{id:'CO-NVIDIA',name:'엔비디아'}]},before=JSON.stringify(policy);
const chosen=riskAiCompanies(policy,catalog);assert.equal(chosen[0].company_name,'엔비디아');assert.equal(chosen[0].basis,'selected_subject');assert.equal(chosen[0].context_label,'거래별 적용 검토');assert(!chosen[0].edges);assert(!chosen[0].hops);
const scoped=riskAiMarkup(run,policy,catalog);assert(scoped.includes('엔비디아'));assert(scoped.includes('거래별 적용 검토'));assert(!scoped.includes('기업 미지정'));
assert(riskAiReportSections(run,policy,catalog)[1].text.includes('엔비디아'));assert.equal(JSON.stringify(policy),before);
assert.deepEqual(riskAiCompanies({...policy,company_id:'CO-UNKNOWN'},catalog),[]);
assert.equal(riskAiCompanies({...a,company_id:'CO-X'},catalog)[0].company_name,'X');


"""
        run=subprocess.run(['node','-e',script],cwd=ROOT,capture_output=True,text=True,encoding='utf8')
        self.assertEqual(run.returncode,0,run.stdout+run.stderr)
