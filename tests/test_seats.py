from app.runtime import connect
from tests.support import RadioTest, round_request, show_action


class SeatTests(RadioTest):
    def test_fixed_show(self):
        day = self.day
        edition = day.prepare()
        loaded = day.load('晚班', edition)
        expected_load = {'show_id': '晚班', 'edition_id': edition['edition_id'], 'first_round': 1}
        self.assertEqual(loaded, (expected_load, expected_load))
        day.workbench.stop()
        emissions, readings = day.perform('晚班', 2)
        for facts in (emissions, readings):
            self.assertEqual([fact['round'] for fact in facts], [1, 2])
            self.assertEqual([fact['cue_id'] for fact in facts], ['开场', '转场'])
            self.assertEqual([fact['symbols'] for fact in facts], [[1], [2]])
            self.assertTrue(all(fact['edition_id'] == edition['edition_id'] for fact in facts))
        self.assertEqual(emissions[0]['edition_fingerprint'], readings[0]['edition_fingerprint'])
        for desk in (day.studio, day.reader):
            with connect(desk.path) as database:
                self.assertEqual(database.execute('SELECT COUNT(*) FROM seat_receipts').fetchone()[0], 2)

    def test_receipt_lookup(self):
        day = self.day
        day.load('晚班', day.prepare())
        emission, reading = day.transfer('晚班', 1)
        for desk, receipt in ((day.studio, emission), (day.reader, reading)):
            self.assertEqual(day.ok(desk, '/receipts/' + receipt['receipt_id']), receipt)
            self.assert_status(404, desk, '/receipts/missing')
        self.assert_status(404, day.reader, '/receipts/' + emission['receipt_id'])
        self.assert_status(404, day.studio, '/receipts/' + reading['receipt_id'])

    def test_end_of_show(self):
        day = self.day
        day.load('晚班', day.prepare())
        emissions, readings = day.perform('晚班', 2)
        emit_url = show_action('晚班', 'emit')
        hear_url = show_action('晚班', 'hear')
        self.assert_status(409, day.studio, emit_url, round_request(3, 'e3'))
        self.assert_status(409, day.reader, hear_url, {**round_request(3, 'r3'), 'symbols': [2]})
        self.assertEqual(day.ok(day.studio, emit_url, round_request(1, 'e1')), emissions[0])
        self.assertEqual(day.ok(day.reader, hear_url, {**round_request(1, 'r1'), 'symbols': [1]}), readings[0])
        for desk in (day.studio, day.reader):
            with connect(desk.path) as database:
                self.assertEqual(database.execute('SELECT COUNT(*) FROM seat_receipts').fetchone()[0], 2)

    def test_conflicting_load(self):
        day = self.day
        original = day.prepare()
        replacement = day.prepare([('改开场', [9]), ('转场', [2])])
        day.load('晚班', original)
        for desk in (day.studio, day.reader):
            self.assert_status(409, desk, '/shows', {'show_id': '晚班', 'edition': replacement})
        emission, reading = day.transfer('晚班', 1)
        self.assertEqual(emission['symbols'], [1])
        self.assertEqual(reading['cue_id'], '开场')
        self.assertEqual(reading['edition_id'], original['edition_id'])

    def test_same_edition_again(self):
        day = self.day
        edition = day.prepare()
        original_loads = day.load('晚班', edition)
        day.transfer('晚班', 1)
        self.assertEqual(day.load('晚班', edition), original_loads)
        self.assert_status(409, day.studio, show_action('晚班', 'emit'), round_request(1, 'new'))
        self.assert_status(409, day.reader, show_action('晚班', 'hear'), {
            **round_request(1, 'new'), 'symbols': [1],
        })
        emission, reading = day.transfer('晚班', 2)
        self.assertEqual(emission['round'], 2)
        self.assertEqual(reading['cue_id'], '转场')

    def test_wrong_input_then_correct(self):
        day = self.day
        day.load('晚班', day.prepare())
        emit_url = show_action('晚班', 'emit')
        hear_url = show_action('晚班', 'hear')
        self.assert_status(409, day.studio, emit_url, round_request(2, 'early'))
        self.assert_status(409, day.reader, hear_url, {**round_request(2, 'r1'), 'symbols': [2]})
        self.assert_status(409, day.reader, hear_url, {**round_request(1, 'r1'), 'symbols': [2]})
        with connect(day.reader.path) as database:
            self.assertEqual(database.execute('SELECT COUNT(*) FROM seat_receipts').fetchone()[0], 0)
            self.assertEqual(database.execute('SELECT next_round FROM seat_shows').fetchone()[0], 1)
        _, receipt = day.transfer('晚班', 1)
        self.assertEqual((receipt['round'], receipt['cue_id'], receipt['symbols']), (1, '开场', [1]))
        self.assertEqual(day.transfer('晚班', 2)[1]['cue_id'], '转场')

    def test_full_symbol_sequence(self):
        day = self.day
        day.load('晚班', day.prepare([('完整', [1, 2]), ('短音', [1])]))
        hear_url = show_action('晚班', 'hear')
        self.assert_status(409, day.reader, hear_url, {**round_request(1, 'r1'), 'symbols': [1]})
        self.assert_status(409, day.reader, hear_url, {**round_request(1, 'r1'), 'symbols': [2, 1]})
        self.assert_status(400, day.reader, hear_url, {**round_request(1, 'r1'), 'symbols': [True, 2]})
        first = day.transfer('晚班', 1)[1]
        second = day.transfer('晚班', 2)[1]
        self.assertEqual((first['cue_id'], first['symbols']), ('完整', [1, 2]))
        self.assertEqual((second['cue_id'], second['symbols']), ('短音', [1]))

    def test_retry_after_restart(self):
        day = self.day
        day.load('晚班', day.prepare())
        day.workbench.stop()
        first_emission = self.discard_then_reopen(day.studio, 'emit', round_request(1, 'e1'))
        body = {**round_request(1, 'r1'), 'symbols': first_emission['symbols']}
        first_reading = self.discard_then_reopen(day.reader, 'hear', body)
        self.assertEqual(first_reading['cue_id'], '开场')
        self.assertEqual(first_reading['symbols'], [1])
        emission, reading = day.transfer('晚班', 2)
        self.assertEqual((emission['round'], reading['round']), (2, 2))
        self.assertNotEqual(first_emission['receipt_id'], emission['receipt_id'])
        self.assertNotEqual(first_reading['receipt_id'], reading['receipt_id'])

    def discard_then_reopen(self, desk, endpoint, body):
        path = show_action('晚班', endpoint)
        status, reply = desk.request(path, body, discard=True)
        self.assertEqual((status, reply), (200, None))
        with connect(desk.path) as database:
            row = database.execute(
                'SELECT receipt_id FROM seat_receipts WHERE show_id = ? AND request_id = ?',
                ('晚班', body['request_id']),
            ).fetchone()
        self.assertIsNotNone(row)
        original = self.day.ok(desk, '/receipts/' + row['receipt_id'])
        desk.restart()
        self.assertEqual(self.day.ok(desk, path, body), original)
        with connect(desk.path) as database:
            self.assertEqual(database.execute('SELECT COUNT(*) FROM seat_receipts').fetchone()[0], 1)
            self.assertEqual(database.execute('SELECT next_round FROM seat_shows').fetchone()[0], 2)
        return original

    def test_changed_parameters(self):
        day = self.day
        day.load('晚班', day.prepare())
        emission, reading = day.transfer('晚班', 1)
        day.studio.restart()
        day.reader.restart()
        emit_url = show_action('晚班', 'emit')
        hear_url = show_action('晚班', 'hear')
        self.assert_status(409, day.studio, emit_url, round_request(2, 'e1'))
        self.assert_status(409, day.reader, hear_url, {**round_request(2, 'r1'), 'symbols': [1]})
        self.assert_status(409, day.reader, hear_url, {**round_request(1, 'r1'), 'symbols': [1, 2]})
        self.assertEqual(day.ok(day.studio, emit_url, round_request(1, 'e1')), emission)
        self.assertEqual(day.ok(day.reader, hear_url, {**round_request(1, 'r1'), 'symbols': [1]}), reading)
        self.assertEqual(day.transfer('晚班', 2)[1]['cue_id'], '转场')

    def test_atomic_emit(self):
        day = self.day
        day.load('晚班', day.prepare())
        receipt = self.check_failed_write(day.studio, 'emit', round_request(1, 'e1'))
        reader = day.ok(day.reader, show_action('晚班', 'hear'), {
            **round_request(1, 'r1'), 'symbols': receipt['symbols'],
        })
        self.assertEqual(reader['cue_id'], '开场')
        self.assertEqual(day.transfer('晚班', 2)[1]['cue_id'], '转场')

    def test_atomic_hear(self):
        day = self.day
        day.load('晚班', day.prepare())
        emission = day.ok(day.studio, show_action('晚班', 'emit'), round_request(1, 'e1'))
        receipt = self.check_failed_write(day.reader, 'hear', {
            **round_request(1, 'r1'), 'symbols': emission['symbols'],
        })
        self.assertEqual(receipt['cue_id'], '开场')
        self.assertEqual(day.transfer('晚班', 2)[1]['cue_id'], '转场')

    def check_failed_write(self, desk, action, body):
        path = show_action('晚班', action)
        with connect(desk.path) as database:
            database.execute('''
                CREATE TRIGGER reject_first_receipt BEFORE INSERT ON seat_receipts
                BEGIN
                    SELECT RAISE(ABORT, 'fixture rejects the receipt write');
                END
            ''')
        try:
            self.assert_status(500, desk, path, body)
            with connect(desk.path) as database:
                self.assertEqual(database.execute('SELECT COUNT(*) FROM seat_receipts').fetchone()[0], 0)
                self.assertEqual(database.execute('SELECT next_round FROM seat_shows').fetchone()[0], 1)
        finally:
            with connect(desk.path) as database:
                database.execute('DROP TRIGGER reject_first_receipt')
        desk.restart()
        receipt = self.day.ok(desk, path, body)
        self.assertEqual(receipt['round'], 1)
        self.assertEqual(self.day.ok(desk, '/receipts/' + receipt['receipt_id']), receipt)
        return receipt
