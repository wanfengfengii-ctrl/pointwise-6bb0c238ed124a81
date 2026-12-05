import json
from uuid import uuid4

from app.logbook.intake import collect_evidence
from app.logbook.reconcile import reconcile_rounds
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
    emissions, readings = collect_evidence(source, emission_ids, reading_ids)
    edition_id, rounds = reconcile_rounds(show_id, emissions, readings)
    return store.save(show_id, edition_id, rounds)
