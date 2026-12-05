import json
from uuid import uuid4

from app.logbook.intake import collect_raw, is_packet_record, parse_packet, parse_round
from app.logbook.reconcile import EvidenceConflict, reconcile_packets, reconcile_rounds
from app.runtime import writing


class BookStore:
    def __init__(self, database):
        self.database = database

    @staticmethod
    def initialize(database):
        database.execute('''
            CREATE TABLE IF NOT EXISTS books (
                book_id TEXT PRIMARY KEY,
                document_json TEXT NOT NULL
            )
        ''')

    def save(self, show_id, edition_id, rounds):
        book = {
            'book_id': uuid4().hex,
            'show_id': show_id,
            'edition_id': edition_id,
            'rounds': rounds,
        }
        return self._insert(book)

    def save_packets(self, show_id, edition_id, packets, completed, unused_sequences):
        book = {
            'book_id': uuid4().hex,
            'show_id': show_id,
            'edition_id': edition_id,
            'packets': packets,
            'completed': completed,
            'unused_sequences': unused_sequences,
        }
        return self._insert(book)

    def _insert(self, book):
        with writing(self.database):
            self.database.execute(
                'INSERT INTO books (book_id, document_json) VALUES (?, ?)',
                (book['book_id'], json.dumps(book)),
            )
        return book

    def get(self, book_id):
        row = self.database.execute(
            'SELECT document_json FROM books WHERE book_id = ?', (book_id,),
        ).fetchone()
        return None if row is None else json.loads(row['document_json'])


def close_book(store, source, show_id, emission_ids, reading_ids):
    emissions, readings = collect_raw(source, emission_ids, reading_ids)
    packet_shaped = any(is_packet_record(record) for _, record in (*emissions, *readings))
    if packet_shaped:
        if any(not is_packet_record(record) for _, record in (*emissions, *readings)):
            raise EvidenceConflict('packet and round receipts are mixed in one book')
        edition_id, packets, completed, unused = reconcile_packets(
            show_id, [parse_packet(record) for _, record in emissions],
            [parse_packet(record) for _, record in readings],
        )
        return store.save_packets(show_id, edition_id, packets, completed, unused)
    edition_id, rounds = reconcile_rounds(
        show_id, [parse_round(record) for _, record in emissions],
        [parse_round(record) for _, record in readings],
    )
    return store.save(show_id, edition_id, rounds)
