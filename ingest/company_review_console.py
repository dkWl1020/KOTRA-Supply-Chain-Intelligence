"""Loopback-only SEC/FRS review console. Human decisions remain explicit."""
import argparse
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import secrets
import sqlite3
from urllib.parse import parse_qs, urlsplit
from ingest import company_verification_workflow as workflow

HTML = Path(__file__).resolve().parent.parent / 'web' / 'company_review_console.html'

def _json(handler, payload, status=200):
    raw = json.dumps(payload, ensure_ascii=False).encode('utf-8')
    handler.send_response(status)
    handler.send_header('Content-Type','application/json; charset=utf-8')
    handler.send_header('Cache-Control','no-store')
    handler.send_header('X-Content-Type-Options','nosniff')
    handler.send_header('Content-Length',str(len(raw)))
    handler.end_headers()
    handler.wfile.write(raw)


def handler_factory(database, token):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            url = urlsplit(self.path)
            q = parse_qs(url.query)
            try:
                if url.path in ('/', '/review'):
                    raw=HTML.read_bytes()
                    self.send_response(200)
                    self.send_header('Content-Type','text/html; charset=utf-8')
                    self.send_header('Cache-Control','no-store')
                    self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
                    self.send_header('Content-Length',str(len(raw)))
                    self.end_headers(); self.wfile.write(raw)
                elif url.path == '/api/queue':
                    status=q.get('status',['pending'])[0]
                    limit=min(100,max(1,int(q.get('limit',['30'])[0])))
                    offset=max(0,int(q.get('offset',['0'])[0]))
                    data=workflow.queue(database,status,limit,offset)
                    query=q.get('q',[''])[0].strip().casefold()
                    if query:
                        # Search full candidate table, not just one paginated page.
                        with closing(workflow.connect(database,True)) as db:
                            clause='' if status=='all' else 'AND m.review_status=?'
                            args=[f'%{query}%',f'%{query}%']+([] if status=='all' else [status])
                            total=db.execute('''SELECT COUNT(*) FROM company_sec_match_review m
                                JOIN frs_organization_name_groups g ON g.group_id=m.group_id
                                JOIN company_sec_issuers i ON i.cik=m.cik
                                WHERE (LOWER(g.display_name) LIKE ? OR LOWER(i.official_name) LIKE ?) '''+clause,args).fetchone()[0]
                            pairs=db.execute('''SELECT m.group_id,m.cik FROM company_sec_match_review m
                                JOIN frs_organization_name_groups g ON g.group_id=m.group_id
                                JOIN company_sec_issuers i ON i.cik=m.cik
                                WHERE (LOWER(g.display_name) LIKE ? OR LOWER(i.official_name) LIKE ?) '''+clause+
                                ' ORDER BY g.display_name,m.cik LIMIT ? OFFSET ?',args+[limit,offset]).fetchall()
                        data={'total':total,'limit':limit,'offset':offset,'rows':[workflow.detail(database,*pair) for pair in pairs]}
                    _json(self,data)
                elif url.path == '/api/detail':
                    _json(self,workflow.detail(database,q.get('group_id',[''])[0],q.get('cik',[''])[0]))
                elif url.path == '/api/audit':
                    _json(self,workflow.audit(database))
                elif url.path == '/review.js':
                    self._asset('web/company_review_console.js','application/javascript; charset=utf-8')
                elif url.path == '/review.css':
                    self._asset('web/company_review_console.css','text/css; charset=utf-8')
                else: _json(self,{'error':'Not found'},404)
            except (ValueError,sqlite3.Error) as exc: _json(self,{'error':str(exc)},400)
        def _asset(self, relative, mime):
            raw=(HTML.parent.parent / relative).read_bytes()
            self.send_response(200); self.send_header('Content-Type',mime)
            self.send_header('Cache-Control','no-store');self.send_header('Content-Length',str(len(raw)))
            self.end_headers();self.wfile.write(raw)
        def do_POST(self):
            if urlsplit(self.path).path != '/api/decision':
                return _json(self,{'error':'Not found'},404)
            # Local-only, session token, origin check, bounded body, optimistic locking.
            origin=self.headers.get('Origin','')
            host=self.headers.get('Host','')
            if origin != 'http://'+host or self.headers.get('X-Review-Token') != token:
                return _json(self,{'error':'Forbidden'},403)
            try:
                size=int(self.headers.get('Content-Length','0'))
                if not 0<size<=8192: raise ValueError('Invalid body size')
                payload=json.loads(self.rfile.read(size))
                allowed={'group_id','cik','status','reviewer','reason','expected_status'}
                if not isinstance(payload,dict) or set(payload)-allowed: raise ValueError('Invalid decision payload')
                result=workflow.decide(database,**payload)
                _json(self,result)
            except (ValueError,TypeError,sqlite3.Error) as exc: _json(self,{'error':str(exc)},400)
        def log_message(self, fmt, *args):
            return
    return Handler


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--database',default=str(workflow.DEFAULT_DB))
    p.add_argument('--port',type=int,default=8770)
    args=p.parse_args()
    workflow.init(args.database)
    token=secrets.token_urlsafe(32)
    # Token supplied only through local console, not embedded in a public HTML page.
    print('Local review console: http://127.0.0.1:'+str(args.port)+'/review',flush=True)
    print('Review token (paste into console settings): '+token,flush=True)
    with ThreadingHTTPServer(('127.0.0.1',args.port),handler_factory(args.database,token)) as server:
        server.serve_forever()

if __name__=='__main__': main()
