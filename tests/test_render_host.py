import io
import json
import unittest
from unittest.mock import patch
from scripts import render_app as host


class RenderHostTests(unittest.TestCase):
    def call(self,path,method='GET',consent=True):
        status=[]
        raw=json.dumps({'consent':consent}).encode()
        env={'PATH_INFO':path,'REQUEST_METHOD':method,
             'CONTENT_TYPE':'application/json','CONTENT_LENGTH':str(len(raw)),'wsgi.input':io.BytesIO(raw)}
        host.app(env,lambda value,headers:status.append(value))
        return int(status[0][:3])

    def test_public_boundary(self):
        for path in ('/.env','/../render.yaml','/api/workspace/research/items','/runtime/kotra.sqlite'):
            self.assertEqual(self.call(path),404)
        self.assertEqual(self.call('/api/admin/intake/commit','POST'),404)

    @patch('scripts.render_app.analyze',return_value={})
    def test_public_generation_limits(self,analyze):
        from collections import deque
        path='/api/workspace/gemini'
        with patch.object(host,'hits',deque()), patch.object(host.time,'monotonic',return_value=0) as clock:
            self.assertEqual(self.call(path,'POST',False),400)
            analyze.assert_not_called()
            for i in range(100):
                clock.return_value=(i//6)*60
                self.assertEqual(self.call(path,'POST'),200)
                if i==5:
                    self.assertEqual(self.call(path,'POST'),429)
            self.assertEqual(self.call(path,'POST'),429)
            self.assertEqual(analyze.call_count,100)
            clock.return_value=86400
            self.assertEqual(self.call(path,'POST'),200)
