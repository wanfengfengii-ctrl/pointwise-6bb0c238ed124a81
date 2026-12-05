from app.editions.payload import parse_fixed_edition
from app.fields import InputError, require_integer, require_text
from app.packet_store import get_by_id, show_interruptible
from app.reader.decode import ReadingConflict, hear_round
from app.reader.decode_packet import (
    ReadingConflict as PacketConflict, ReadingPending, hear_packet,
)
from app.reader.load import ReaderLoadConflict, ReaderShows
from app.reader.receipts import ReadingReceipts, export_reading_receipt
from app.runtime import HTTPProblem, connect, make_server
from app.seat_store import initialize_seat


def _load_interruptible(body):
    value = body.get('interruptible', False)
    if type(value) is not bool:
        raise InputError('interruptible must be a boolean')
    return value


def handle_reader_request(database, method, segments, body):
    try:
        if method == 'POST' and segments == ('shows',):
            show_id = require_text(body.get('show_id'), 'show_id')
            edition = parse_fixed_edition(body.get('edition'))
            interruptible = _load_interruptible(body)
            return ReaderShows(database).load(show_id, edition, interruptible).export_load()
        if method == 'POST' and len(segments) == 3 and segments[0] == 'shows' and segments[2] == 'hear-packet':
            receipt = hear_packet(database, segments[1], body.get('packet'))
            if receipt is None:
                raise HTTPProblem(404, 'unknown reader show')
            return receipt.export('reader')
        if method == 'POST' and len(segments) == 3 and segments[0] == 'shows' and segments[2] == 'hear':
            if show_interruptible(database, segments[1]):
                raise PacketConflict('interruptible shows use hear-packet')
            round_number = require_integer(body.get('round'), 'round')
            request_id = require_text(body.get('request_id'), 'request_id')
            receipt = hear_round(database, segments[1], round_number, request_id, body.get('symbols'))
            if receipt is None:
                raise HTTPProblem(404, 'unknown reader show')
            return export_reading_receipt(receipt)
        if method == 'GET' and len(segments) == 2 and segments[0] == 'receipts':
            packet = get_by_id(database, segments[1])
            if packet is not None:
                return packet.export('reader')
            receipt = ReadingReceipts(database).get(segments[1])
            if receipt is None:
                raise HTTPProblem(404, 'unknown reading receipt')
            return export_reading_receipt(receipt)
    except ReadingPending as pending:
        raise HTTPProblem(202, str(pending)) from pending
    except (ReaderLoadConflict, ReadingConflict, PacketConflict) as error:
        raise HTTPProblem(409, str(error)) from error
    raise HTTPProblem(404, 'unknown endpoint')


def serve_reader(path, port=0):
    with connect(path) as database:
        initialize_seat(database, 'reader')

    def dispatch(method, segments, body):
        with connect(path) as database:
            return handle_reader_request(database, method, segments, body)

    return make_server(port, dispatch)
