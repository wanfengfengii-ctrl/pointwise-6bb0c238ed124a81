import json

from app.assets.catalog import SoundCatalog
from app.editions.workbench import open_workbench
from app.runtime import connect
from tests.support import RadioTest, book_request


class LogbookTests(RadioTest):
    def prepare_show(self, show_id='晚班'):
        edition = self.day.prepare()
        self.day.load(show_id, edition)
        return edition

    def submit(self, show_id, emissions, readings):
        return self.day.ok(self.day.logbook, '/books', book_request(show_id, emissions, readings))

    def assert_no_books(self):
        with connect(self.day.logbook.path) as database:
            self.assertEqual(database.execute('SELECT COUNT(*) FROM books').fetchone()[0], 0)

    def test_book_rejects_other_show(self):
        day = self.day
        edition = self.prepare_show()
        day.load('另一场', edition)
        emissions, readings = day.perform('晚班', 2)
        _, other = day.perform('另一场', 2)
        self.assert_status(409, day.logbook, '/books', book_request('晚班', emissions, other))
        self.assert_no_books()
        book = self.submit('晚班', emissions, readings)
        self.assertEqual(book['show_id'], '晚班')
        self.assertEqual([record['reading']['show_id'] for record in book['rounds']], ['晚班', '晚班'])

    def test_missing_reference(self):
        day = self.day
        self.prepare_show()
        emissions, readings = day.perform('晚班', 2)
        body = book_request('晚班', emissions, readings)
        body['reading_ids'][1] = 'missing'
        self.assert_status(409, day.logbook, '/books', body)
        self.assert_no_books()
        book = self.submit('晚班', emissions, readings)
        self.assertEqual(len(book['rounds']), 2)

    def test_incomplete(self):
        day = self.day
        self.prepare_show()
        first_emit, first_hear = day.transfer('晚班', 1)
        self.assert_status(409, day.logbook, '/books', book_request('晚班', [first_emit], [first_hear]))
        self.assert_no_books()
        second_emit, second_hear = day.transfer('晚班', 2)
        book = self.submit('晚班', [first_emit, second_emit], [first_hear, second_hear])
        self.assertEqual([record['round'] for record in book['rounds']], [1, 2])

    def test_mixed_edition(self):
        day = self.day
        old = day.prepare()
        cues = [(cue['cue_id'], cue['version_id']) for cue in old['cues']]
        new = day.issue(day.preview(cues))
        self.assertNotEqual(old['edition_id'], new['edition_id'])
        self.assertEqual(old['cues'], new['cues'])
        day.ok(day.studio, '/shows', {'show_id': '晚班', 'edition': old})
        day.ok(day.reader, '/shows', {'show_id': '晚班', 'edition': new})
        emissions, readings = day.perform('晚班', 2)
        self.assert_status(409, day.logbook, '/books', book_request('晚班', emissions, readings))
        self.assert_no_books()

    def test_order_receipts(self):
        day = self.day
        edition = self.prepare_show()
        emissions, readings = day.perform('晚班', 2)
        book = self.submit('晚班', emissions[::-1], readings[::-1])
        self.assertEqual(book['edition_id'], edition['edition_id'])
        self.assertEqual([record['round'] for record in book['rounds']], [1, 2])
        self.assertEqual([record['emission'] for record in book['rounds']], emissions)
        self.assertEqual([record['reading'] for record in book['rounds']], readings)
        self.assertEqual([record['emission_ref'] for record in book['rounds']], [r['receipt_id'] for r in emissions])
        self.assertEqual([record['reading_ref'] for record in book['rounds']], [r['receipt_id'] for r in readings])

    def test_repeated_round(self):
        day = self.day
        self.prepare_show()
        emissions, readings = day.perform('晚班', 2)
        self.assert_status(409, day.logbook, '/books', book_request('晚班', emissions, [readings[0]] * 2))
        self.assert_no_books()
        self.assertEqual(len(self.submit('晚班', emissions, readings)['rounds']), 2)

    def test_disagreeing_facts(self):
        day = self.day
        self.prepare_show()
        emissions, readings = day.perform('晚班', 2)
        original = readings[0]
        receipt_id = original['receipt_id']
        with connect(day.reader.path) as database:
            database.execute('UPDATE seat_receipts SET symbols_json = ? WHERE receipt_id = ?', ('[8]', receipt_id))
        controlled = day.ok(day.reader, '/receipts/' + receipt_id)
        self.assertEqual(controlled, {**original, 'symbols': [8]})
        self.assert_status(409, day.logbook, '/books', book_request('晚班', emissions, readings))
        self.assert_no_books()
        with connect(day.reader.path) as database:
            database.execute('UPDATE seat_receipts SET symbols_json = ? WHERE receipt_id = ?', (
                json.dumps(original['symbols']), receipt_id,
            ))
        self.assertEqual(self.submit('晚班', emissions, readings)['rounds'][0]['reading'], original)

    def test_book_is_immutable(self):
        day = self.day
        old = self.prepare_show()
        emissions, readings = day.perform('晚班', 2)
        sealed = self.submit('晚班', emissions, readings)
        with open_workbench(day.workbench.path) as database:
            catalog = SoundCatalog(database)
            old_version = catalog.versions.get(old['cues'][0]['version_id'])
            edited = catalog.revise_sound(old_version.sound_id, [9])
        new_preview = day.preview([('新开场', edited.version_id), ('转场', old['cues'][1]['version_id'])])
        new = day.issue(new_preview)
        self.assertNotEqual(old['edition_id'], new['edition_id'])
        self.assertEqual(new['cues'][0]['symbols'], [9])
        day.logbook.restart()
        day.studio.stop()
        day.reader.stop()
        day.workbench.stop()
        retrieved = day.ok(day.logbook, '/books/' + sealed['book_id'])
        self.assertEqual(retrieved, sealed)
        self.assertEqual(retrieved['edition_id'], old['edition_id'])
        self.assertEqual([record['emission'] for record in retrieved['rounds']], emissions)
        self.assertEqual([record['reading'] for record in retrieved['rounds']], readings)
        self.assert_status(404, day.logbook, '/books/unknown')
