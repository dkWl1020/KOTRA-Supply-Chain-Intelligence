import copy
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError, URLError
from api import risk_ai, risk_analysis, risk_briefings, risk_jobs, investigation


class GeminiRiskTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);self.root=Path(temp.name)
        (self.root/'schemas').mkdir()
        (self.root/'schemas/risk_ai_response.json').write_bytes((risk_ai.ROOT/'schemas/risk_ai_response.json').read_bytes())
        scope=patch.object(risk_ai,'ROOT',self.root);scope.start();self.addCleanup(scope.stop)
        env=patch.dict(os.environ,{'KOTRA_AI_PROVIDER':'gemini','GEMINI_API_KEY':'offline-test-key',
            'GEMINI_MODEL':'gemini-3.5-flash-lite','KOTRA_AI_DAILY_CALL_LIMIT':'10'})
        env.start();self.addCleanup(env.stop)
        risk_ai._day='';risk_ai._calls=0
        self.analysis=risk_analysis.assess_issue(investigation.detail('ISS-CHIPS-GUARDRAILS'),{'entities':[], 'relationships':[], 'products':[]},as_of='2026-12-08')

    def answer(self):
        f=self.analysis['facts'][0];a=self.analysis['actions'][0]
        return {'findings':[{'claim_id':f['id'],'interpretation':'공식 사실의 조건을 대조합니다.','evidence_ids':f['source_ids']}],
                'priorities':[{'action_id':a['id'],'reason':'적용 조건부터 검토합니다.','evidence_ids':a['source_ids']}],
                'questions':['거래의 적용 대상은 무엇인가요?']}

    def response(self,answer=None,finish='STOP'):
        return io.BytesIO(json.dumps({'candidates':[{'finishReason':finish,'content':{'parts':[
            {'text':'hidden thought','thought':True},{'text':json.dumps(answer or self.answer())}]}}],
            'usageMetadata':{'totalTokenCount':45,'secret_extra':'do-not-copy'}}).encode())

    def test_gemini_rest_request_and_validated_response(self):
        def opener(request,timeout):
            self.assertEqual(timeout,45)
            self.assertEqual(request.full_url,'https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent')
            self.assertNotIn('offline-test-key',request.full_url)
            self.assertEqual(request.get_header('X-goog-api-key'),'offline-test-key')
            body=json.loads(request.data)
            self.assertEqual(body['generationConfig']['responseMimeType'],'application/json')
            self.assertIn('responseJsonSchema',body['generationConfig']);self.assertNotIn('tools',body)
            self.assertNotIn('private-note',json.dumps(body))
            return self.response()
        self.analysis['private_note']='private-note'
        run=risk_ai.run(self.analysis,'적용 조건을 정리해 주세요.',opener)
        self.assertEqual(run['provider'],'gemini');self.assertEqual(run['review_state'],'needs_review')
        self.assertEqual(run['usage'],{'totalTokenCount':45});self.assertEqual(run['result'],self.answer())

    def test_missing_or_invalid_model_never_calls_network(self):
        with patch.dict(os.environ,{'GEMINI_MODEL':'../secret?key=x'}):
            self.assertFalse(risk_ai.capabilities()['configured'])
            with self.assertRaises(ValueError):risk_ai.run(self.analysis,'질문',lambda *a: self.fail('network'))

    def test_local_env_read_has_no_environment_mutation_or_key_disclosure(self):
        for name in risk_ai.SETTING_NAMES:os.environ.pop(name,None)
        (self.root/'.env').write_text('GEMINI_API_KEY="local-only-secret"\nUNRELATED_SECRET=ignored\n',encoding='utf8')
        config=risk_ai.capabilities()
        self.assertTrue(config['configured']);self.assertEqual(config['daily_call_limit'],10)
        self.assertNotIn('local-only-secret',json.dumps(config));self.assertNotIn('GEMINI_API_KEY',os.environ)

    def test_refusal_truncation_empty_and_wrong_citations_fail_closed(self):
        for response in [lambda:self.response(finish='MAX_TOKENS'),lambda:io.BytesIO(b'{"promptFeedback":{"blockReason":"SAFETY"}}'),lambda:io.BytesIO(b'{"candidates":[]}')]:
            with self.subTest(response=response),self.assertRaises(ValueError):risk_ai.run(self.analysis,'질문',lambda *a,**k:response())
        bad=self.answer();bad['findings'][0]['evidence_ids']=['invented']
        with self.assertRaises(ValueError):risk_ai.run(self.analysis,'질문',lambda *a,**k:self.response(bad))

    def test_errors_are_sanitized_and_do_not_retry(self):
        for code in (400,403,404,429,500):
            calls=[]
            def opener(request,timeout):
                calls.append(1);raise HTTPError(request.full_url,code,'key=offline-test-key',{},io.BytesIO(b'private-server-error'))
            with self.subTest(code=code),self.assertRaises(ValueError)as caught:risk_ai.run(self.analysis,'질문',opener)
            self.assertEqual(len(calls),1);self.assertNotIn('offline-test-key',str(caught.exception));self.assertNotIn('private-server-error',str(caught.exception))
        with self.assertRaisesRegex(ValueError,'네트워크'):risk_ai.run(self.analysis,'질문',lambda *a,**k:(_ for _ in ()).throw(URLError('offline-test-key')))

    def test_budget_and_changed_queued_configuration_block_calls(self):
        with patch.dict(os.environ,{'KOTRA_AI_DAILY_CALL_LIMIT':'1'}):
            risk_ai.run(self.analysis,'질문',lambda *a,**k:self.response())
            with self.assertRaisesRegex(ValueError,'상한'):risk_ai.run(self.analysis,'질문',lambda *a,**k:self.fail('network'))
        with self.assertRaisesRegex(ValueError,'설정이 변경'):risk_ai.run(self.analysis,'질문',expected_target=('gemini','different','old'))

    def test_publication_strict_hash_and_field_allowlist(self):
        run=risk_ai.run(self.analysis,'질문',lambda *a,**k:self.response());run['private_note']='private';run['question']='private-question'
        public=risk_briefings.public_run(run,self.analysis)
        self.assertNotIn('question',public);self.assertNotIn('private_note',public)
        path=self.root/'briefs.json';path.write_text(json.dumps({'schema_version':1,'briefings':{self.analysis['issue_id']:run}}))
        self.assertIn(self.analysis['issue_id'],risk_briefings.bundle({self.analysis['issue_id']:self.analysis},path))
        changed=copy.deepcopy(self.analysis);changed['input_sha256']='different'
        self.assertEqual(risk_briefings.bundle({changed['issue_id']:changed},path),{})
        run['result']['findings'][0]['claim_id']='invented'
        with self.assertRaises(ValueError):risk_briefings.public_run(run,self.analysis)

    def test_cache_separates_providers_models_and_prompt_versions(self):
        store=self.root/'jobs.sqlite';runner=lambda *a:{'engine':'mock_only'}
        one=risk_jobs.create(store,self.analysis,'같은 질문',False,runner)
        self.assertEqual(one['id'],risk_jobs.create(store,self.analysis,'같은 질문',False,runner)['id'])
        with patch.dict(os.environ,{'GEMINI_MODEL':'gemini-test-other'}):
            self.assertNotEqual(one['id'],risk_jobs.create(store,self.analysis,'같은 질문',False,runner)['id'])
        with patch.object(risk_ai,'PROMPT_VERSION','future-version'):
            self.assertNotEqual(one['id'],risk_jobs.create(store,self.analysis,'같은 질문',False,runner)['id'])

    def test_focused_layout_direction_spacing_and_complexity_limit(self):
        import shutil,subprocess
        if not shutil.which('node'):self.skipTest('Node required')
        root=investigation.ROOT
        script=(root/'web/workspace-network-visuals.js').read_text(encoding='utf8')+'\n'+(root/'web/workspace-investigation-model.js').read_text(encoding='utf8')+'\n'+(root/'web/workspace-risk-network.js').read_text(encoding='utf8')+r"""
const assert=require('node:assert/strict');const scSupplyTypes=new Set(['supply']);
const c={entities:[{id:'root'},...Array.from({length:18},(_,i)=>({id:'node'+String(i).padStart(2,'0')}))],relationships:[]};
c.entities.slice(1).forEach((n,i)=>c.relationships.push({id:'e'+i,from:i%2?'root':n.id,to:i%2?n.id:'root',type:'supply',evidence:[{url:'https://example.org'}]}));
const g=riskGraphData(c,{company_ids:['root']},2);assert.equal(g.nodes.length,9);assert(g.truncated);assert.equal(g.nodes.find(n=>n.id==='root').id,'root');
const layout=scFocusLayout(g);for(const e of g.edges){assert(layout.positions[e.from].x<layout.positions[e.to].x);}
for(const p of Object.values(layout.positions)){assert(Number.isFinite(p.x)&&Number.isFinite(p.y));assert(p.x>0&&p.x<layout.width);assert(p.y>0&&p.y<layout.height);}
const positions=Object.values(layout.positions);for(let i=0;i<positions.length;i++)for(let j=i+1;j<positions.length;j++)assert(Math.hypot(positions[i].x-positions[j].x,positions[i].y-positions[j].y)>65);
console.log('focus layout verified');
"""
        result=subprocess.run(['node','-e',script],capture_output=True,text=True,encoding='utf8')
        self.assertEqual(result.returncode,0,result.stderr)
