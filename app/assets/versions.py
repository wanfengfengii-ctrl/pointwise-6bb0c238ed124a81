from dataclasses import dataclass
import json
from uuid import uuid4

from app.assets.symbols import parse_symbols, symbol_digest


@dataclass(frozen=True)
class SoundVersion:
    sound_id: str
    version_id: str
    symbols: tuple[int, ...]
    digest: str
    retired: bool

    def export(self):
        return {
            'sound_id': self.sound_id,
            'version_id': self.version_id,
            'symbols': list(self.symbols),
            'digest': self.digest,
            'retired': self.retired,
        }


class VersionStore:
    def __init__(self, database):
        self.database = database

    @staticmethod
    def initialize(database):
        database.execute('''
            CREATE TABLE IF NOT EXISTS sound_versions (
                version_id TEXT PRIMARY KEY,
                sound_id TEXT NOT NULL REFERENCES sounds(sound_id),
                symbols_json TEXT NOT NULL,
                digest TEXT NOT NULL,
                retired INTEGER NOT NULL DEFAULT 0 CHECK (retired IN (0, 1))
            )
        ''')

    def append(self, sound_id, symbols):
        version = SoundVersion(sound_id, uuid4().hex, symbols, symbol_digest(symbols), False)
        self.database.execute(
            '''INSERT INTO sound_versions (version_id, sound_id, symbols_json, digest)
               VALUES (?, ?, ?, ?)''',
            (version.version_id, sound_id, json.dumps(symbols), version.digest),
        )
        return version

    def get(self, version_id):
        row = self.database.execute(
            'SELECT * FROM sound_versions WHERE version_id = ?', (version_id,),
        ).fetchone()
        if row is None:
            return None
        return SoundVersion(
            row['sound_id'], row['version_id'], parse_symbols(json.loads(row['symbols_json'])),
            row['digest'], bool(row['retired']),
        )

    def retire(self, version_id):
        self.database.execute(
            'UPDATE sound_versions SET retired = 1 WHERE version_id = ? AND retired = 0',
            (version_id,),
        )
        return self.get(version_id)
