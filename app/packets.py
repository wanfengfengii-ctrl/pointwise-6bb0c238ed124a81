"""Shared rules for one-symbol packets and the interruptible show layout."""
from dataclasses import dataclass
import os

from app.fields import InputError, require_integer, require_object, require_text

CONVENTIONS = ('resume', 'restart')


def announced_convention():
    """The one station-wide convention announced for this run."""
    choice = os.environ.get('RADIO_INTERRUPT_CONVENTION', 'resume')
    if choice not in CONVENTIONS:
        raise RuntimeError('RADIO_INTERRUPT_CONVENTION must be resume or restart')
    return choice


@dataclass(frozen=True)
class Packet:
    show_id: str
    edition_id: str
    edition_fingerprint: str
    sequence: int
    symbol: int
    cue_id: str

    def export(self):
        return {
            'show_id': self.show_id,
            'edition_id': self.edition_id,
            'edition_fingerprint': self.edition_fingerprint,
            'sequence': self.sequence,
            'symbol': self.symbol,
            'cue_id': self.cue_id,
        }


def parse_packet(value):
    record = require_object(value, 'packet')
    sequence = require_integer(record.get('sequence'), 'sequence')
    if sequence < 1:
        raise InputError('sequence must be a positive integer')
    return Packet(
        require_text(record.get('show_id'), 'show_id'),
        require_text(record.get('edition_id'), 'edition_id'),
        require_text(record.get('edition_fingerprint'), 'edition_fingerprint'),
        sequence,
        require_integer(record.get('symbol'), 'symbol'),
        require_text(record.get('cue_id'), 'cue_id'),
    )


def interrupt_layout_problem(edition):
    """Return why an edition cannot carry an interrupt, or None when it can."""
    cues = edition.cues
    if len(cues) != 2:
        return 'an interruptible show needs exactly one ordinary and one urgent cue'
    ordinary, urgent = cues
    if len(ordinary.symbols) < 2:
        return 'the ordinary cue needs at least two symbols'
    if len(urgent.symbols) != 1:
        return 'the urgent cue needs exactly one symbol'
    return None
