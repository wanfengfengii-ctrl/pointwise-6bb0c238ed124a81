from app.packets import announced_convention
from app.runtime import connect
from tests.support import RadioTest, book_request, show_action

CUES = [('N', [1, 2]), ('E', [2])]
RESTART = announced_convention() == 'restart'


class InterruptTests(RadioTest):
    def load_interrupt(self, show_id='急插场', edition=None, interruptible=True):
        edition = edition or self.day.prepare(CUES)
        document = {'show_id': show_id, 'edition': edition, 'interruptible': interruptible}
        for desk in (self.day.studio, self.day.reader):
            self.day.ok(desk, '/shows', document)
        return edition

    def emit(self, show_id, request_id, push='next'):
        return self.day.ok(self.day.studio, show_action(show_id, 'emit-packet'),
                           {'request_id': request_id, 'push': push})

    def hear(self, show_id, emission):
        reading = self.day.ok(self.day.reader, show_action(show_id, 'hear-packet'),
                              {'packet': emission['packet']})
        self.assertEqual(reading['packet'], emission['packet'])
        return reading

    def packet_rows(self, desk, show_id='急插场'):
        with connect(desk.path) as database:
            return database.execute(
                'SELECT COUNT(*) FROM seat_packet_receipts WHERE show_id = ?', (show_id,),
            ).fetchone()[0]

    def test_urgent_timing(self):
        day = self.day
        self.load_interrupt()
        path = show_action('急插场', 'emit-packet')
        self.assert_status(409, day.studio, path, {'request_id': 'u0', 'push': 'urgent'})
        first = self.emit('急插场', 'first')
        self.assertEqual((first['packet']['sequence'], first['packet']['symbol']), (1, 1))
        after_first = self.packet_rows(day.studio)
        urgent = self.emit('急插场', 'urgent-one', 'urgent')
        self.assertEqual((urgent['packet']['sequence'], urgent['packet']['symbol']), (2, 2))
        self.assert_status(409, day.studio, path, {'request_id': 'again', 'push': 'urgent'})
        self.assertEqual(self.packet_rows(day.studio), after_first + 1)
        third = self.emit('急插场', 'next-3')
        expected = (3, 1) if RESTART else (3, 2)
        self.assertEqual((third['packet']['sequence'], third['packet']['symbol']), expected)
        if RESTART:
            fourth = self.emit('急插场', 'next-4')
            self.assertEqual((fourth['packet']['sequence'], fourth['packet']['symbol']), (4, 2))
        self.assert_status(409, day.studio, path, {'request_id': 'past', 'push': 'next'})

    def test_urgent_first_idempotent_and_changed_push(self):
        day = self.day
        self.load_interrupt()
        path = show_action('急插场', 'emit-packet')
        self.emit('急插场', 'first')
        status, _ = day.studio.request(path, {'request_id': 'u', 'push': 'urgent'}, discard=True)
        self.assertEqual(status, 200)
        day.studio.restart()
        self.assertEqual(self.emit('急插场', 'u', 'urgent'), self.emit('急插场', 'u', 'urgent'))
        self.assertEqual(self.packet_rows(day.studio), 2)
        self.assert_status(409, day.studio, path, {'request_id': 'u', 'push': 'next'})
        self.assert_status(409, day.studio, path, {'request_id': 'other', 'push': 'urgent'})
        self.assertEqual(self.packet_rows(day.studio), 2)

    def test_gap_pending_then_complete(self):
        day = self.day
        self.load_interrupt()
        first = self.emit('急插场', 'first')
        urgent = self.emit('急插场', 'urgent-one', 'urgent')
        hear_path = show_action('急插场', 'hear-packet')
        self.assert_status(202, day.reader, hear_path, {'packet': urgent['packet']})
        self.assertEqual(self.packet_rows(day.reader), 0)
        first_read = self.hear('急插场', first)
        self.assertIsNone(first_read['completed'])
        urgent_read = self.hear('急插场', urgent)
        self.assertEqual(urgent_read['completed'], {'cue_id': 'E', 'packet_sequences': [2]})
        self.assertEqual(self.hear('急插场', first), first_read)
        self.assertEqual(self.packet_rows(day.reader), 2)
        third = self.emit('急插场', 'next-3')
        third_read = self.hear('急插场', third)
        if RESTART:
            fourth = self.emit('急插场', 'next-4')
            third_read = self.hear('急插场', third)
            self.assertIsNone(third_read['completed'])
            fourth_read = self.hear('急插场', fourth)
            self.assertEqual(fourth_read['completed'],
                             {'cue_id': 'N', 'packet_sequences': [3, 4]})
        else:
            self.assertEqual(third_read['completed'], {'cue_id': 'N', 'packet_sequences': [1, 3]})

    def test_wrong_packet_and_edition(self):
        day = self.day
        self.load_interrupt()
        first = self.emit('急插场', 'first')
        hear_path = show_action('急插场', 'hear-packet')
        changed = {**first['packet'], 'symbol': 9}
        self.assert_status(409, day.reader, hear_path, {'packet': changed})
        other = day.prepare(CUES)
        mismatched = {**first['packet'], 'edition_id': other['edition_id']}
        self.assert_status(409, day.reader, hear_path, {'packet': mismatched})
        self.assert_status(409, day.reader, hear_path, {
            'packet': {**first['packet'], 'show_id': '别场'},
        })
        self.assertEqual(self.packet_rows(day.reader), 0)
        read = self.hear('急插场', first)
        self.assertEqual(day.ok(day.reader, '/receipts/' + read['receipt_id']), read)
        self.assertEqual(day.ok(day.studio, '/receipts/' + first['receipt_id']), first)

    def test_interrupt_rejects_round_entry(self):
        day = self.day
        self.load_interrupt()
        self.emit('急插场', 'first')
        self.assert_status(409, day.studio, show_action('急插场', 'emit'), {
            'round': 1, 'request_id': 'legacy',
        })
        self.assert_status(409, day.reader, show_action('急插场', 'hear'), {
            'round': 1, 'request_id': 'legacy', 'symbols': [1],
        })
        day.load('普通场', day.prepare())
        packet = self.emit('急插场', 'first')['packet']
        self.assert_status(409, day.studio, show_action('普通场', 'emit-packet'), {
            'request_id': 'p', 'push': 'next',
        })
        self.assert_status(409, day.reader, show_action('普通场', 'hear-packet'), {
            'packet': {**packet, 'show_id': '普通场'},
        })

    def test_bad_interruptible_load(self):
        day = self.day
        good = day.prepare(CUES)
        short = day.prepare([('N', [1]), ('E', [2])])
        wide_urgent = day.prepare([('N', [1, 2]), ('E', [2, 3])])
        extra = day.prepare([('N', [1, 2]), ('E', [2]), ('X', [3])])
        for edition in (short, wide_urgent, extra):
            with self.subTest(cues=edition['cues']):
                for desk in (day.studio, day.reader):
                    self.assert_status(409, desk, '/shows', {
                        'show_id': '坏稿', 'edition': edition, 'interruptible': True,
                    })
        for desk in (day.studio, day.reader):
            self.assert_status(400, desk, '/shows', {
                'show_id': '坏稿', 'edition': good, 'interruptible': 'yes',
            })
        self.load_interrupt('同稿', good, interruptible=True)
        self.assert_status(409, day.studio, '/shows', {
            'show_id': '同稿', 'edition': good, 'interruptible': False,
        })

    def test_book_needs_full_packets(self):
        day = self.day
        self.load_interrupt()
        first = self.emit('急插场', 'first')
        urgent = self.emit('急插场', 'urgent-one', 'urgent')
        first_read = self.hear('急插场', first)
        urgent_read = self.hear('急插场', urgent)
        self.assert_status(409, day.logbook, '/books',
                           book_request('急插场', [first, urgent], [first_read, urgent_read]))
        emissions = [first, urgent]
        readings = [first_read, urgent_read]
        for number in (3, 4):
            emissions.append(self.emit('急插场', f'next-{number}'))
            readings.append(self.hear('急插场', emissions[-1]))
            if readings[-1]['completed'] is not None:
                break
        book = day.ok(day.logbook, '/books', book_request('急插场', emissions[::-1], readings[::-1]))
        self.assertEqual([row['emission'] for row in book['packets']], emissions)
        self.assertEqual([row['reading'] for row in book['packets']], readings)
        self.assertEqual([row['sequence'] for row in book['packets']],
                         list(range(1, len(emissions) + 1)))
        if RESTART:
            self.assertEqual(book['completed'], [
                {'cue_id': 'E', 'packet_sequences': [2]},
                {'cue_id': 'N', 'packet_sequences': [3, 4]},
            ])
            self.assertEqual(book['unused_sequences'], [1])
        else:
            self.assertEqual(book['completed'], [
                {'cue_id': 'E', 'packet_sequences': [2]},
                {'cue_id': 'N', 'packet_sequences': [1, 3]},
            ])
            self.assertEqual(book['unused_sequences'], [])
        day.logbook.restart()
        day.studio.stop()
        day.reader.stop()
        self.assertEqual(day.ok(day.logbook, '/books/' + book['book_id']), book)

    def test_book_duplicate_reference(self):
        day = self.day
        self.load_interrupt()
        first = self.emit('急插场', 'first')
        urgent = self.emit('急插场', 'urgent-one', 'urgent')
        first_read = self.hear('急插场', first)
        urgent_read = self.hear('急插场', urgent)
        emissions = [first, urgent]
        readings = [first_read, urgent_read]
        for number in (3, 4):
            emissions.append(self.emit('急插场', f'next-{number}'))
            readings.append(self.hear('急插场', emissions[-1]))
            if readings[-1]['completed'] is not None:
                break
        body = book_request('急插场', emissions, readings)
        body['reading_ids'].append(first_read['receipt_id'])
        self.assert_status(409, day.logbook, '/books', body)

    def test_reader_survives_seat_restart(self):
        day = self.day
        self.load_interrupt()
        first = self.emit('急插场', 'first')
        urgent = self.emit('急插场', 'urgent-one', 'urgent')
        first_read = self.hear('急插场', first)
        day.reader.restart()
        urgent_read = self.hear('急插场', urgent)
        self.assertEqual(urgent_read['completed'], {'cue_id': 'E', 'packet_sequences': [2]})
        third = self.emit('急插场', 'next-3')
        third_read = self.hear('急插场', third)
        if RESTART:
            fourth = self.emit('急插场', 'next-4')
            third_read = self.hear('急插场', third)
            self.assertIsNone(third_read['completed'])
            fourth_read = self.hear('急插场', fourth)
            self.assertEqual(fourth_read['completed'],
                             {'cue_id': 'N', 'packet_sequences': [3, 4]})
        else:
            self.assertEqual(third_read['completed'], {'cue_id': 'N', 'packet_sequences': [1, 3]})

    def test_no_interrupt_follows_the_script(self):
        day = self.day
        self.load_interrupt()
        emissions, readings = [], []
        for index in range(1, 4):
            emission = self.emit('急插场', f'packet-{index}')
            self.assertEqual(emission['packet']['sequence'], index)
            emissions.append(emission)
            readings.append(self.hear('急插场', emission))
        self.assertEqual([e['packet']['symbol'] for e in emissions], [1, 2, 2])
        self.assertEqual([e['packet']['cue_id'] for e in emissions], ['N', 'N', 'E'])
        self.assertEqual(readings[0]['completed'], None)
        self.assertEqual(readings[1]['completed'],
                         {'cue_id': 'N', 'packet_sequences': [1, 2]})
        self.assertEqual(readings[2]['completed'],
                         {'cue_id': 'E', 'packet_sequences': [3]})
        # With no interrupt there is no restart rule to exhaust the script.
        self.assert_status(409, day.studio, show_action('急插场', 'emit-packet'), {
            'request_id': 'extra', 'push': 'urgent',
        })
        book = day.ok(day.logbook, '/books', book_request('急插场', emissions, readings))
        self.assertEqual(book['completed'], [
            {'cue_id': 'N', 'packet_sequences': [1, 2]},
            {'cue_id': 'E', 'packet_sequences': [3]},
        ])
        self.assertEqual(book['unused_sequences'], [])

    def test_rejections_do_not_advance(self):
        day = self.day
        self.load_interrupt()
        self.emit('急插场', 'first')
        self.assertEqual(self.packet_rows(day.studio), 1)
        path = show_action('急插场', 'emit-packet')
        # Same request key with another push is a conflict and must not advance.
        self.assert_status(409, day.studio, path, {'request_id': 'first', 'push': 'urgent'})
        self.assertEqual(self.packet_rows(day.studio), 1)
        # A malformed push is a field error and must not advance either.
        self.assert_status(400, day.studio, path, {'request_id': 'bad', 'push': 'sideways'})
        self.assertEqual(self.packet_rows(day.studio), 1)
        # The next legal ordinary packet still lands at sequence 2.
        self.assertEqual(self.emit('急插场', 'second')['packet']['sequence'], 2)
