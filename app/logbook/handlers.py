from app.fields import InputError, require_text
from app.logbook.books import BookStore, close_book
from app.logbook.intake import IncompleteEvidence
from app.logbook.reconcile import EvidenceConflict
from app.logbook.sources import SeatReceiptSource
from app.runtime import HTTPProblem, connect, make_server


def reference_list(body, field):
    values = body.get(field)
    if not isinstance(values, list):
        raise InputError(f'{field} must be an array of receipt identifiers')
    return tuple(require_text(value, field) for value in values)


def handle_book_request(database, source, method, segments, body):
    store = BookStore(database)
    if method == 'POST' and segments == ('books',):
        show_id = require_text(body.get('show_id'), 'show_id')
        emission_ids = reference_list(body, 'emission_ids')
        reading_ids = reference_list(body, 'reading_ids')
        try:
            return close_book(store, source, show_id, emission_ids, reading_ids)
        except (IncompleteEvidence, EvidenceConflict) as error:
            raise HTTPProblem(409, str(error)) from error
    if method == 'GET' and len(segments) == 2 and segments[0] == 'books':
        book = store.get(segments[1])
        if book is None:
            raise HTTPProblem(404, 'unknown book')
        return book
    raise HTTPProblem(404, 'unknown endpoint')


def serve_logbook(path, studio_url, reader_url, port=0):
    source = SeatReceiptSource(studio_url, reader_url)
    with connect(path) as database:
        BookStore.initialize(database)

    def dispatch(method, segments, body):
        with connect(path) as database:
            return handle_book_request(database, source, method, segments, body)

    return make_server(port, dispatch)
