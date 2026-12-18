# Public snapshot + one authenticated inference endpoint. No notebook API.
import hmac
import json
import mimetypes
import os
import time
from collections import deque
from pathlib import Path
from threading import Lock
from api.gemini import analyze

ROOT = Path(__file__).resolve().parents[1]/'runtime/render-site'
hits = deque()
lock = Lock()


def app(env, start):
    def reply(status, body=b'{}', mime='application/json'):
        start(status, [('Content-Type',mime), ('Content-Length',str(len(body))),
                       ('Cache-Control','no-store'), ('X-Content-Type-Options','nosniff'),
                       ('Content-Security-Policy',"default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: https://*.tile.openstreetmap.org; frame-src 'self' blob:; frame-ancestors 'none'; object-src 'none'; base-uri 'self'")])
        return [body]

    path = env['PATH_INFO']
    if env['REQUEST_METHOD'] in ('GET','HEAD'):
        if path == '/healthz':
            return reply('200 OK' if (ROOT/'index.html').is_file() else '503 Unavailable')
        file = (ROOT/('index.html' if path=='/' else path.lstrip('/'))).resolve()
        if not file.is_relative_to(ROOT) or not file.is_file() or file.suffix not in {'.html','.js','.json','.png','.css','.svg'}:
            return reply('404 Not Found')
        return reply('200 OK',file.read_bytes(),mimetypes.guess_type(file.name)[0] or 'application/octet-stream')
    if path != '/api/workspace/gemini' or env['REQUEST_METHOD'] != 'POST':
        return reply('404 Not Found')
    secret = os.getenv('KOTRA_AI_ACCESS','')
    auth = env.get('HTTP_AUTHORIZATION','')
    if len(secret)<24 or not hmac.compare_digest(auth.encode(),('Bearer '+secret).encode()):
        return reply('403 Forbidden')
    if env.get('CONTENT_TYPE')!='application/json':
        return reply('415 Unsupported Media Type')
    length = env.get('CONTENT_LENGTH','')
    if not length.isdecimal() or len(length)>5 or not 0<int(length)<=8192:
        return reply('413 Payload Too Large')
    with lock:
        now=time.monotonic()
        while hits and now-hits[0]>=60:
            hits.popleft()
        if len(hits)>=6:
            return reply('429 Too Many Requests')
        hits.append(now)
    try:
        data=json.loads(env['wsgi.input'].read(int(length)))
        if not isinstance(data,dict):
            return reply('400 Bad Request')
        return reply('200 OK',json.dumps(analyze(data)).encode())
    except (ValueError,RecursionError):
        return reply('422 Unprocessable Entity')
