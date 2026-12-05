from dataclasses import dataclass
import hashlib
import json

from app.assets.symbols import parse_symbols
from app.fields import InputError, require_integer, require_object, require_text


@dataclass(frozen=True)
class FixedCue:
    round_number: int
    cue_id: str
    version_id: str
    symbols: tuple[int, ...]

    @classmethod
    def parse(cls, record):
        record = require_object(record, 'cue')
        return cls(
            require_integer(record.get('round'), 'round'),
            require_text(record.get('cue_id'), 'cue_id'),
            require_text(record.get('version_id'), 'version_id'),
            parse_symbols(record.get('symbols')),
        )

    def export(self):
        return {
            'round': self.round_number,
            'cue_id': self.cue_id,
            'version_id': self.version_id,
            'symbols': list(self.symbols),
        }


@dataclass(frozen=True)
class FixedEdition:
    edition_id: str
    cues: tuple[FixedCue, ...]


def build_fixed_edition(edition_id, cues):
    return FixedEdition(edition_id, tuple(cues))


def parse_fixed_edition(document):
    document = require_object(document, 'edition')
    if document.get('format') != 'fixed-v1':
        raise InputError('edition format must be fixed-v1')
    edition_id = require_text(document.get('edition_id'), 'edition_id')
    lines = document.get('cues')
    if not isinstance(lines, list) or not lines:
        raise InputError('edition cues must be a nonempty array')
    cues = tuple(FixedCue.parse(line) for line in lines)
    if any(cue.round_number != index for index, cue in enumerate(cues, 1)):
        raise InputError('edition rounds must be consecutive from 1')
    if len({cue.cue_id for cue in cues}) != len(cues):
        raise InputError('edition cue identifiers must be unique')
    if len({cue.symbols for cue in cues}) != len(cues):
        raise InputError('edition symbols must be distinct')
    return build_fixed_edition(edition_id, cues)


def export_fixed_edition(edition):
    return {
        'format': 'fixed-v1',
        'edition_id': edition.edition_id,
        'cues': [cue.export() for cue in edition.cues],
    }


def edition_fingerprint(edition):
    encoded = json.dumps(
        export_fixed_edition(edition), sort_keys=True, separators=(',', ':'), ensure_ascii=True,
    ).encode('ascii')
    return hashlib.sha256(encoded).hexdigest()
