from contextlib import contextmanager

from app.assets.catalog import initialize_catalog
from app.assets.handlers import handle_sound_request
from app.editions.drafts import PreviewStore
from app.editions.handlers import handle_edition_request
from app.editions.releases import ReleaseStore
from app.runtime import HTTPProblem, connect, make_server, writing


@contextmanager
def open_workbench(path):
    with connect(path) as database:
        with writing(database):
            initialize_catalog(database)
            PreviewStore.initialize(database)
            ReleaseStore.initialize(database)
        yield database


def serve_workbench(path, port=0):
    def dispatch(method, segments, body):
        if method != 'POST' or len(segments) != 1:
            raise HTTPProblem(404, 'unknown endpoint')
        collection = segments[0]
        with connect(path) as database:
            if collection == 'sounds':
                return handle_sound_request(database, body)
            return handle_edition_request(database, collection, body)

    with open_workbench(path):
        return make_server(port, dispatch)
