from uuid import uuid4

from app.assets.symbols import parse_symbols
from app.assets.versions import VersionStore
from app.fields import require_text
from app.runtime import writing


def initialize_catalog(database):
    database.execute('''
        CREATE TABLE IF NOT EXISTS sounds (
            sound_id TEXT PRIMARY KEY,
            name TEXT NOT NULL
        )
    ''')
    VersionStore.initialize(database)


class SoundCatalog:
    def __init__(self, database):
        self.database = database
        self.versions = VersionStore(database)

    def put_sound(self, name, symbols):
        name = require_text(name, 'name')
        symbols = parse_symbols(symbols)
        sound_id = uuid4().hex
        with writing(self.database):
            self.database.execute(
                'INSERT INTO sounds (sound_id, name) VALUES (?, ?)', (sound_id, name),
            )
            return self.versions.append(sound_id, symbols)

    def revise_sound(self, sound_id, symbols):
        sound_id = require_text(sound_id, 'sound_id')
        symbols = parse_symbols(symbols)
        with writing(self.database):
            existing = self.database.execute(
                'SELECT sound_id FROM sounds WHERE sound_id = ?', (sound_id,),
            ).fetchone()
            if existing is None:
                raise KeyError(sound_id)
            return self.versions.append(sound_id, symbols)

    def retire_version(self, version_id):
        version_id = require_text(version_id, 'version_id')
        with writing(self.database):
            return self.versions.retire(version_id)
