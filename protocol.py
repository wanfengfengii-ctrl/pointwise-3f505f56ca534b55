import json
import sqlite3
from contextlib import contextmanager
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler
from threading import Thread
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import Request, urlopen


class BusinessError(Exception):
    def __init__(self, code, status, details=None):
        super().__init__(code)
        self.code = code
        self.status = status
        self.details = details


class TransportError(Exception):
    pass


def connect(path):
    db = sqlite3.connect(path, timeout=10, isolation_level=None)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA foreign_keys = ON')
    return db


@contextmanager
def transaction(db, *, write=False):
    db.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
    try:
        yield
        db.commit()
    except BaseException:
        db.rollback()
        raise


def fields(value, *names):
    if not isinstance(value, dict) or set(value) != set(names):
        raise BusinessError('invalid_fields', 400, {'required': list(names)})
    return tuple(value[name] for name in names)


def label(value):
    if not isinstance(value, str) or not value.strip():
        raise BusinessError('invalid_identifier', 400)
    return value


def strings(value):
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        raise BusinessError('expected_text_array', 400)
    return value


def integer(value, minimum=1):
    if type(value) is not int or not minimum <= value <= 2**63 - 1:
        raise BusinessError('invalid_integer', 400)
    return value


def query_number(value):
    if not value.isascii() or not value.isdecimal() or len(value) > 19:
        raise BusinessError('invalid_integer', 400)
    return integer(int(value))


def encode(value):
    return json.dumps(value, ensure_ascii=True, default=asdict).encode('utf-8')


def request_json(base, method, path, *, data=None, query=None):
    url = base.rstrip('/') + path
    if query:
        url += '?' + urlencode(query)
    headers = {'Accept': 'application/json'}
    if data is not None:
        headers['Content-Type'] = 'application/json'
    request = Request(url, None if data is None else encode(data), headers, method=method)
    try:
        try:
            with urlopen(request, timeout=5) as response:
                return json.load(response)
        except HTTPError as response:
            with response:
                error = json.load(response)
                if not isinstance(error, dict) or not isinstance(error.get('error'), str):
                    raise TransportError('invalid error response')
                raise BusinessError(error['error'], response.code, error.get('details'))
    except (OSError, UnicodeError, ValueError, ConnectionError) as error:
        raise TransportError(str(error)) from error
    except HTTPConnectionFailure as error:
        raise TransportError(str(error)) from error


from http.client import HTTPException as HTTPConnectionFailure


class JsonHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        return

    def _send(self, status, payload):
        body = encode(payload)
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _input(self, target):
        try:
            if self.command == 'GET':
                query = parse_qs(target.query, keep_blank_values=True, strict_parsing=True)
                if any(len(values) != 1 for values in query.values()):
                    raise ValueError('duplicate query field')
                return {key: values[0] for key, values in query.items()}
            size = int(self.headers.get('Content-Length', '0'))
            if target.query or not 0 < size <= 1_000_000:
                raise ValueError('invalid request body size or query')
            return json.loads(self.rfile.read(size).decode('utf-8'))
        except (ValueError, UnicodeError) as error:
            raise BusinessError('invalid_input', 400) from error

    def _handle(self):
        try:
            try:
                target = urlsplit(self.path)
                result = self.route(self.command, target.path, self._input(target))
                self._send(200, result)
            except BusinessError as error:
                self._send(error.status, {'error': error.code, 'details': error.details})
        except (BrokenPipeError, ConnectionResetError):
            return

    do_GET = _handle
    do_POST = _handle


def base_url(server):
    return f'http://127.0.0.1:{server.server_port}'


@contextmanager
def running(server):
    with server:
        thread = Thread(target=server.serve_forever, kwargs={'poll_interval': 0.05})
        thread.start()
        try:
            yield base_url(server)
        finally:
            server.shutdown()
            thread.join()
