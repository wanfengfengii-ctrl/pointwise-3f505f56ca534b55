import json
import unittest
from contextlib import ExitStack
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock

from display.http import serve_display
from protocol import BusinessError, request_json, running
from shift.runtime import initialize, serve_console


class LossRelay(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        return

    def _forward(self):
        body = self.rfile.read(int(self.headers.get('Content-Length', '0')))
        with self.server.loss_lock:
            mode = self.server.losses.pop(self.path, None)
        if mode == 'before':
            self.close_connection = True
            return
        upstream = HTTPConnection('127.0.0.1', self.server.panel_port, timeout=5)
        try:
            upstream.request(self.command, self.path, body=body if self.command == 'POST' else None,
                             headers={'Content-Type': 'application/json'})
            incoming = upstream.getresponse()
            payload = incoming.read()
            status = incoming.status
        finally:
            upstream.close()
        if mode == 'after' and status == 200:
            self.close_connection = True
            return
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    do_GET = _forward
    do_POST = _forward


class Lab(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory(prefix='qingli-tests-')
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.services = ExitStack()
        self.addCleanup(self.services.close)
        self.house, self.panel = initialize(self.root)
        self.reopen()

    def reopen(self):
        self.services.close()
        panel_server = serve_display(self.panel)
        self.panel_url = self.services.enter_context(running(panel_server))
        self.relay = ThreadingHTTPServer(('127.0.0.1', 0), LossRelay)
        self.relay.panel_port = panel_server.server_port
        self.relay.losses = {}
        self.relay.loss_lock = Lock()
        self.relay_url = self.services.enter_context(running(self.relay))
        self.console = self.services.enter_context(running(serve_console(self.house, self.relay_url)))

    def drop(self, path, mode='after'):
        with self.relay.loss_lock:
            self.relay.losses[path] = mode

    def post(self, path, **data):
        return request_json(self.console, 'POST', path, data=data)

    def get(self, path, **query):
        return request_json(self.console, 'GET', path, query=query)

    def expect_error(self, code, status, call, *args, **kwargs):
        with self.assertRaises(BusinessError) as raised:
            call(*args, **kwargs)
        self.assertEqual((raised.exception.code, raised.exception.status), (code, status))
        return raised.exception

    def preview(self, body, profile='compact', sign='A'):
        return self.post('/preview', sign_id=sign, profile_id=profile, body=body)

    def proof(self, sign, body, source='notice', profile='compact'):
        return self.post('/freeze', sign_id=sign, profile_id=profile, body=body,
                         source_id=source, source_note='馆务登记')

    def seed_proof(self, sign):
        return self.post('/freeze', **self.get('/draft', sign_id=sign))

    def issue(self, request, proof):
        return self.post('/issue', request_id=request, sign_id=proof['sign_id'], revision_id=proof['revision_id'])

    def prepare(self, request):
        return self.post('/prepare-step', request_id=request)['delivery']

    def submit(self, delivery, *, through_relay=False):
        base = self.relay_url if through_relay else self.panel_url
        return request_json(base, 'POST', '/step', data=delivery)

    def lookup(self, request):
        return self.get('/lookup', request_id=request)

    def evidence(self, request):
        return request_json(self.panel_url, 'GET', '/evidence', query={'request_id': request})

    def screen(self, sign='A', screen='hall'):
        return request_json(self.panel_url, 'GET', '/screen', query={'sign_id': sign, 'screen_id': screen})

    def text(self, sign='A'):
        return [slot['text'] for slot in self.screen(sign)['slots']]

    def finish(self, request):
        for _ in range(8):
            delivery = self.prepare(request)
            if delivery is None:
                return self.lookup(request)
            self.submit(delivery)
        self.fail('局刷在样例支持的条数内没有停下')

    def publish(self, request, proof):
        self.issue(request, proof)
        receipt = self.finish(request)
        self.assertEqual(receipt['status'], 'completed')
        return receipt

    def open_shift(self, *signs):
        return self.post('/open', shift_id='morning', sign_ids=list(signs))

    def close_shift(self):
        return self.post('/close', shift_id='morning')

    def scenario(self, case_id, inputs, expected, actual, downstream_expected, downstream_actual,
                 code_paths, oracle):
        self.assertEqual(actual, expected)
        self.assertEqual(downstream_actual, downstream_expected)
        print('POINTWISE_SCENARIO ' + json.dumps({
            'case_id': case_id, 'input': inputs, 'expected': expected, 'actual': actual,
            'downstream_expected': downstream_expected, 'downstream_actual': downstream_actual,
            'code_paths': code_paths, 'oracle': oracle,
        }, ensure_ascii=False, sort_keys=True))
