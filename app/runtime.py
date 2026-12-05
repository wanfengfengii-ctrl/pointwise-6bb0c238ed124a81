from contextlib import closing, contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import sqlite3
from urllib.parse import unquote

from app.fields import InputError, require_object


@contextmanager
def connect(path):
    with closing(sqlite3.connect(path, isolation_level=None)) as database:
        database.row_factory = sqlite3.Row
        database.execute('PRAGMA foreign_keys = ON')
        yield database


@contextmanager
def writing(database):
    database.execute('BEGIN IMMEDIATE')
    with database:
        yield


class HTTPProblem(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def reject_json_constant(value):
    raise ValueError(f'{value} is not a JSON value')


def make_server(port, dispatch):
    class JSONHandler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            return

        def read_document(self):
            try:
                length = int(self.headers.get('Content-Length', ''))
                if length < 1:
                    raise ValueError('missing JSON document')
                body = self.rfile.read(length)
                if len(body) != length:
                    raise ValueError('incomplete JSON document')
                document = json.loads(body.decode('utf-8'), parse_constant=reject_json_constant)
            except (ValueError, RecursionError) as error:
                raise InputError('invalid JSON document') from error
            return require_object(document, 'body')

        def send_document(self, status, document):
            data = json.dumps(document, ensure_ascii=True, allow_nan=False).encode('ascii')
            try:
                self.send_response(status)
                self.send_header('Content-Type', 'application/json; charset=utf-8')
                self.send_header('Content-Length', str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            except ConnectionError:
                # The business transaction has already completed when this runs.
                self.close_connection = True

        def handle_request(self, method):
            status = 200
            try:
                path = self.path.split('?', 1)[0]
                if not path.startswith('/'):
                    raise HTTPProblem(404, 'unknown endpoint')
                segments = tuple(unquote(part, errors='strict') for part in path[1:].split('/'))
                body = self.read_document() if method == 'POST' else {}
                result = dispatch(method, segments, body)
            except (InputError, UnicodeDecodeError) as error:
                status, result = 400, {'error': str(error)}
            except HTTPProblem as error:
                status, result = error.status, {'error': str(error)}
            except sqlite3.Error:
                status, result = 500, {'error': 'database operation failed'}
            except ConnectionError:
                self.close_connection = True
                return
            self.send_document(status, result)

        def do_GET(self):
            self.handle_request('GET')

        def do_POST(self):
            self.handle_request('POST')

    return ThreadingHTTPServer(('127.0.0.1', port), JSONHandler)
