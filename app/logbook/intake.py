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


def accept_receipt(fetch, reference, seat):
    try:
        record = require_object(fetch(reference), 'receipt')
        if record.get('receipt_id') != reference or record.get('seat') != seat:
            raise IncompleteEvidence('receipt does not match its reference and source')
        require_text(record.get('request_id'), 'request_id')
        return RoundEvidence(
            seat, reference, require_text(record.get('show_id'), 'show_id'),
            require_text(record.get('edition_id'), 'edition_id'),
            require_text(record.get('edition_fingerprint'), 'edition_fingerprint'),
            require_integer(record.get('round_count'), 'round_count'),
            require_integer(record.get('round'), 'round'),
            require_text(record.get('cue_id'), 'cue_id'), parse_symbols(record.get('symbols')), record,
        )
    except (InputError, SourceUnavailable) as error:
        raise IncompleteEvidence(f'{seat} receipt {reference} is missing or unreadable') from error


def collect_evidence(source, emission_ids, reading_ids):
    if not emission_ids or not reading_ids:
        raise IncompleteEvidence('receipts from both seats are required')
    emissions = [accept_receipt(source.fetch_emission, reference, 'studio') for reference in emission_ids]
    readings = [accept_receipt(source.fetch_reading, reference, 'reader') for reference in reading_ids]
    return emissions, readings
