# Loopback backend for one trusted team behind a TLS proxy.
import os
import time
from collections import deque
from threading import Lock
from urllib.parse import urlsplit
from api import operations
from api.server import Handler, ThreadingHTTPServer

_lock = Lock()
_hits = {}


def limited(path):
    if path not in ('/api/session','/api/workspace/gemini'):
        return False
    with _lock:
        now = time.monotonic()
        hits = _hits.setdefault(path, deque())
        while hits and hits[0] <= now-60:
            hits.popleft()
        if len(hits) >= (12 if path=='/api/session' else 6):
            return True
        hits.append(now)
        return False


def permitted(method,path):
    if path in ('/api/session','/api/session/logout'):
        return True
    if method=='GET':
        return (not path.startswith('/api/') or operations.allowed('viewer',method,path)
                or path.startswith('/api/workspace/research/'))
    return path=='/api/workspace/gemini' or path.startswith('/api/workspace/research/')


class TeamHandler(Handler):
    timeout = 35

    def send_header(self,key,value):
        if key.lower()=='set-cookie':
            value+='; Secure'
        super().send_header(key,value)

    def handle_request(self,method):
        path=urlsplit(self.path).path
        origin=self.headers.get('Origin')
        if (self.headers.get('X-Forwarded-Proto')!='https'
                or origin and origin!=self.server.origin
                or not permitted(method,path)
                or self.headers.get('Transfer-Encoding')
                or len(self.headers.get_all('Content-Length',[]))>1):
            return self.send({'error':'Forbidden'},403)
        if method!='GET' and limited(path):
            return self.send({'error':'Retry in one minute'},429)
        if not operations.config():
            return self.send({'error':'Access policy required'},503)
        # Origin was checked against the external HTTPS origin above.
        if origin:
            del self.headers['Origin']
        super().handle_request(method)


if __name__=='__main__':
    origin=os.environ.get('KOTRA_TEAM_ORIGIN','')
    parsed=urlsplit(origin)
    if not parsed.hostname or origin!='https://'+parsed.hostname or not (operations.config() or {}).get('credentials'):
        raise SystemExit('Require HTTPS KOTRA_TEAM_ORIGIN and KOTRA_ACCESS_FILE')
    server=ThreadingHTTPServer(('127.0.0.1',8035),TeamHandler)
    server.origin=origin
    server.serve_forever()
