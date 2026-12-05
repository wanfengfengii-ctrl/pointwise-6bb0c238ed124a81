import json
from pathlib import Path
from tempfile import TemporaryDirectory

from app.assets.catalog import SoundCatalog
from app.editions.workbench import open_workbench
from tests.support import RadioDay, book_request


def require_equal(actual, expected, operation):
    if actual != expected:
        raise AssertionError(f'{operation}: expected {expected!r}, got {actual!r}')


def main():
    fixture = Path(__file__).with_name('samples') / 'sounds.json'
    samples = json.loads(fixture.read_text(encoding='utf-8'))
    expected = [
        {'round': 1, 'cue_id': '开场', 'symbols': [1]},
        {'round': 2, 'cue_id': '转场', 'symbols': [2]},
    ]
    with TemporaryDirectory() as directory, RadioDay(Path(directory)) as day:
        versions = [day.register(sample['name'], sample['symbols']) for sample in samples]
        cues = [(sample['cue_id'], version['version_id']) for sample, version in zip(samples, versions)]
        preview = day.preview(cues)
        require_equal(preview['problem_cue_ids'], [], '预检没有重音')
        edition = day.issue(preview)
        with open_workbench(day.workbench.path) as database:
            SoundCatalog(database).revise_sound(versions[0]['sound_id'], [9])
        show_id = '晚间现场'
        day.load(show_id, edition)
        day.workbench.stop()
        emissions, readings = day.perform(show_id, 2)
        actual = [
            {'round': reading['round'], 'cue_id': reading['cue_id'], 'symbols': emission['symbols']}
            for emission, reading in zip(emissions, readings)
        ]
        require_equal(actual, expected, '原音和译读按原稿完成')
        require_equal([receipt['symbols'] for receipt in readings], [[1], [2]], '口述席实收符号')
        for desk, receipts in ((day.studio, emissions), (day.reader, readings)):
            for receipt in receipts:
                require_equal(day.ok(desk, '/receipts/' + receipt['receipt_id']), receipt, '复领本席原执')
        sealed = day.ok(day.logbook, '/books', book_request(show_id, emissions[::-1], readings[::-1]))
        day.studio.stop()
        day.reader.stop()
        day.logbook.restart()
        historical = day.ok(day.logbook, '/books/' + sealed['book_id'])
        require_equal(historical, sealed, '两席停机后的原册复领')
        require_equal(historical['edition_id'], edition['edition_id'], '册内原版')
        require_equal([row['emission'] for row in historical['rounds']], emissions, '册内实发原执')
        require_equal([row['reading'] for row in historical['rounds']], readings, '册内实收原执')
        observed_book = {
            'rounds': [row['round'] for row in historical['rounds']],
            'references_match': all(
                row['emission_ref'] == emission['receipt_id'] and row['reading_ref'] == reading['receipt_id']
                for row, emission, reading in zip(historical['rounds'], emissions, readings)
            ),
        }
        expected_book = {'rounds': [1, 2], 'references_match': True}
        require_equal(observed_book, expected_book, '册内轮序与双席出处')
        print('POINTWISE_SCENARIO ' + json.dumps({
            'case_id': 'v3', 'input': samples,
            'expected': expected, 'actual': actual,
            'downstream_expected': expected_book, 'downstream_actual': observed_book,
            'code_paths': ['app/editions/releases.py', 'app/studio/emit.py', 'app/reader/decode.py',
                           'app/logbook/intake.py', 'app/logbook/reconcile.py'],
            'oracle': '从固定稿手工读出开场[1]、转场[2]，对比独立实收译读和实际回执号。',
        }, ensure_ascii=False))
        print(json.dumps(historical, ensure_ascii=False))


if __name__ == '__main__':
    main()
