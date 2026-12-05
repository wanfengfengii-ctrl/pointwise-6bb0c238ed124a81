from app.editions.payload import parse_fixed_edition
from app.fields import InputError, require_integer, require_text
from app.packet_store import get_by_id, show_interruptible
from app.runtime import HTTPProblem, connect, make_server
from app.seat_store import initialize_seat
from app.studio.emit import EmissionConflict, emit_round
from app.studio.emit_packet import EmissionConflict as PacketConflict, emit_packet
from app.studio.load import StudioLoadConflict, StudioShows
from app.studio.receipts import EmissionReceipts, export_emission_receipt


def _load_interruptible(body):
    value = body.get('interruptible', False)
    if type(value) is not bool:
        raise InputError('interruptible must be a boolean')
    return value


def handle_studio_request(database, method, segments, body):
    try:
        if method == 'POST' and segments == ('shows',):
            show_id = require_text(body.get('show_id'), 'show_id')
            edition = parse_fixed_edition(body.get('edition'))
            interruptible = _load_interruptible(body)
            return StudioShows(database).load(show_id, edition, interruptible).export_load()
        if method == 'POST' and len(segments) == 3 and segments[0] == 'shows' and segments[2] == 'emit-packet':
            request_id = require_text(body.get('request_id'), 'request_id')
            push = require_text(body.get('push'), 'push')
            receipt = emit_packet(database, segments[1], request_id, push)
            if receipt is None:
                raise HTTPProblem(404, 'unknown studio show')
            return receipt.export('studio')
        if method == 'POST' and len(segments) == 3 and segments[0] == 'shows' and segments[2] == 'emit':
            if show_interruptible(database, segments[1]):
                raise PacketConflict('interruptible shows use emit-packet')
            round_number = require_integer(body.get('round'), 'round')
            request_id = require_text(body.get('request_id'), 'request_id')
            receipt = emit_round(database, segments[1], round_number, request_id)
            if receipt is None:
                raise HTTPProblem(404, 'unknown studio show')
            return export_emission_receipt(receipt)
        if method == 'GET' and len(segments) == 2 and segments[0] == 'receipts':
            packet = get_by_id(database, segments[1])
            if packet is not None:
                return packet.export('studio')
            receipt = EmissionReceipts(database).get(segments[1])
            if receipt is None:
                raise HTTPProblem(404, 'unknown emission receipt')
            return export_emission_receipt(receipt)
    except (StudioLoadConflict, EmissionConflict, PacketConflict) as error:
        raise HTTPProblem(409, str(error)) from error
    raise HTTPProblem(404, 'unknown endpoint')


def serve_studio(path, port=0):
    with connect(path) as database:
        initialize_seat(database, 'studio')

    def dispatch(method, segments, body):
        with connect(path) as database:
            return handle_studio_request(database, method, segments, body)

    return make_server(port, dispatch)
