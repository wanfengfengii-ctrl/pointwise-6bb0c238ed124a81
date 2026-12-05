from dataclasses import dataclass
import json

from app.editions.payload import FixedCue
from app.fields import InputError, require_object, require_text


@dataclass(frozen=True)
class CueDraft:
    cue_id: str
    version_id: str


@dataclass(frozen=True)
class PreviewRecord:
    preview_id: str
    cues: tuple[FixedCue, ...]
    problem_cue_ids: tuple[str, ...]

    def export(self):
        return {
            'preview_id': self.preview_id,
            'cues': [cue.export() for cue in self.cues],
            'problem_cue_ids': list(self.problem_cue_ids),
        }


def parse_draft(lines):
    if not isinstance(lines, list) or not lines:
        raise InputError('cues must be a nonempty array')
    cues = []
    seen = set()
    for line in lines:
        line = require_object(line, 'cue')
        cue_id = require_text(line.get('cue_id'), 'cue_id')
        version_id = require_text(line.get('version_id'), 'version_id')
        if cue_id in seen:
            raise InputError(f'duplicate cue identifier {cue_id}')
        seen.add(cue_id)
        cues.append(CueDraft(cue_id, version_id))
    return tuple(cues)


class PreviewStore:
    def __init__(self, database):
        self.database = database

    @staticmethod
    def initialize(database):
        database.execute('''
            CREATE TABLE IF NOT EXISTS previews (
                preview_id TEXT PRIMARY KEY,
                document_json TEXT NOT NULL
            )
        ''')

    def save(self, preview):
        self.database.execute(
            'INSERT INTO previews (preview_id, document_json) VALUES (?, ?)',
            (preview.preview_id, json.dumps(preview.export())),
        )

    def get(self, preview_id):
        row = self.database.execute(
            'SELECT document_json FROM previews WHERE preview_id = ?', (preview_id,),
        ).fetchone()
        if row is None:
            return None
        record = json.loads(row['document_json'])
        return PreviewRecord(
            record['preview_id'], tuple(FixedCue.parse(cue) for cue in record['cues']),
            tuple(record['problem_cue_ids']),
        )
