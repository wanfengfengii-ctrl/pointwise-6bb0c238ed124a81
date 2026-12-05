from dataclasses import dataclass
import json
from uuid import uuid4

from app.assets.symbols import parse_symbols
from app.editions.payload import (
    FixedEdition, edition_fingerprint, export_fixed_edition, parse_fixed_edition,
)
from app.runtime import writing
from app.packet_store import initialize_packets


def initialize_seat(database, role):
    with writing(database):
        database.execute('''
            CREATE TABLE IF NOT EXISTS seat_identity (
                singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
                role TEXT NOT NULL
            )
        ''')
        database.execute(
            'INSERT INTO seat_identity VALUES (1, ?) ON CONFLICT(singleton) DO NOTHING',
            (role,),
        )
        identity = database.execute('SELECT role FROM seat_identity WHERE singleton = 1').fetchone()
        if identity['role'] != role:
            raise ValueError('studio and reader require separate databases')
        database.execute('''
            CREATE TABLE IF NOT EXISTS seat_shows (
                show_id TEXT PRIMARY KEY,
                edition_json TEXT NOT NULL,
                edition_fingerprint TEXT NOT NULL,
                next_round INTEGER NOT NULL CHECK (next_round >= 1),
                interruptible INTEGER NOT NULL DEFAULT 0 CHECK (interruptible IN (0, 1))
            )
        ''')
        columns = {
            row['name'] for row in database.execute('PRAGMA table_info(seat_shows)').fetchall()
        }
        if 'interruptible' not in columns:
            database.execute(
                'ALTER TABLE seat_shows ADD COLUMN '
                'interruptible INTEGER NOT NULL DEFAULT 0 CHECK (interruptible IN (0, 1))'
            )
        database.execute('''
            CREATE TABLE IF NOT EXISTS seat_receipts (
                receipt_id TEXT PRIMARY KEY,
                show_id TEXT NOT NULL REFERENCES seat_shows(show_id),
                request_id TEXT NOT NULL,
                round_number INTEGER NOT NULL CHECK (round_number >= 1),
                edition_id TEXT NOT NULL,
                edition_fingerprint TEXT NOT NULL,
                round_count INTEGER NOT NULL CHECK (round_count >= round_number),
                cue_id TEXT NOT NULL,
                symbols_json TEXT NOT NULL,
                UNIQUE (show_id, request_id),
                UNIQUE (show_id, round_number)
            )
        ''')
        initialize_packets(database)


@dataclass(frozen=True)
class LoadedShow:
    show_id: str
    edition: FixedEdition
    edition_fingerprint: str
    next_round: int
    interruptible: bool = False

    def export_load(self):
        return {'show_id': self.show_id, 'edition_id': self.edition.edition_id, 'first_round': 1}


class ShowRows:
    def __init__(self, database, show_class):
        self.database = database
        self.show_class = show_class

    def bind(self, show_id, edition, interruptible=False):
        self.database.execute(
            '''INSERT INTO seat_shows (
                   show_id, edition_json, edition_fingerprint, next_round, interruptible
               ) VALUES (?, ?, ?, 1, ?) ON CONFLICT(show_id) DO NOTHING''',
            (
                show_id, json.dumps(export_fixed_edition(edition)),
                edition_fingerprint(edition), int(interruptible),
            ),
        )
        return self.get(show_id)

    def get(self, show_id):
        row = self.database.execute(
            'SELECT * FROM seat_shows WHERE show_id = ?', (show_id,),
        ).fetchone()
        if row is None:
            return None
        return self.show_class(
            row['show_id'], parse_fixed_edition(json.loads(row['edition_json'])),
            row['edition_fingerprint'], row['next_round'], bool(row['interruptible']),
        )

    def advance(self, show_id, expected_round):
        result = self.database.execute(
            'UPDATE seat_shows SET next_round = next_round + 1 WHERE show_id = ? AND next_round = ?',
            (show_id, expected_round),
        )
        return result.rowcount == 1


@dataclass(frozen=True)
class RoundReceipt:
    receipt_id: str
    show_id: str
    request_id: str
    round_number: int
    edition_id: str
    edition_fingerprint: str
    round_count: int
    cue_id: str
    symbols: tuple[int, ...]

    @classmethod
    def from_round(cls, show, request_id, cue, symbols):
        return cls(
            uuid4().hex, show.show_id, request_id, cue.round_number, show.edition.edition_id,
            show.edition_fingerprint, len(show.edition.cues), cue.cue_id, symbols,
        )

    def export(self, seat):
        return {
            'seat': seat,
            'receipt_id': self.receipt_id,
            'show_id': self.show_id,
            'request_id': self.request_id,
            'round': self.round_number,
            'edition_id': self.edition_id,
            'edition_fingerprint': self.edition_fingerprint,
            'round_count': self.round_count,
            'cue_id': self.cue_id,
            'symbols': list(self.symbols),
        }


class ReceiptRows:
    def __init__(self, database, receipt_class):
        self.database = database
        self.receipt_class = receipt_class

    def from_row(self, row):
        if row is None:
            return None
        return self.receipt_class(
            row['receipt_id'], row['show_id'], row['request_id'], row['round_number'],
            row['edition_id'], row['edition_fingerprint'], row['round_count'], row['cue_id'],
            parse_symbols(json.loads(row['symbols_json'])),
        )

    def find_request(self, show_id, request_id):
        row = self.database.execute(
            'SELECT * FROM seat_receipts WHERE show_id = ? AND request_id = ?',
            (show_id, request_id),
        ).fetchone()
        return self.from_row(row)

    def save(self, receipt):
        self.database.execute(
            '''INSERT INTO seat_receipts (
                   receipt_id, show_id, request_id, round_number, edition_id,
                   edition_fingerprint, round_count, cue_id, symbols_json
               ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)''',
            (
                receipt.receipt_id, receipt.show_id, receipt.request_id, receipt.round_number,
                receipt.edition_id, receipt.edition_fingerprint, receipt.round_count,
                receipt.cue_id, json.dumps(receipt.symbols),
            ),
        )

    def get(self, receipt_id):
        row = self.database.execute(
            'SELECT * FROM seat_receipts WHERE receipt_id = ?', (receipt_id,),
        ).fetchone()
        return self.from_row(row)
