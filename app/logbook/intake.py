from dataclasses import dataclass

from app.assets.symbols import parse_symbols
from app.fields import InputError, require_integer, require_object, require_text
from app.logbook.sources import SourceUnavailable


class IncompleteEvidence(Exception):
    pass


@dataclass(frozen=True)
class RoundEvidence:
    seat: str
    receipt_id: str
    show_id: str
    edition_id: str
    edition_fingerprint: str
    round_count: int
    round_number: int
    cue_id: str
    symbols: tuple[int, ...]
    original: dict


@dataclass(frozen=True)
class PacketEvidence:
    seat: str
    receipt_id: str
    show_id: str
    edition_id: str
    edition_fingerprint: str
    sequence: int
    cue_id: str
    symbol: int
    completed: dict | None
    original: dict


def _fetch_record(fetch, reference, seat):
    try:
        record = require_object(fetch(reference), 'receipt')
        if record.get('receipt_id') != reference or record.get('seat') != seat:
            raise IncompleteEvidence('receipt does not match its reference and source')
        return record
    except (InputError, SourceUnavailable) as error:
        raise IncompleteEvidence(f'{seat} receipt {reference} is missing or unreadable') from error


def collect_raw(source, emission_ids, reading_ids):
    if not emission_ids or not reading_ids:
        raise IncompleteEvidence('receipts from both seats are required')
    emissions = [(reference, _fetch_record(source.fetch_emission, reference, 'studio'))
                 for reference in emission_ids]
    readings = [(reference, _fetch_record(source.fetch_reading, reference, 'reader'))
                for reference in reading_ids]
    return emissions, readings


def is_packet_record(record):
    return 'packet' in record


def parse_round(record):
    try:
        require_text(record.get('request_id'), 'request_id')
        return RoundEvidence(
            record.get('seat'), require_text(record.get('receipt_id'), 'receipt_id'),
            require_text(record.get('show_id'), 'show_id'),
            require_text(record.get('edition_id'), 'edition_id'),
            require_text(record.get('edition_fingerprint'), 'edition_fingerprint'),
            require_integer(record.get('round_count'), 'round_count'),
            require_integer(record.get('round'), 'round'),
            require_text(record.get('cue_id'), 'cue_id'), parse_symbols(record.get('symbols')), record,
        )
    except InputError as error:
        raise IncompleteEvidence('receipt fields are malformed') from error


def _sequence_list(value):
    if not isinstance(value, list) or not value:
        raise InputError('packet_sequences must be a nonempty array')
    return value


def parse_packet(record):
    try:
        packet = require_object(record.get('packet'), 'packet')
        completed = record.get('completed')
        if completed is not None:
            completed = require_object(completed, 'completed')
            completed = {
                'cue_id': require_text(completed.get('cue_id'), 'cue_id'),
                'packet_sequences': [
                    require_integer(value, 'packet_sequences')
                    for value in _sequence_list(completed.get('packet_sequences'))
                ],
            }
        return PacketEvidence(
            record.get('seat'), require_text(record.get('receipt_id'), 'receipt_id'),
            require_text(packet.get('show_id'), 'show_id'),
            require_text(packet.get('edition_id'), 'edition_id'),
            require_text(packet.get('edition_fingerprint'), 'edition_fingerprint'),
            require_integer(packet.get('sequence'), 'sequence'),
            require_text(packet.get('cue_id'), 'cue_id'),
            require_integer(packet.get('symbol'), 'symbol'),
            completed, record,
        )
    except InputError as error:
        raise IncompleteEvidence('packet receipt fields are malformed') from error
