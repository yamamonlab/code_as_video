"""密集図の方向・続きの無音・読み上げ時刻・実際の線分を検査する。"""
import json
import tempfile
import unittest
import wave
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from code_as_video import ROOT, check, cli, dense, pages, relations, routes, story, voice
from code_as_video.cues import Continuation
from .test_connections import graph
from .test_engine import load, quiet
from .test_feedback import arrows
from .test_pages import DESIGNS
from .test_relations import screen_text
from .test_story import BOTH

EXAMPLE = ROOT / 'examples/dense/video.json'


def complete(n, loops=False):
    return graph(n, [(a, b) for a in range(n) for b in range(n) if loops or a != b])


def project_and_count(src, name):
    route = routes.route
    counts = []

    def measure(*args, **kwargs):
        paths = route(*args, **kwargs)
        before = kwargs['straight']
        after = {**before, **{i: line for i, (line, _) in paths.items()}}
        counts.append((len(list(routes.intersections(before))), len(list(routes.intersections(after)))))
        return paths

    with patch.object(routes, 'route', measure):
        q = story.project(src, name)
    return q, [sum(nums) for nums in zip(*counts)]


class Dense(unittest.TestCase):
    def verify(self, raw):
        original = deepcopy(raw)
        src = story.parse(raw)
        g, scenes = raw['scenes'][0], src['scenes']
        self.assertEqual([p['text'] for sc in scenes for p in sc['phrases']], [n['text'] for n in g['nodes']])
        self.assertCountEqual([e for sc in scenes for e in sc['edges']], g['edges'])
        self.assertEqual(len({sc['id'].lower() for sc in scenes}), len(scenes))
        for name in DESIGNS:
            q, counts = project_and_count(src, name)
            self.assertEqual(counts[-1], 0)
            self.assertEqual(check.check(q) + check.quality(q), [])
            self.assertEqual(voice.fingerprint(q), voice.fingerprint(src))
            for page, scene in zip(scenes, q['scenes']):
                self.assertEqual(isinstance(scene, Continuation), not page['phrases'])
                keys = [n['id'] for n in page['nodes']]
                self.assertTrue(all(e['from'] in keys and e['to'] in keys for e in page['edges']))
                self.assertLessEqual(len(keys), 9)
                self.assertLessEqual(max(map(len, page['layers'])), 3)
                home = page['references'][page['focus']]['home']
                if isinstance(page, Continuation):
                    self.assertLess(home, page['page'])
                    self.assertIn('続き', page['headline'])
                    self.assertNotIn('slot_at', str(scene))
                else:
                    self.assertEqual(home, page['page'])
                    self.assertEqual(keys[page['carry']], page['focus'])
                links = arrows(scene)
                self.assertEqual(len(links), len(page['edges']))
                for e, link in zip(page['edges'], links):
                    if page['phrases']:
                        self.assertEqual(link['at'], [0])
                    else:
                        self.assertTrue(0 < link['at'] < page.duration)
                    if name == 'rakugaki':
                        self.assertEqual((link['from'], link['to'], link.get('label')),
                                         (e['from'], e['to'], e.get('label')))
                    elif e['from'] != e['to']:
                        self.assertLess(link['from'][1], link['to'][1])
        self.assertEqual(original, raw)
        return src

    def test_complete_and_one_way(self):
        for raw in (complete(6), graph(10, [(i, j) for i in range(10) for j in range(i)]),
                    graph(16, [(i, j) for i in range(8) for j in range(8, 16)])):
            self.verify(raw)

    def test_self_loops_and_long_labels(self):
        raw = complete(6, loops=True)
        for n in raw['scenes'][0]['nodes']:
            n.update(label='確認する項目', detail='すべての文字を見せる')
        for e in raw['scenes'][0]['edges']:
            e.update(label='確認用')
        self.verify(raw)

    def test_four_by_four_uses_upper_and_lower_margins(self):
        raw = graph(8, [(i, j) for i in range(4) for j in range(4, 8)])
        for e in raw['scenes'][0]['edges']:
            del e['label']
        src = story.parse(raw)
        self.assertEqual(len(src['scenes']), 4)
        for name in DESIGNS:
            q, counts = project_and_count(src, name)
            self.assertEqual(counts, [2, 0])
            self.assertEqual(check.quality(q), [])

    def test_split_complete_three_by_three_to_avoid_unavoidable_crossings(self):
        for a, b in ((3, 3), (3, 10), (10, 3)):
            raw = graph(a + b, [(i, j) for i in range(a) for j in range(a, a + b)])
            for e in raw['scenes'][0]['edges']:
                del e['label']
            q = story.parse(raw)
            self.assertGreater(len(q['scenes']), 1)
            self.assertCountEqual([e for p in q['scenes'] for e in p['edges']], raw['scenes'][0]['edges'])
            for name in DESIGNS:
                doc, counts = project_and_count(q, name)
                self.assertEqual(counts[-1], 0)
                self.assertEqual(check.quality(doc), [])

    def test_example_lock_and_script(self):
        raw = load(EXAMPLE)
        src = self.verify(raw)
        self.assertEqual(story.parse(raw), src)
        self.assertEqual([s['page'] for s in src['scenes'] if not s['phrases']], [3, 6, 9])
        lock = load(EXAMPLE.parent / voice.LOCK)
        for name in DESIGNS:
            q = story.project(src, name)
            self.assertTrue(voice.matches(lock, q))
            self.assertEqual(check.quality(q, lock), [])
            seen = screen_text(q, 2)
            for term in ('続き 3/10', '02 森の島', '再掲・2枚目', '予告・10枚目', '木立'):
                self.assertIn(term, seen)
            self.assertNotIn('ほかの六つ', seen)
        lock['slides'][2]['slide_duration'] = .2
        self.assertFalse(voice.matches(lock, src))
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp) / 'demo'
            self.assertEqual(quiet(cli.main, ['new', str(proj), '--like', 'dense'])[0], 0)
            self.assertEqual(quiet(cli.main, ['check', str(proj), '--strict', *BOTH])[0], 0)
            rc, msg = quiet(cli.main, ['script', str(proj)])
            self.assertEqual(rc, 0)
            self.assertEqual(msg.count('図の続き（無音）'), 3)
            md = (proj / 'script.md').read_text()
            self.assertEqual(md.count(' → '), 42)
            self.assertEqual(md.count('図の続き（読み上げなし）'), 3)
            self.assertEqual(md.count('ほかの六つ'), 1)

    def test_silence_has_no_tts_and_cannot_be_authored(self):
        sample = Continuation(id='pause', phrases=[])
        q = dict(slug='demo', title='続き', scenes=[sample])
        self.assertFalse(check.base(q))
        self.assertTrue(check.base(json.loads(json.dumps(q))))
        with tempfile.TemporaryDirectory() as tmp:
            class NoSpeech:
                name = 'test'

                def synth(self, *_):
                    raise AssertionError('図の続きで音声合成を呼んだ')

            seg = voice.record(q, tmp, NoSpeech())
            self.assertTrue(voice.matches(seg, q))
            slide = seg['slides'][0]
            self.assertEqual(slide['phrases'], [])
            self.assertEqual(slide['slide_duration'], check.estimate_segments(q)['slides'][0]['slide_duration'])
            with wave.open(str(Path(tmp) / slide['file']), 'rb') as wav:
                self.assertEqual(wav.getnframes(), round(wav.getframerate() * sample.duration))
                self.assertFalse(any(wav.readframes(wav.getnframes())))
        raw = complete(6)
        raw['scenes'][0]['focus'] = 'n0'
        with self.assertRaisesRegex(ValueError, '未知の項目'):
            story.parse(raw)

    def test_subdivide_only_the_failing_group(self):
        raw = complete(6)
        indices = {n['id']: i for i, n in enumerate(raw['scenes'][0]['nodes'])}
        g = story._graph(raw['scenes'][0], 'test')

        def small(page):
            if page['focus'] == 'n0' and len(page['edges']) > 3:
                raise relations.NoRoom('余白')
            pages._check_fit(page)

        result = dense.split(g, indices, small)
        self.assertEqual(len(result), 7)
        self.assertIsInstance(result[1], Continuation)
        self.assertEqual(result[1]['references']['n0']['home'], 1)
        self.assertCountEqual([e for page in result for e in page['edges']], g['edges'])

    def test_individual_arrow_fallback_at_the_limit(self):
        raw = complete(64, loops=True)
        # 関係表に切り替えられない場合も、元の1画面7本までの分割をそのまま通す。
        with patch.object(dense, '_shorter', return_value=False):
            src = story.parse(raw)['scenes']
        self.assertEqual([p['text'] for page in src for p in page['phrases']],
                         [n['text'] for n in raw['scenes'][0]['nodes']])
        self.assertCountEqual([(e['from'], e['to'], e['label']) for page in src for e in page['edges']],
                              [(e['from'], e['to'], e['label']) for e in raw['scenes'][0]['edges']])
        self.assertTrue(all(1 <= len(page['edges']) <= 7 for page in src))

    def test_large_graph_and_contact_sheets_are_bounded(self):
        raw = complete(64, loops=True)
        indices = {n['id']: i for i, n in enumerate(raw['scenes'][0]['nodes'])}
        groups = list(dense._groups(raw['scenes'][0], indices))
        self.assertEqual(sum(speak for _, _, speak in groups), 64)
        self.assertEqual(sum(len(edges) for _, edges, _ in groups), 4096)
        self.assertLessEqual(max(len(edges) for _, edges, _ in groups), 7)
        with tempfile.TemporaryDirectory() as tmp:
            build = Path(tmp)
            times = [dict(id=f'page{i}', start=i * 3, duration=3) for i in range(25)]
            (build / 'timing.json').write_text(json.dumps(dict(slides=times)))
            with patch('code_as_video.cli.subprocess.check_call') as run:
                sheets = cli._frames(build, 'demo')
            self.assertEqual([p.name for p in sheets], ['sheet.png', 'sheet_2.png', 'sheet_3.png'])
            self.assertEqual([cmd.args[0].count('-i') for cmd in run.call_args_list[-3:]], [24, 24, 2])

    def test_shorter_rerun_removes_only_obsolete_sheets_after_success(self):
        with tempfile.TemporaryDirectory() as tmp:
            build = Path(tmp)
            times = [dict(id=f'page{i}', start=i * 3, duration=3) for i in range(25)]
            timing = build / 'timing.json'
            timing.write_text(json.dumps(dict(slides=times)))
            with patch('code_as_video.cli.subprocess.check_call', side_effect=lambda cmd: Path(cmd[-1]).touch()):
                sheets = cli._frames(build, 'demo')
                out = build / 'frames'
                extras = [out / n for n in ('sheet_notes.png', 'sheet_2_mid.png', 'sheet_04.png')]
                for path in extras:
                    path.touch()
                timing.write_text(json.dumps(dict(slides=times[:1])))
                with patch('code_as_video.cli.subprocess.check_call', side_effect=OSError):
                    with self.assertRaises(OSError):
                        cli._frames(build, 'demo')
                self.assertTrue(all(s.exists() for s in sheets))
                self.assertEqual(cli._frames(build, 'demo'), sheets[:1])
                self.assertTrue(all(s.is_file() for s in [sheets[0], *extras]))
                self.assertFalse(any(s.exists() for s in sheets[1:]))

    def test_frames_reject_external_paths_and_symlinks(self):
        with tempfile.TemporaryDirectory() as tmp, patch('code_as_video.cli.subprocess.check_call') as run:
            proj = Path(tmp) / 'demo'
            self.assertEqual(quiet(cli.main, ['new', str(proj), '--like', 'dense'])[0], 0)
            build = proj / 'build/rakugaki'
            build.mkdir(parents=True)
            (build / 'demo.mp4').touch()
            timing = build / 'timing.json'
            timing.write_text(json.dumps(dict(slides=[dict(id='../outside', start=0, duration=3)])))
            rc, msg = quiet(cli.main, ['frames', str(proj), '--style', 'rakugaki'])
            self.assertEqual(rc, 1)
            self.assertIn('timing.json', msg)
            timing.write_text(json.dumps(dict(slides=[dict(id='post', start=0, duration=3)])))
            out = build / 'frames'
            (out / 'post_mid.png').symlink_to(proj / 'video.json')
            with self.assertRaisesRegex(ValueError, 'シンボリックリンク'):
                cli._frames(build, 'demo')
            out.rename(build / 'original')
            out.symlink_to(build / 'original', target_is_directory=True)
            with self.assertRaisesRegex(ValueError, 'シンボリックリンク'):
                cli._frames(build, 'demo')
            run.assert_not_called()
