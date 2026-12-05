import json
from uuid import uuid4

from app.assets.versions import VersionStore
from app.editions.check import find_duplicate_cues
from app.editions.drafts import PreviewStore
from app.editions.payload import build_fixed_edition, export_fixed_edition, parse_fixed_edition
from app.runtime import writing


class ReleaseConflict(Exception):
    pass


class ReleaseStore:
    def __init__(self, database):
        self.database = database
        self.previews = PreviewStore(database)
        self.versions = VersionStore(database)

    @staticmethod
    def initialize(database):
        database.execute('''
            CREATE TABLE IF NOT EXISTS editions (
                edition_id TEXT PRIMARY KEY,
                preview_id TEXT NOT NULL REFERENCES previews(preview_id),
                document_json TEXT NOT NULL
            )
        ''')

    def issue(self, preview_id):
        with writing(self.database):
            preview = self.previews.get(preview_id)
            if preview is None:
                return None
            if find_duplicate_cues(preview.cues):
                raise ReleaseConflict('preview contains cues with the same sound')
            for cue in preview.cues:
                version = self.versions.get(cue.version_id)
                if version is None or version.retired:
                    raise ReleaseConflict(f'sound version unavailable for cue {cue.cue_id}')
            edition = build_fixed_edition(uuid4().hex, preview.cues)
            self.database.execute(
                'INSERT INTO editions (edition_id, preview_id, document_json) VALUES (?, ?, ?)',
                (edition.edition_id, preview_id, json.dumps(export_fixed_edition(edition))),
            )
            return edition

    def get(self, edition_id):
        row = self.database.execute(
            'SELECT document_json FROM editions WHERE edition_id = ?', (edition_id,),
        ).fetchone()
        return None if row is None else parse_fixed_edition(json.loads(row['document_json']))
