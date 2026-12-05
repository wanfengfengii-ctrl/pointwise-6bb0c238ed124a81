from contextlib import closing
from http.client import HTTPConnection
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from urllib.parse import quote

from app.editions.workbench import serve_workbench
from app.logbook.handlers import serve_logbook
from app.reader.handlers import serve_reader
from app.studio.handlers import serve_studio


class Desk:
    def __init__(self, path, server_factory):
        self.path = path
        self.server_factory = server_factory
        self.port = 0
        self.server = None
        self.thread = None

    @property
    def url(self):
        return f'http://127.0.0.1:{self.port}'

    def start(self):
        if self.server is not None:
            raise RuntimeError('desk is already running')
        server = self.server_factory(self.path, port=self.port)
        self.port = server.server_port
        thread = Thread(target=server.serve_forever, kwargs={'poll_interval': 0.02}, daemon=True)
        try:
            thread.start()
        except BaseException:
            server.server_close()
            raise
        self.server = server
        self.thread = thread

    def stop(self):
        if self.server is not None:
            self.server.shutdown()
            self.server.server_close()
            self.thread.join()
            self.server = None
            self.thread = None

    def restart(self):
        self.stop()
        self.start()

    def request(self, path, body=None, *, discard=False):
        method = 'GET' if body is None else 'POST'
        with closing(HTTPConnection('127.0.0.1', self.port, timeout=5)) as connection:
            if body is None:
                connection.request(method, path)
            else:
                connection.request(method, path, json.dumps(body), {'Content-Type': 'application/json'})
            with connection.getresponse() as response:
                # The header arrives after business commit. Leave the body unread to model a lost reply.
                if discard:
                    return response.status, None
                return response.status, json.loads(response.read().decode('utf-8'))


def show_action(show_id, action):
    return f'/shows/{quote(show_id, safe="")}/{action}'


def round_request(round_number, request_id):
    return {'round': round_number, 'request_id': request_id}


def book_request(show_id, emissions, readings):
    return {
        'show_id': show_id,
        'emission_ids': [receipt['receipt_id'] for receipt in emissions],
        'reading_ids': [receipt['receipt_id'] for receipt in readings],
    }


class RadioDay:
    def __init__(self, directory):
        self.workbench = Desk(directory / 'workbench.sqlite', serve_workbench)
        self.studio = Desk(directory / 'studio.sqlite', serve_studio)
        self.reader = Desk(directory / 'reader.sqlite', serve_reader)
        self.logbook = Desk(directory / 'logbook.sqlite', self.start_logbook)
        self.desks = (self.workbench, self.studio, self.reader, self.logbook)

    def start_logbook(self, path, port):
        return serve_logbook(path, self.studio.url, self.reader.url, port=port)

    def __enter__(self):
        try:
            for desk in self.desks:
                desk.start()
        except BaseException:
            self.__exit__(None, None, None)
            raise
        return self

    def __exit__(self, exception_type, exception, traceback):
        for desk in reversed(self.desks):
            desk.stop()

    @staticmethod
    def ok(desk, path, body=None):
        status, result = desk.request(path, body)
        if status != 200:
            raise AssertionError(f'{path} returned {status}: {result}')
        return result

    def register(self, name, symbols):
        return self.ok(self.workbench, '/sounds', {'name': name, 'symbols': symbols})

    def preview(self, cues):
        body = {'cues': [{'cue_id': cue_id, 'version_id': version_id} for cue_id, version_id in cues]}
        return self.ok(self.workbench, '/previews', body)

    def issue(self, preview):
        result = self.ok(self.workbench, '/editions', {'preview_id': preview['preview_id']})
        if result['edition_id'] != result['edition']['edition_id']:
            raise AssertionError('release returned different identifiers for the same edition')
        return result['edition']

    def prepare(self, cues=None):
        if cues is None:
            cues = [('开场', [1]), ('转场', [2])]
        references = [(cue_id, self.register(cue_id, sound)['version_id']) for cue_id, sound in cues]
        return self.issue(self.preview(references))

    def load(self, show_id, edition):
        document = {'show_id': show_id, 'edition': edition}
        return tuple(self.ok(desk, '/shows', document) for desk in (self.studio, self.reader))

    def transfer(self, show_id, round_number):
        emission = self.ok(self.studio, show_action(show_id, 'emit'), round_request(round_number, f'e{round_number}'))
        hearing = {**round_request(round_number, f'r{round_number}'), 'symbols': emission['symbols']}
        reading = self.ok(self.reader, show_action(show_id, 'hear'), hearing)
        return emission, reading

    def perform(self, show_id, round_count):
        pairs = [self.transfer(show_id, number) for number in range(1, round_count + 1)]
        return [pair[0] for pair in pairs], [pair[1] for pair in pairs]


class RadioTest(unittest.TestCase):
    def setUp(self):
        directory = Path(self.enterContext(TemporaryDirectory()))
        self.day = self.enterContext(RadioDay(directory))

    def assert_status(self, expected, desk, path, body=None):
        status, result = desk.request(path, body)
        self.assertEqual(status, expected, result)
        return result
