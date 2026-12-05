"""Shared packet receipt storage and seat-show mode helpers."""
from dataclasses import dataclass
import json
from uuid import uuid4

from app.packets import Packet


@dataclass(frozen=True)
class PacketReceipt:
    receipt_id: str
    show_id: str
    sequence: int
    packet: Packet
    request_id: str | None = None
    completed: dict | None = None
    push: str | None = None

    @classmethod
    def create(cls, show_id, packet, request_id=None, completed=None, push=None):
        return cls(uuid4().hex, show_id, packet.sequence, packet, request_id, completed, push)

    def export(self, seat):
        document = {
            'seat': seat,
            'receipt_id': self.receipt_id,
            'packet': self.packet.export(),
        }
        if seat == 'reader':
            document['completed'] = self.completed
        return document


def initialize_packets(database):
    database.execute('''
        CREATE TABLE IF NOT EXISTS seat_packet_receipts (
            receipt_id TEXT PRIMARY KEY,
            show_id TEXT NOT NULL,
            request_id TEXT,
            sequence INTEGER NOT NULL CHECK (sequence >= 1),
            packet_json TEXT NOT NULL,
            completed_json TEXT,
            push TEXT,
            UNIQUE (show_id, request_id),
            UNIQUE (show_id, sequence)
        )
    ''')

    # Older rows may carry a NULL push (reader receipts); that is fine.

def decode_receipt(row):
    if row is None:
        return None
    completed = None if row['completed_json'] is None else json.loads(row['completed_json'])
    return PacketReceipt(
        row['receipt_id'], row['show_id'], row['sequence'],
        Packet(**json.loads(row['packet_json'])), row['request_id'], completed, row['push'],
    )


def save_receipt(database, receipt):
    database.execute(
        '''INSERT INTO seat_packet_receipts (
               receipt_id, show_id, request_id, sequence, packet_json, completed_json, push
           ) VALUES (?, ?, ?, ?, ?, ?, ?)''',
        (
            receipt.receipt_id, receipt.show_id, receipt.request_id, receipt.sequence,
            json.dumps(receipt.packet.export()),
            None if receipt.completed is None else json.dumps(receipt.completed),
            receipt.push,
        ),
    )
    return receipt


def find_by_request(database, show_id, request_id):
    row = database.execute(
        'SELECT * FROM seat_packet_receipts WHERE show_id = ? AND request_id = ?',
        (show_id, request_id),
    ).fetchone()
    return decode_receipt(row)


def find_by_sequence(database, show_id, sequence):
    row = database.execute(
        'SELECT * FROM seat_packet_receipts WHERE show_id = ? AND sequence = ?',
        (show_id, sequence),
    ).fetchone()
    return decode_receipt(row)


def get_by_id(database, receipt_id):
    row = database.execute(
        'SELECT * FROM seat_packet_receipts WHERE receipt_id = ?', (receipt_id,),
    ).fetchone()
    return decode_receipt(row)


def for_show(database, show_id):
    rows = database.execute(
        'SELECT * FROM seat_packet_receipts WHERE show_id = ? ORDER BY sequence',
        (show_id,),
    ).fetchall()
    return tuple(decode_receipt(row) for row in rows)


def show_interruptible(database, show_id):
    row = database.execute(
        'SELECT interruptible FROM seat_shows WHERE show_id = ?', (show_id,),
    ).fetchone()
    return None if row is None else bool(row['interruptible'])
