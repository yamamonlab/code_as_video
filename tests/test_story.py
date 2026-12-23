"""同じ工程台本を一度だけ録り、別々のデザインへ組めること。"""
import json
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from code_as_video import ROOT, check, cli, story, styles, voice
from .test_engine import load, quiet

EXAMPLE = ROOT / 'examples/process/video.json'
BOTH = ['--style', 'rakugaki', '--style', 'fuda']


class Story(unittest.TestCase):
    def setUp(self):
        self.raw = load(EXAMPLE)
        self.scene = self.raw['scenes'][0]

    def test_same_phrases_different_layout(self):
        self.scene['steps'][1]['action']['tts'] = '読み方を指定'
        original = deepcopy(self.raw)
        source = story.parse(self.raw)
        self.assertEqual(source['scenes'][0]['phrases'][2]['tts'], '読み方を指定')
        for name in ('rakugaki', 'fuda'):
            q = story.project(source, name)
            self.assertEqual(q, story.project(source, name))
            self.assertEqual(voice.fingerprint(source), voice.fingerprint(q))
            self.assertEqual(check.check(q), [])
            self.assertEqual(check.quality(q), [])
            self.assertIn('items' if name == 'fuda' else 'nodes', q['scenes'][0])
        self.assertEqual(original, self.raw)

    def test_each_size_and_multiple_scenes(self):
        for n in (2, 3, 4):
            extra = deepcopy(self.scene)
            extra['id'] = 'more'
            extra['steps'] = (extra['steps'] * 2)[:n]
            for step in extra['steps']:
                for part in step.values():
                    part.update(label='字' * 6, detail='字' * 11)
            self.raw['scenes'] = [self.scene, extra]
            for style in ('fuda', 'rakugaki'):
                q = story.project(story.parse(self.raw), style)
                self.assertEqual(check.check(q), [])
                self.assertEqual(check.quality(q), [])
                self.assertEqual(len(q['scenes'][1]['phrases']), 2 * n)

    def test_reject_malformed_or_design_specific_data(self):
        step = self.scene['steps'][0]
        for obj, key, bad in [
            (self.raw, 'format', 'story-v2'), (self.raw, 'style', 'fuda'), (self.raw, 'slug', '../x'),
            (self.raw, 'scenes', [None]), (self.raw, 'scenes', {}), (self.raw, 'scenes', []),
            (self.raw, 'scenes', [self.scene, self.scene]), (self.scene, 'id', '../escape'),
            (self.scene, 'type', 'graph'), (self.scene, 'headline', ' '), (self.scene, 'items', []),
            (self.scene, 'steps', []), (self.scene, 'steps', [step] * 5), (step, 'pos', [1, 2]),
            (step, 'result', None), (step['action'], 'tts', False), (step['action'], 'label', '字' * 7),
            (step['action'], 'detail', 'a\nb'), (step['action'], 'at', [1]), (step['action'], 'text', ''),
        ]:
            with self.subTest(key=key), patch.dict(obj, {key: bad}), self.assertRaises(ValueError):
                story.parse(self.raw)

    def test_text_is_escaped_in_each_style(self):
        self.scene['steps'][0]['result']['detail'] = '<img>'
        for name in ('rakugaki', 'fuda'):
            q = story.project(story.parse(self.raw), name)
            self.assertEqual(check.check(q), [])
            html = styles.of(q).render_scene(q, q['scenes'][0], check.estimate_segments(q)['slides'][0], 0)
            self.assertNotIn('<img>', html)
            self.assertIn('&lt;', html)

    def test_reject_unsupported_style_before_recording(self):
        with patch.object(styles.load('fuda').scenes, 'layout_process', None), self.assertRaisesRegex(ValueError, '未対応'):
            story.project(story.parse(self.raw), 'fuda')
        for bad in (['--style', '../x'], ['--style', ''], BOTH + ['--style', 'fuda']):
            with patch.object(voice, 'record') as record:
                self.assertEqual(quiet(cli.main, ['all', str(EXAMPLE.parent), *bad])[0], 1)
                record.assert_not_called()

    def test_keep_native_design(self):
        path = ROOT / 'styles/fuda/examples/kana-kanji-henkan'
        self.assertEqual(quiet(cli.main, ['check', str(path), '--style', 'rakugaki'])[0], 1)
        self.assertEqual(quiet(cli.main, ['check', str(path), '--style', 'fuda'])[0], 0)

    def test_preflight_every_style_before_voice(self):
        real = check.quality
        with tempfile.TemporaryDirectory() as tmp, patch.object(voice, 'record') as record, \
                patch.object(check, 'quality', lambda q, seg=None: ['札が重なっている'] if q['style'] == 'rakugaki' else real(q, seg)):
            (Path(tmp) / 'video.json').write_text(json.dumps(self.raw))
            rc, log = quiet(cli.main, ['all', tmp, '--style', 'fuda', '--style', 'rakugaki'])
            self.assertEqual(rc, 1)
            self.assertIn('札が重なっている', log)
            record.assert_not_called()

    def test_one_recording_separate_builds(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / 'demo'
            self.assertEqual(quiet(cli.main, ['new', str(project), '--like', 'process'])[0], 0)
            raw = load(project / 'video.json')
            self.assertEqual(raw, dict(self.raw, slug='demo'))
            self.assertTrue(voice.matches(load(project / voice.LOCK), story.parse(raw)))
            seg = check.estimate_segments(story.parse(raw))
            for name in ('rakugaki', 'fuda'):
                folder = project / 'build' / name
                (folder / 'video').mkdir(parents=True)
                for file in ('video/index.html', 'demo.mp4', 'timing.json'):
                    (folder / file).touch()
            with patch.object(voice, 'record', return_value=seg) as record, patch('code_as_video.assemble.assemble', return_value=20) as build, \
                    patch('code_as_video.render.render') as render, \
                    patch('code_as_video.look.look', return_value=False) as seen, patch.object(cli, '_frames', return_value=('sheet', 1)):
                rc, log = quiet(cli.main, ['all', str(project), '--tts', 'silent', *BOTH])
                self.assertEqual(rc, 0, log)
                record.assert_called_once()
                self.assertEqual([call.args[1] for call in build.call_args_list],
                                 [project / 'build' / name for name in ('rakugaki', 'fuda')])
                self.assertEqual((seen.call_count, render.call_count), (2, 2))
            script = (project / 'script.md').read_text()
            self.assertIn(self.scene['headline'], script)
            self.assertIn(self.scene['steps'][1]['result']['detail'], script)
            self.assertEqual(load(project / 'video.json'), raw)
