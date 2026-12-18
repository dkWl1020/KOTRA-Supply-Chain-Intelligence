import io
import json
import unittest
from unittest.mock import patch
from scripts import render_app as host


class RenderHostTests(unittest.TestCase):
    def call(self,path,method='GET',auth=''):
        status=[]
        raw=json.dumps({'consent':True}).encode()
        env={'PATH_INFO':path,'REQUEST_METHOD':method,'HTTP_AUTHORIZATION':auth,
             'CONTENT_TYPE':'application/json','CONTENT_LENGTH':str(len(raw)),'wsgi.input':io.BytesIO(raw)}
        host.app(env,lambda value,headers:status.append(value))
        return int(status[0][:3])

    def test_public_boundary(self):
        for path in ('/.env','/../render.yaml','/api/workspace/research/items','/runtime/kotra.sqlite'):
            self.assertEqual(self.call(path),404)
        self.assertEqual(self.call('/api/admin/intake/commit','POST'),404)

    @patch.dict('os.environ',KOTRA_AI_ACCESS='x'*32)
    @patch('scripts.render_app.analyze',return_value={})
    def test_only_authorized_generation(self,analyze):
        path='/api/workspace/gemini'
        self.assertEqual(self.call(path,'POST'),403)
        analyze.assert_not_called()
        self.assertEqual(self.call(path,'POST','Bearer '+'x'*32),200)
        analyze.assert_called_once_with({'consent':True})
