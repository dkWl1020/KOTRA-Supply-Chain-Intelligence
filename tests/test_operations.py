import hashlib
import io
import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from email.message import Message
from pathlib import Path
from unittest.mock import patch
from api.operations import backup,allowed,login,role,make_access_file
from api.server import Handler
import threading
from http.server import ThreadingHTTPServer
from urllib.request import Request,urlopen
from urllib.error import HTTPError


class OperationTests(unittest.TestCase):
    def test_live_http_login_cookie_roles_origin_and_payload_gate(self):
        with tempfile.TemporaryDirectory()as t:
            p=Path(t);make_access_file(p/'policy.json',p/'private.json');tokens=json.loads((p/'private.json').read_text())
            with patch.dict(os.environ,{'KOTRA_ACCESS_FILE':str(p/'policy.json')}),patch('api.server.ROOT',p):
                server=ThreadingHTTPServer(('127.0.0.1',0),Handler);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
                base='http://127.0.0.1:'+str(server.server_port)
                def request(path,body=None,headers=None):
                    return urlopen(Request(base+path,data=json.dumps(body).encode()if body is not None else None,headers={'Content-Type':'application/json',**(headers or{})}),timeout=5)
                try:
                    with self.assertRaises(HTTPError)as caught:request('/api/admin/intake')
                    self.assertEqual(caught.exception.code,401)
                    with request('/api/session',{'token':tokens['viewer']})as response:
                        cookie=response.headers['Set-Cookie'];self.assertIn('HttpOnly',cookie);self.assertEqual(json.load(response)['role'],'viewer')
                    with self.assertRaises(HTTPError)as caught:request('/api/admin/intake',headers={'Cookie':cookie})
                    self.assertEqual(caught.exception.code,403)
                    with request('/api/admin/intake',headers={'Authorization':'Bearer '+tokens['admin']})as response:self.assertEqual(json.load(response)['rows'],[])
                    with self.assertRaises(HTTPError)as caught:request('/api/session',{'token':tokens['viewer']},{'Origin':'https://invalid.example'})
                    self.assertEqual(caught.exception.code,403)
                    with request('/api/session/logout',{},headers={'Cookie':cookie})as response:self.assertIn('Max-Age=0',response.headers['Set-Cookie'])
                    with request('/api/session',headers={'Cookie':cookie})as response:self.assertIsNone(json.load(response)['role'])
                finally:server.shutdown();thread.join();server.server_close()

    def test_backup_restore_rehearsal_and_overwrite_refusal(self):
        with tempfile.TemporaryDirectory()as t:
            p=Path(t);source=p/'source.sqlite'
            with closing(sqlite3.connect(source))as db,db:db.execute('CREATE TABLE sample(v)');db.execute('INSERT INTO sample VALUES(42)')
            result=backup(source,p/'backup.sqlite');self.assertEqual(result['tables']['sample'],1)
            backup(p/'backup.sqlite',p/'restored.sqlite')
            with closing(sqlite3.connect(p/'restored.sqlite'))as db:self.assertEqual(db.execute('SELECT v FROM sample').fetchone()[0],42)
            with self.assertRaises(ValueError):backup(source,p/'backup.sqlite')

    def test_roles_and_explicit_sessions(self):
        with tempfile.TemporaryDirectory()as t:
            p=Path(t);make_access_file(p/'policy.json',p/'private.json');tokens=json.loads((p/'private.json').read_text())
            with patch.dict(os.environ,{'KOTRA_ACCESS_FILE':str(p/'policy.json')}):
                session,who=login(tokens['viewer']);self.assertEqual(who,'viewer')
                self.assertEqual(role({'Cookie':'kotra_session='+session}),'viewer')
                self.assertIsNone(role({'Authorization':'Bearer invalid'}))
                self.assertTrue(allowed('viewer','GET','/api/workspace/search'))
                self.assertFalse(allowed('viewer','GET','/api/workspace/research/items'))
                self.assertFalse(allowed('analyst','POST','/api/ingest/usgs'))
                self.assertFalse(allowed('editor','POST','/api/reports/x/review'))
                self.assertTrue(allowed('approver','POST','/api/reports/x/review'))

    def test_http_gate_precedes_private_store_access(self):
        with tempfile.TemporaryDirectory()as t:
            p=Path(t);token='x'*40;(p/'policy.json').write_text(json.dumps({'credentials':[{'role':'viewer','sha256':hashlib.sha256(token.encode()).hexdigest()}]}))
            h=Handler.__new__(Handler);h.path='/api/workspace/research/items';h.headers=Message();h.headers['Host']='127.0.0.1:8000';h.headers['Authorization']='Bearer '+token
            captured={};h.send=lambda body,status=200,**kw:captured.update(body=body,status=status)
            with patch.dict(os.environ,{'KOTRA_ACCESS_FILE':str(p/'policy.json')}):h.handle_request('GET')
            self.assertEqual(captured['status'],403)
            del h.headers['Authorization']
            with patch.dict(os.environ,{'KOTRA_ACCESS_FILE':str(p/'policy.json')}):h.handle_request('GET')
            self.assertEqual(captured['status'],401)


if __name__=='__main__':unittest.main()
