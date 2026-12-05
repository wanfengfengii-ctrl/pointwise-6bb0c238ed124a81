import hashlib
import json

from app.assets.catalog import SoundCatalog
from app.assets.versions import VersionStore
from app.editions.drafts import PreviewStore
from app.editions.payload import export_fixed_edition
from app.editions.releases import ReleaseStore
from app.editions.workbench import open_workbench
from tests.support import RadioTest


class EditionTests(RadioTest):
    def test_registration(self):
        day = self.day
        saved = day.register('开场音', [1, -2, 0])
        self.assertEqual(saved['symbols'], [1, -2, 0])
        self.assertEqual(saved['digest'], hashlib.sha256(b'[1,-2,0]').hexdigest())
        self.assertFalse(saved['retired'])
        for invalid in ([], [True], [1.5], ['1'], [None], '1', None, [[1]]):
            with self.subTest(value=invalid):
                self.assert_status(400, day.workbench, '/sounds', {'name': '非法音', 'symbols': invalid})
        self.assert_status(400, day.workbench, '/sounds', {'symbols': [1]})
        with open_workbench(day.workbench.path) as database:
            self.assertEqual(database.execute('SELECT COUNT(*) FROM sounds').fetchone()[0], 1)
            self.assertEqual(database.execute('SELECT COUNT(*) FROM sound_versions').fetchone()[0], 1)
            version = VersionStore(database).get(saved['version_id'])
            self.assertEqual(version.export(), saved)

    def test_release_freezes_sound(self):
        day = self.day
        first = day.register('开场音', [1])
        second = day.register('转场音', [2])
        preview = day.preview([('开场', first['version_id']), ('转场', second['version_id'])])
        edition = day.issue(preview)
        with open_workbench(day.workbench.path) as database:
            amended = SoundCatalog(database).revise_sound(first['sound_id'], [9])
            old = ReleaseStore(database).get(edition['edition_id'])
        self.assertEqual(amended.sound_id, first['sound_id'])
        self.assertNotEqual(amended.version_id, first['version_id'])
        self.assertEqual(export_fixed_edition(old), edition)
        self.assertEqual([cue['symbols'] for cue in edition['cues']], [[1], [2]])
        self.assertEqual([cue['cue_id'] for cue in edition['cues']], ['开场', '转场'])
        self.assertEqual([cue['version_id'] for cue in edition['cues']], [first['version_id'], second['version_id']])

    def test_version_pin(self):
        day = self.day
        first = day.register('开场音', [1])
        second = day.register('转场音', [2])
        preview = day.preview([('开场', first['version_id']), ('转场', second['version_id'])])
        with open_workbench(day.workbench.path) as database:
            changed = SoundCatalog(database).revise_sound(first['sound_id'], [9])
            previous = VersionStore(database).get(first['version_id'])
        self.assertFalse(previous.retired)
        edition = day.issue(preview)
        self.assertEqual(edition['cues'], preview['cues'])
        self.assertEqual(edition['cues'][0]['symbols'], [1])
        self.assertNotEqual(edition['cues'][0]['version_id'], changed.version_id)

    def test_retired_after_preview(self):
        day = self.day
        first = day.register('开场音', [1])
        references = [('开场', first['version_id'])]
        old = day.issue(day.preview(references))
        pending = day.preview(references)
        with open_workbench(day.workbench.path) as database:
            catalog = SoundCatalog(database)
            retired = catalog.retire_version(first['version_id'])
            self.assertEqual(catalog.retire_version(first['version_id']), retired)
            self.assertIsNone(catalog.retire_version('unknown-version'))
        self.assertTrue(retired.retired)
        self.assert_status(409, day.workbench, '/editions', {'preview_id': pending['preview_id']})
        with open_workbench(day.workbench.path) as database:
            self.assertEqual(database.execute('SELECT COUNT(*) FROM editions').fetchone()[0], 1)
            self.assertEqual(export_fixed_edition(ReleaseStore(database).get(old['edition_id'])), old)
        day.workbench.stop()
        day.load('旧场', old)
        emission, reading = day.transfer('旧场', 1)
        self.assertEqual(emission['symbols'], [1])
        self.assertEqual(reading['cue_id'], '开场')

    def test_reopen_prepare(self):
        day = self.day
        first = day.register('用户开场音', [4])
        original_preview = day.preview([('开场', first['version_id'])])
        original = day.issue(original_preview)
        with open_workbench(day.workbench.path) as database:
            catalog = SoundCatalog(database)
            changed = catalog.revise_sound(first['sound_id'], [9, 0])
            catalog.retire_version(first['version_id'])
        day.workbench.restart()
        for _ in range(2):
            with open_workbench(day.workbench.path) as database:
                store = VersionStore(database)
                self.assertEqual(store.get(changed.version_id), changed)
                self.assertTrue(store.get(first['version_id']).retired)
                self.assertEqual(store.get(first['version_id']).digest, first['digest'])
                self.assertEqual(PreviewStore(database).get(original_preview['preview_id']).export(), original_preview)
                self.assertEqual(export_fixed_edition(ReleaseStore(database).get(original['edition_id'])), original)
        self.assert_status(409, day.workbench, '/editions', {'preview_id': original_preview['preview_id']})
        new = day.issue(day.preview([('开场', changed.version_id)]))
        self.assertEqual(new['cues'][0]['symbols'], [9, 0])

    def test_duplicate_sounds(self):
        day = self.day
        inputs = [('甲', [1]), ('宽音', [1, 2]), ('乙', [3]), ('丙', [1]), ('丁', [3])]
        references = [(cue_id, day.register(cue_id, symbols)['version_id']) for cue_id, symbols in inputs]
        self.assertEqual(len({version_id for _, version_id in references}), 5)
        preview = day.preview(references)
        actual = {
            'symbols': [cue['symbols'] for cue in preview['cues']],
            'problem_cue_ids': preview['problem_cue_ids'],
        }
        expected = {'symbols': [[1], [1, 2], [3], [1], [3]], 'problem_cue_ids': ['甲', '乙', '丙', '丁']}
        self.assertEqual(actual, expected)
        self.assertEqual([cue['round'] for cue in preview['cues']], [1, 2, 3, 4, 5])
        status, error = day.workbench.request('/editions', {'preview_id': preview['preview_id']})
        self.assertEqual(status, 409, error)
        with open_workbench(day.workbench.path) as database:
            count = database.execute('SELECT COUNT(*) FROM editions').fetchone()[0]
        self.assertEqual(count, 0)
        print('POINTWISE_SCENARIO ' + json.dumps({
            'case_id': 'v2.duplicate_values', 'input': inputs,
            'expected': expected, 'actual': actual,
            'downstream_expected': {'status': 409, 'editions': 0},
            'downstream_actual': {'status': status, 'editions': count},
            'code_paths': ['app/editions/check.py', 'app/editions/releases.py'],
            'oracle': '手工比较完整整数串。第1、4条同为[1]，第3、5条同为[3]，第2条独立。',
        }, ensure_ascii=False))

    def test_unknown_version(self):
        day = self.day
        self.assert_status(404, day.workbench, '/previews', {
            'cues': [{'cue_id': '开场', 'version_id': 'unknown-version'}],
        })
        self.assert_status(404, day.workbench, '/editions', {'preview_id': 'unknown-preview'})
        with open_workbench(day.workbench.path) as database:
            self.assertEqual(database.execute('SELECT COUNT(*) FROM previews').fetchone()[0], 0)
            self.assertEqual(database.execute('SELECT COUNT(*) FROM editions').fetchone()[0], 0)

    def test_bad_draft(self):
        day = self.day
        version_id = day.register('开场音', [1])['version_id']
        valid = {'cue_id': '开场', 'version_id': version_id}
        invalid = ({}, {'cues': []}, {'cues': '开场'}, {'cues': [None]}, {'cues': [valid, valid]},
                   {'cues': [{'cue_id': '开场'}]}, {'cues': [{'cue_id': 7, 'version_id': version_id}]})
        for document in invalid:
            with self.subTest(document=document):
                self.assert_status(400, day.workbench, '/previews', document)
        self.assert_status(400, day.workbench, '/editions', {})
        with open_workbench(day.workbench.path) as database:
            self.assertEqual(database.execute('SELECT COUNT(*) FROM previews').fetchone()[0], 0)
