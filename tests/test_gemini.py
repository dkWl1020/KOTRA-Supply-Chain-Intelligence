import json
import unittest
from unittest.mock import patch
from api import gemini


class GeminiTests(unittest.TestCase):
    def setUp(self):
        self.data = {'issue_id': 'ISS-BOEING-IAM-2024', 'consent': True, 'note': 'private-fixture'}

    def response(self, n):
        reply = {k: {'fact': n, 'text': 'fixture'} for k in ('conclusion', 'scenario', 'followup')}
        return {'candidates': [{'content': {'parts': [{'text': json.dumps(reply)}]}}]}

    @patch('api.gemini.generate')
    def test_missing_consent_or_key_stays_local(self, send):
        with patch.dict('os.environ', GEMINI_API_KEY=''):
            with self.assertRaises(ValueError):
                gemini.analyze(self.data)
        with patch.dict('os.environ', GEMINI_API_KEY='fixture'):
            with self.assertRaises(ValueError):
                gemini.analyze(dict(self.data, consent=False))
        send.assert_not_called()

    @patch.dict('os.environ', GEMINI_API_KEY='fixture')
    @patch('api.gemini.generate')
    def test_public_facts_only(self, send):
        send.return_value = self.response(0)
        result = gemini.analyze(self.data)
        request = json.dumps(send.call_args.args[0])
        self.assertNotIn('private-fixture', request)
        self.assertIn('historical', request)
        self.assertEqual(len(result['sections']), 3)
        self.assertEqual(result['sections'][0]['sources'][0]['status'], 'verified')

    @patch.dict('os.environ', GEMINI_API_KEY='fixture')
    @patch('api.gemini.generate')
    def test_unknown_citation_rejected(self, send):
        send.return_value = self.response(-1)
        with self.assertRaises(ValueError):
            gemini.analyze(self.data)

    @patch.dict('os.environ', GEMINI_API_KEY='fixture')
    @patch('api.gemini.generate')
    def test_summary_snapshot(self, send):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from api import research
        send.return_value = self.response(0)
        data = dict(self.data, language='en', mode='report',
                    issue_ids=[self.data['issue_id'],'ISS-FAA-7379-2024'])
        result = gemini.analyze(data)
        self.assertEqual(result['sections'][0]['heading'],'Conclusion')
        self.assertNotIn('private-fixture',str(send.call_args))
        with TemporaryDirectory() as folder:
            path=Path(folder)/'test.sqlite'
            with self.assertRaises(ValueError):
                research.save(path,None,None,dict(kind='ai',entity_id='fake'))
            item=research.save(path,None,None,dict(kind='ai',entity_id=result['token']))
            report=research.create_report(path,dict(item_ids=[item['id']]))
            doc=research.read(path,report_id=report['id'])['document']
            self.assertIn('AI inference',doc['sections'][0]['text'])
            self.assertTrue(doc['citations'])
            from api.document_export import export
            from zipfile import ZipFile
            from io import BytesIO
            self.assertIn(b'AI inference',export(doc,'html')[0])
            with ZipFile(BytesIO(export(doc,'docx')[0])) as archive:
                self.assertIn(b'AI inference',archive.read('word/document.xml'))

    def test_team_scope(self):
        from scripts.serve_team import permitted
        from api.operations import allowed
        self.assertFalse(permitted('POST','/api/admin/intake/commit'))
        self.assertFalse(allowed('viewer','POST','/api/workspace/gemini'))
        self.assertTrue(allowed('analyst','POST','/api/workspace/gemini'))
        with self.assertRaises(ValueError):
            gemini.analyze(dict(self.data,mode='company',subject='unlinked'))

    def test_team_http_boundaries(self):
        from scripts.serve_team import TeamHandler, ThreadingHTTPServer
        from threading import Thread
        from http.client import HTTPConnection
        import hashlib
        token='x'*48
        policy={'credentials':[dict(role='viewer',sha256=hashlib.sha256(token.encode()).hexdigest())]}
        with patch('api.operations.config',return_value=policy), patch('api.operations.audit'), patch.dict('api.operations.SESSIONS',clear=True), patch.dict('scripts.serve_team._hits',clear=True):
            with ThreadingHTTPServer(('127.0.0.1',0),TeamHandler) as server:
                server.origin='https://test.invalid'
                Thread(target=server.serve_forever,daemon=True).start()
                self.addCleanup(server.shutdown)
                def request(path,method='GET',**headers):
                    conn=HTTPConnection(*server.server_address,timeout=4)
                    conn.request(method,path,json.dumps(dict(token=token)) if method=='POST' else None,
                                 {'Content-Type':'application/json','X-Forwarded-Proto':'https',**headers})
                    resp=conn.getresponse()
                    resp.read()
                    conn.close()
                    return resp
                self.assertEqual(request('/api/workspace/research/items').status,401)
                self.assertEqual(request('/api/session','POST',Origin='https://bad.invalid').status,403)
                login=request('/api/session','POST',Origin=server.origin)
                self.assertEqual(login.status,200)
                cookie=login.getheader('Set-Cookie')
                self.assertIn('; Secure',cookie)
                self.assertEqual(request('/api/workspace/gemini','POST',Cookie=cookie.split(';')[0]).status,403)
                server.shutdown()
