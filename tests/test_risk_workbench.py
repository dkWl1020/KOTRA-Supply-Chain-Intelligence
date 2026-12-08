import copy
import io
import json
import os
import shutil
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path
from http.server import ThreadingHTTPServer
from urllib.request import urlopen, Request
from urllib.error import HTTPError
from unittest.mock import patch

from api import investigation, risk_ai, risk_analysis, risk_jobs, research
from api.server import Handler


class RiskWorkbenchTests(unittest.TestCase):
    def setUp(self):
        env=patch.dict(os.environ,{'KOTRA_AI_PROVIDER':'openai'});env.start();self.addCleanup(env.stop)
        self.issue=investigation.detail('ISS-CHIPS-GUARDRAILS')
        self.data={'entities':[{'id':'CO-MICRON','name':'Micron'},{'id':'customer','name':'Customer'},{'id':'future','name':'Future'},{'id':'isolated','name':'Isolated'}],
                   'products':[{'product_id':'PRD-DRAM'},{'product_id':'other'}],
                   'relationships':[{'id':'edge','from':'CO-MICRON','to':'customer','type':'supply','product_id':'other','evidence':[{'id':'s','url':'https://example.org'}]},
                                    {'id':'future-edge','from':'CO-MICRON','to':'future','type':'supply','valid_from':'2099-01-01','evidence':[{'url':'https://example.org'}]}]}
        self.analysis=risk_analysis.assess_issue(self.issue,self.data,as_of='2026-12-07')

    def answer(self):
        fact=self.analysis['facts'][0];action=self.analysis['actions'][0]
        return {'findings':[{'claim_id':fact['id'],'interpretation':'원문의 대상 조건을 대조하는 조사 해석입니다.','evidence_ids':fact['source_ids']}],
                'priorities':[{'action_id':action['id'],'reason':'적용 대상 확인을 먼저 검토합니다.','evidence_ids':action['source_ids']}],
                'questions':['어떤 거래와 사업 역할이 해당하나요?']}

    def test_paths_are_context_not_causal_and_product_mismatch_excluded(self):
        paths={p['company_id']:p for p in self.analysis['paths']}
        self.assertNotIn('future',paths)
        self.assertFalse(paths['customer']['product_continuity_verified'])
        self.assertFalse(paths['customer']['facility_impact_verified'])
        self.assertIsNone(self.analysis['risk_level'])
        self.assertFalse(self.analysis['alert_eligible'])
        other=risk_analysis.assess_issue(self.issue,self.data,company='customer',product='other',as_of='2026-12-07')
        self.assertEqual(other['paths'],[])
        self.assertEqual(other['impact_status'],'outside_declared_product_scope')
        unrelated=risk_analysis.assess_issue(self.issue,self.data,company='isolated',as_of='2026-12-07')
        self.assertEqual(unrelated['impact_status'],'no_verified_path')

    def test_historical_never_becomes_current_alert_and_fingerprint_changes(self):
        issue=investigation.detail('ISS-BOEING-IAM-2024')
        a=risk_analysis.assess_issue(issue,self.data,as_of='2026-12-07')
        self.assertEqual(a['impact_status'],'historical_reference')
        self.assertIsNone(a['severity'])
        changed=copy.deepcopy(self.issue);changed['facts'][0]['text']+=' 원문 정정'
        b=risk_analysis.assess_issue(changed,self.data,as_of='2026-12-07')
        self.assertNotEqual(self.analysis['analysis_id'],b['analysis_id'])

    def test_all_official_actions_have_conditions_and_resolving_sources(self):
        data=investigation.load()
        self.assertGreaterEqual(len(data['issues']),8)
        for issue in data['issues']:
            for action in issue['actions']:
                self.assertIn(action['action_type'],risk_analysis.ACTION_TYPES)
                self.assertTrue(action['applicability'])
                self.assertTrue(action['sources'])
                if action['action_type'].startswith('official_'):
                    self.assertTrue(action['verification_url'].startswith('https://'))

    def test_ai_rejects_invented_ids_cross_citations_and_oversized_question(self):
        self.assertEqual(risk_ai.validate(self.answer(),self.analysis),self.answer())
        bad=self.answer();bad['findings'][0]['claim_id']='invented'
        with self.assertRaises(ValueError):risk_ai.validate(bad,self.analysis)
        bad=self.answer();bad['priorities'][0]['evidence_ids']=['unrelated-valid-looking-source']
        with self.assertRaises(ValueError):risk_ai.validate(bad,self.analysis)
        with self.assertRaises(ValueError):risk_ai.payload(self.analysis,'x'*2001)

    def test_key_missing_does_not_call_network_or_create_job_store(self):
        with patch.dict(os.environ,{'OPENAI_API_KEY':'','OPENAI_MODEL':'','KOTRA_AI_DAILY_CALL_LIMIT':'0'}), tempfile.TemporaryDirectory() as temp:
            opener=unittest.mock.Mock()
            with self.assertRaises(ValueError):risk_ai.run(self.analysis,'질문',opener)
            opener.assert_not_called()
            path=Path(temp)/'jobs.sqlite'
            with self.assertRaises(ValueError):risk_jobs.create(path,self.analysis,'질문')
            self.assertFalse(path.exists())

    def test_mock_provider_is_structured_private_notes_excluded_and_needs_review(self):
        captured={}
        def opener(request,timeout):
            captured.update(json.loads(request.data));self.assertEqual(timeout,45)
            return io.BytesIO(json.dumps({'choices':[{'message':{'content':json.dumps(self.answer())}}],'usage':{'total_tokens':42}}).encode())
        with patch.dict(os.environ,{'OPENAI_API_KEY':'offline-mock-only','OPENAI_MODEL':'offline-mock','KOTRA_AI_DAILY_CALL_LIMIT':'10'}):
            result=risk_ai.run(self.analysis,'공식 근거의 적용 조건은?',opener)
        self.assertEqual(result['review_state'],'needs_review')
        self.assertTrue(captured['response_format']['json_schema']['strict'])
        self.assertFalse(captured['store'])
        self.assertNotIn('notebook',captured['messages'][1]['content'])

    def test_jobs_cache_budget_and_failures_are_persisted(self):
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ,{'OPENAI_API_KEY':'offline-mock-only','OPENAI_MODEL':'offline-mock','KOTRA_AI_DAILY_CALL_LIMIT':'1'}):
            path=Path(temp)/'jobs.sqlite';runner=unittest.mock.Mock(return_value={'engine':'offline_test_only'})
            first=risk_jobs.create(path,self.analysis,'질문',False,runner)
            self.assertEqual(risk_jobs.get(path,first['id'])['status'],'completed')
            second=risk_jobs.create(path,self.analysis,'질문',False,runner)
            self.assertEqual(first['id'],second['id']);runner.assert_called_once()
            with self.assertRaises(ValueError):risk_jobs.create(path,self.analysis,'다른 질문',False,runner)
            self.assertTrue(list((Path(temp)/'backups').glob('*.sqlite')))

    def test_svg_edges_use_actual_curve_path_and_have_hover_and_keyboard_targets(self):
        if not shutil.which('node'):self.skipTest('Node required')
        root=investigation.ROOT
        script=(root/'web/workspace-network-visuals.js').read_text(encoding='utf8')+'\n'+(root/'web/workspace-risk-network.js').read_text(encoding='utf8')
        script+='''
const assert=require('assert');function esc(v){return String(v??'');}const scSupplyTypes=new Set(['supply']);function scName(c,id){return id;}function link(u,t){return '<a>'+t+'</a>';}function ivPaths(){return [{company_id:'a'},{company_id:'b'}];}
const c={entities:[{id:'a',name:'A',industries:['IND-SEMI']},{id:'b',name:'B',industries:['IND-SEMI']}],relationships:[{id:'ab',from:'a',to:'b',type:'supply',product:'chip',evidence:[{url:'https://example.org'}]}]};
const html=ivIssueGraph(c,{id:'ISS-test',title:'test',company_ids:['a']});assert(!html.includes('[object Object]'));assert(html.includes('d="M'));assert(html.includes('risk-edge-hit'));assert(html.includes('tabindex="0"'));assert(html.includes('data-risk-node="a"'));assert(html.includes('data-risk-edge="ab"'));console.log('OK');
'''
        result=subprocess.run(['node','-e',script],capture_output=True,text=True,encoding='utf8')
        self.assertEqual(result.returncode,0,result.stderr)

    def test_http_risk_routes_precede_supply_chain_fallback(self):
        with patch('api.risk_analysis.analyze',return_value=self.analysis), patch('api.server.operations.config',return_value=None), patch('api.server.operations.audit'):
            server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            try:
                base='http://127.0.0.1:'+str(server.server_port)
                with urlopen(base+'/api/supply-chain/risk?issue='+self.issue['id']) as response:
                    self.assertEqual(response.status,200)
                    self.assertEqual(json.load(response)['analysis_id'],self.analysis['analysis_id'])
                with urlopen(base+'/api/supply-chain/risk-capabilities') as response:
                    self.assertIn('configured',json.load(response))
                with urlopen(base+'/api/supply-chain/risk-briefing?issue='+self.issue['id']) as response:
                    self.assertEqual(response.status,200)
                    self.assertIn('briefing',json.load(response))
                request=Request(base+'/api/workspace/research/risk-analyses',data=b'{}',headers={'Content-Type':'application/json','Origin':'https://foreign.example'})
                with self.assertRaises(HTTPError) as caught:urlopen(request)
                self.assertEqual(caught.exception.code,403)
            finally:
                server.shutdown();server.server_close();thread.join()

    def test_restart_marks_incomplete_job_failed_without_retry(self):
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ,{'OPENAI_API_KEY':'offline-mock-only','OPENAI_MODEL':'offline-mock','KOTRA_AI_DAILY_CALL_LIMIT':'2'}):
            path=Path(temp)/'jobs.sqlite'
            with patch('api.risk_jobs._workers.submit'):
                job=risk_jobs.create(path,self.analysis,'질문')
            risk_jobs._recovered.discard(str(path.resolve()))
            recovered=risk_jobs.get(path,job['id'])
            self.assertEqual(recovered['status'],'failed')
            self.assertIn('재시작',recovered['error'])

    def test_source_refresh_retains_versions_and_stops_on_block(self):
        from scripts.refresh_risk_sources import refresh
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);(root/'data').mkdir()
            (root/'data/issue_dossiers.json').write_text(json.dumps({'sources':[{'id':'one','url':'https://official.example/one'},{'id':'two','url':'https://official.example/two'}]}))
            def open_first(request,timeout):return io.BytesIO(b'version one')
            first=refresh(root,['one'],opener=open_first)
            second=refresh(root,['one'],opener=lambda request,timeout:io.BytesIO(b'version two'))
            self.assertEqual(first['rows'][0]['status'],'first_snapshot_needs_review')
            self.assertEqual(second['rows'][0]['status'],'changed_needs_review')
            self.assertEqual(len(list((root/'runtime/risk_sources').glob('*.bin'))),2)
            self.assertFalse(second['rows'][0]['public_alert_created'])
            blocked=unittest.mock.Mock(side_effect=HTTPError('https://official.example/one',403,'blocked',{},None))
            result=refresh(root,opener=blocked)
            self.assertEqual(len(result['rows']),1);blocked.assert_called_once()

    def test_explicit_source_refresh_preserves_notes_and_old_report_snapshot(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'research.sqlite';identifier=self.issue['id']
            saved=research.save(path,None,None,{'kind':'sc_issue','entity_id':identifier})
            research.edit_item(path,saved['id'],{'version':1,'note':'내 비공개 메모','tags':'유지'})
            first=research.create_report(path,{'title':'이전 스냅샷','report_type':'desk_briefing','item_ids':[saved['id']]})
            old=research.read(path,report_id=first['id'])['document']
            title,snap,urls=research.snapshot_item(None,None,'sc_issue',identifier)
            snap['facts'][0]['text']='갱신된 공식 근거'
            with patch('api.research.snapshot_item',return_value=(title,snap,urls)):
                result=research.save(path,None,None,{'kind':'sc_issue','entity_id':identifier,'refresh_snapshot':True})
            self.assertTrue(result['refreshed'])
            item=research.read(path)['rows'][0]
            self.assertEqual(item['note'],'내 비공개 메모');self.assertEqual(item['tags'],'유지')
            second=research.create_report(path,{'title':'현재 스냅샷','report_type':'desk_briefing','item_ids':[saved['id']]})
            self.assertIn('갱신된 공식 근거',research.read(path,report_id=second['id'])['document']['sections'][0]['text'])
            self.assertEqual(research.read(path,report_id=first['id'])['document'],old)


if __name__=='__main__':unittest.main()
