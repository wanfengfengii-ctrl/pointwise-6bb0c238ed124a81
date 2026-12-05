from app.editions.payload import parse_fixed_edition
from app.fields import require_integer, require_text
from app.reader.decode import ReadingConflict, hear_round
from app.reader.load import ReaderLoadConflict, ReaderShows
from app.reader.receipts import ReadingReceipts, export_reading_receipt
from app.runtime import HTTPProblem, connect, make_server
from app.seat_store import initialize_seat


def handle_reader_request(database, method, segments, body):
    try:
        if method == 'POST' and segments == ('shows',):
            show_id = require_text(body.get('show_id'), 'show_id')
            edition = parse_fixed_edition(body.get('edition'))
            return ReaderShows(database).load(show_id, edition).export_load()
        if method == 'POST' and len(segments) == 3 and segments[0] == 'shows' and segments[2] == 'hear':
            round_number = require_integer(body.get('round'), 'round')
            request_id = require_text(body.get('request_id'), 'request_id')
            receipt = hear_round(database, segments[1], round_number, request_id, body.get('symbols'))
            if receipt is None:
                raise HTTPProblem(404, 'unknown reader show')
            return export_reading_receipt(receipt)
        if method == 'GET' and len(segments) == 2 and segments[0] == 'receipts':
            receipt = ReadingReceipts(database).get(segments[1])
            if receipt is None:
                raise HTTPProblem(404, 'unknown reading receipt')
            return export_reading_receipt(receipt)
    except (ReaderLoadConflict, ReadingConflict) as error:
        raise HTTPProblem(409, str(error)) from error
    raise HTTPProblem(404, 'unknown endpoint')


def serve_reader(path, port=0):
    with connect(path) as database:
        initialize_seat(database, 'reader')

    def dispatch(method, segments, body):
        with connect(path) as database:
            return handle_reader_request(database, method, segments, body)

    return make_server(port, dispatch)
