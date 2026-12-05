"""Reader-side packet intake: decode the actually received packet."""
from app.packet_store import (
    PacketReceipt, find_by_sequence, for_show, save_receipt,
)
from app.packets import announced_convention, parse_packet
from app.reader.load import ReaderShows
from app.runtime import writing


class ReadingConflict(Exception):
    pass


class ReadingPending(Exception):
    """The packet references predecessors the reader has not accepted yet."""


def _receipts(database, show_id):
    return sorted(for_show(database, show_id), key=lambda r: r.sequence)


def _urgent_sequence(receipts, urgent):
    for receipt in receipts:
        if receipt.packet.cue_id == urgent.cue_id:
            return receipt.sequence
    return None


def _ordinary_used(receipts, urgent):
    """Adopted ordinary packet sequences, in the order the reader uses them."""
    urgent_seq = _urgent_sequence(receipts, urgent)
    ordinary = [r for r in receipts if r.packet.cue_id != urgent.cue_id]
    if urgent_seq is not None and announced_convention() == 'restart':
        ordinary = [r for r in ordinary if r.sequence > urgent_seq]
    return ordinary


def _decode(database, show, packet):
    receipts = _receipts(database, show.show_id)
    ordinary, urgent = show.edition.cues
    if packet.cue_id == urgent.cue_id:
        if _urgent_sequence(receipts, urgent) is not None:
            raise ReadingConflict('the urgent cue has already been received')
        if packet.symbol != urgent.symbols[0]:
            raise ReadingConflict('the heard packet does not match the urgent cue')
        return PacketReceipt.create(
            show.show_id, packet,
            completed={'cue_id': urgent.cue_id, 'packet_sequences': [packet.sequence]},
        )
    if packet.cue_id != ordinary.cue_id:
        raise ReadingConflict('the packet names a cue outside this edition')
    used = _ordinary_used(receipts, urgent)
    if len(used) >= len(ordinary.symbols):
        raise ReadingConflict('the ordinary cue is already complete')
    if packet.symbol != ordinary.symbols[len(used)]:
        raise ReadingConflict('the heard packet does not match the ordinary cue')
    sequences = [r.sequence for r in used] + [packet.sequence]
    completed = None
    if len(sequences) == len(ordinary.symbols):
        completed = {'cue_id': ordinary.cue_id, 'packet_sequences': sequences}
    return PacketReceipt.create(show.show_id, packet, completed=completed)


def _check_gap(receipts, sequence):
    present = {r.sequence for r in receipts}
    missing = [number for number in range(1, sequence) if number not in present]
    if missing:
        raise ReadingPending(f'packet {sequence} is missing predecessors {missing}')


def hear_packet(database, show_id, packet_value):
    packet = parse_packet(packet_value)
    shows = ReaderShows(database)
    with writing(database):
        show = shows.get(show_id)
        if show is None:
            return None
        if not show.interruptible:
            raise ReadingConflict('this show does not accept packets')
        if packet.show_id != show_id:
            raise ReadingConflict('the packet belongs to another show')
        if (packet.edition_id, packet.edition_fingerprint) != (
            show.edition.edition_id, show.edition_fingerprint,
        ):
            raise ReadingConflict('the packet comes from another edition snapshot')
        existing = find_by_sequence(database, show_id, packet.sequence)
        if existing is not None:
            if existing.packet != packet:
                raise ReadingConflict('packet sequence already carries different content')
            return existing
        _check_gap(_receipts(database, show_id), packet.sequence)
        return save_receipt(database, _decode(database, show, packet))
