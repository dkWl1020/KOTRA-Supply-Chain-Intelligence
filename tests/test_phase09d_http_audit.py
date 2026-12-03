import importlib.util
import json
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

spec = importlib.util.spec_from_file_location('phase09d_http_audit', Path(__file__).resolve().parents[1] / 'scripts' / 'phase09d_http_audit.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        body = json.dumps({'total': 3, 'items': [{'id': 'test'}]}).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    def log_message(self, *args):
        pass

class HTTPAuditTests(unittest.TestCase):
    def test_reject_nonlocal_or_https(self):
        for url in ('https://example.com', 'http://example.com', 'http://127.0.0.1:8000/other', 'http://user@127.0.0.1:8000'):
            with self.assertRaises(ValueError):
                module.audit(url)
    def test_local_get_only(self):
        server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            report = module.audit('http://127.0.0.1:%s' % server.server_port)
            self.assertEqual(len(report['results']), len(module.ENDPOINTS))
            self.assertEqual(report['summary']['ok'], len(module.ENDPOINTS))
            self.assertEqual(report['results'][0]['total'], 3)
        finally:
            server.shutdown()
            server.server_close()
            thread.join()

if __name__ == '__main__':
    unittest.main()
