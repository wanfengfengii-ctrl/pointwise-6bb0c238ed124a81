"""Studio-side packet emission for an interruptible show."""
from app.fields import InputError
from app.packet_store import PacketReceipt, find_by_request, for_show, save_receipt
from app.packets import Packet, announced_convention
from app.runtime import writing
from app.studio.load import StudioShows


class EmissionConflict(Exception):
    pass


def _ordinary_and_urgent(show):
    return show.edition.cues[0], show.edition.cues[1]


def _next_ordinary_position(packets, ordinary, urgent):
    urgent_seq = next((p.sequence for p in packets if p.packet.cue_id == urgent.cue_id), None)
    if urgent_seq is None or announced_convention() == 'resume':
        return sum(1 for p in packets if p.packet.cue_id == ordinary.cue_id)
    return sum(
        1 for p in packets
        if p.packet.cue_id == ordinary.cue_id and p.sequence > urgent_seq
    )


def _emit(database, show, request_id, push):
    packets = for_show(database, show.show_id)
    ordinary, urgent = _ordinary_and_urgent(show)
    if push == 'urgent':
        cue, symbol = urgent, urgent.symbols[0]
    else:
        position = _next_ordinary_position(packets, ordinary, urgent)
        if position < len(ordinary.symbols):
            cue, symbol = ordinary, ordinary.symbols[position]
        elif not any(p.packet.cue_id == urgent.cue_id for p in packets):
            cue, symbol = urgent, urgent.symbols[0]
        else:
            raise EmissionConflict('the edition is already fully emitted')
    packet = Packet(
        show.show_id, show.edition.edition_id, show.edition_fingerprint,
        len(packets) + 1, symbol, cue.cue_id,
    )
    return save_receipt(
        database, PacketReceipt.create(show.show_id, packet, request_id, push=push),
    )


def emit_packet(database, show_id, request_id, push):
    if push not in ('next', 'urgent'):
        raise InputError('push must be next or urgent')
    shows = StudioShows(database)
    with writing(database):
        original = find_by_request(database, show_id, request_id)
        if original is not None:
            if original.push != push:
                raise EmissionConflict('request already succeeded with another push')
            return original
        show = shows.get(show_id)
        if show is None:
            return None
        if not show.interruptible:
            raise EmissionConflict('this show does not accept packets')
        packets = for_show(database, show_id)
        ordinary, urgent = _ordinary_and_urgent(show)
        ordinary_count = sum(1 for p in packets if p.packet.cue_id == ordinary.cue_id)
        urgent_count = sum(1 for p in packets if p.packet.cue_id == urgent.cue_id)
        if push == 'urgent':
            if urgent_count:
                raise EmissionConflict('the urgent cue has already been emitted')
            if not 1 <= ordinary_count < len(ordinary.symbols):
                raise EmissionConflict(
                    'the urgent cue needs a started but unfinished ordinary cue'
                )
        return _emit(database, show, request_id, push)
