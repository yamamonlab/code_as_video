"""共通台本で循環・段を飛び越す線を扱えること。"""
import json
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from code_as_video import ROOT, check, cli, relations, routes, story, styles, voice
from .test_engine import load, quiet
from .test_relations import screen_text
from .test_story import BOTH

EXAMPLE = ROOT / 'examples/feedback/video.json'


def arrows(scene):
    if 'edges' in scene:
        return scene['edges']
    return [it for it in scene['items'] if it['type'] == 'arrow']


def points(edge):
    if 'points' in edge:
        return edge['points']
    return [edge['from'], *edge['via'], edge['to']]


class Feedback(unittest.TestCase):
    def setUp(self):
        self.raw = load(EXAMPLE)
        self.g = self.raw['scenes'][0]
        self.edges = self.g['edges']

    def test_directions_cues_and_labels(self):
        original = deepcopy(self.raw)
        src = story.parse(self.raw)
        layers = src['scenes'][0]['layers']
        self.assertEqual(layers, (('edit',), ('voice',), ('build',), ('picture', 'sound'), ('finish',)))
        self.assertEqual(relations.detours(layers, self.edges), {2: 'skip', 5: 'back'})
        lock = load(EXAMPLE.parent / voice.LOCK)
        for axis, name in enumerate(('rakugaki', 'fuda')):
            q = story.project(src, name)
            self.assertEqual(q, story.project(src, name))
            self.assertEqual(check.check(q), [])
            self.assertEqual(check.quality(q), [])
            self.assertEqual(check.quality(q, lock), [])
            self.assertTrue(voice.matches(lock, q))
            sc = q['scenes'][0]
            edges = arrows(sc)
            self.assertEqual([e['at'] for e in edges], [[1], [2], [2], [3], [4], [4], [5], [5]])
            self.assertEqual([i for i, e in enumerate(edges) if 'via' in e or 'points' in e], [2, 5])
            skip, back = points(edges[2]), points(edges[5])
            self.assertTrue(check.orthogonal(skip) and check.orthogonal(back))
            self.assertLess(skip[0][axis], skip[-1][axis])
            self.assertGreater(back[0][axis], back[-1][axis])
            self.assertEqual(skip[0][axis], back[-1][axis])
            self.assertLess(skip[1][1-axis], skip[0][1-axis])
            self.assertGreater(back[1][1-axis], back[0][1-axis])
            html = styles.of(q).render_scene(q, sc, lock['slides'][0], 0)
            for e in (edges[2], edges[5]):
                path = points(e)
                if axis == 0:
                    self.assertIn('M' + ' L'.join(f'{x:.0f} {y:.0f}' for x, y in path), html)
                else:
                    self.assertIn(f'L {path[-1][0]:.0f} {path[-1][1]:.0f}"', html)
            diagram = screen_text(q, 0)
            for label in ('再利用', '再修正'):
                self.assertIn(label, diagram)
        self.assertEqual(self.raw, original)

    def test_reverse_self_and_bidirectional(self):
        src = story.parse(self.raw)
        self.edges.extend([{'from': 'voice', 'to': 'edit', 'label': '戻す'},
                           {'from': 'edit', 'to': 'edit', 'label': '確認'}])
        extended = story.parse(self.raw)
        self.assertEqual(voice.fingerprint(src), voice.fingerprint(extended))
        for name in ('rakugaki', 'fuda'):
            q = story.project(extended, name)
            self.assertEqual(check.check(q), [])
            self.assertEqual(check.quality(q), [])
            edges = arrows(q['scenes'][0])
            reverse, loop = edges[-2:]
            self.assertEqual([reverse['at'], loop['at']], [[1], [0]])
            self.assertNotEqual(points(loop)[0], points(loop)[-1])
            self.assertNotEqual(points(reverse), points(edges[5]))
        self.g['nodes'].reverse()
        flipped = story.parse(self.raw)
        self.assertEqual(flipped['scenes'][0]['phrases'][0]['text'], self.g['nodes'][0]['text'])
        for name in ('rakugaki', 'fuda'):
            edges = arrows(story.project(flipped, name)['scenes'][0])
            self.assertEqual(edges[5]['at'], [5])

    def test_two_cycles_fit_in_five_levels(self):
        self.edges.append({'from': 'sound', 'to': 'build', 'label': '調整'})
        src = story.parse(self.raw)
        layers = src['scenes'][0]['layers']
        self.assertEqual(len(layers), 5)
        self.assertEqual(relations.detours(layers, self.edges), {2: 'skip', 5: 'back', 8: 'back'})
        for name in ('rakugaki', 'fuda'):
            q = story.project(src, name)
            self.assertEqual(check.check(q), [])
            self.assertEqual(check.quality(q), [])

    def test_alternative_order_keeps_four_neighbors_within_width(self):
        self.g['nodes'] = self.g['nodes'][:5]
        ids = [n['id'] for n in self.g['nodes']]
        self.g['edges'] = [{'from': ids[a], 'to': ids[b]} for a, b in [(0, 1), (2, 0), (0, 3), (0, 4), (0, 2)]]
        # 最短距離だけで置くと、中心以外の4個が同じ段になる。
        for node in self.g['nodes']:
            node['text'] = '確認する。'
        # 小さな図のため、40要素を満たす既存の場面と組み合わせて全体の品質を検査する。
        self.raw['scenes'].append(dict(load(EXAMPLE)['scenes'][0], id='second'))
        src = story.parse(self.raw)
        layers = src['scenes'][0]['layers']
        self.assertEqual(sorted(k for row in layers for k in row), sorted(ids))
        self.assertLessEqual(len(layers), 5)
        self.assertLessEqual(max(map(len, layers)), 3)
        for name in ('rakugaki', 'fuda'):
            q = story.project(src, name)
            self.assertEqual(check.check(q), [])
            self.assertEqual(check.quality(q), [])

    def test_six_mutually_connected_nodes_need_more_than_five_levels(self):
        ids = [n['id'] for n in self.g['nodes']]
        self.g['edges'] = [{'from': a, 'to': b} for a in ids for b in ids if a != b]
        # 6段のままでは置けない。各項目に出入りする線を分けて表示する。
        with self.assertRaisesRegex(relations.NoRoom, '5段'):
            relations.layers(ids, self.g['edges'], 'graph')
        pages = story.parse(self.raw)['scenes']
        self.assertGreater(len(pages), 1)
        self.assertCountEqual([e for p in pages for e in p['edges']], self.g['edges'])

    def test_skip_only_and_ring(self):
        self.g['nodes'] = self.g['nodes'][:3]
        for end, kind in [({'from': 'build', 'to': 'edit'}, 'back'), (self.edges[2], 'skip')]:
            self.g['edges'] = [*self.edges[:2], end]
            src = story.parse(self.raw)
            self.assertEqual(relations.detours(src['scenes'][0]['layers'], self.g['edges']), {2: kind})
            for name in ('rakugaki', 'fuda'):
                sc = story.project(src, name)['scenes'][0]
                self.assertTrue(check.orthogonal(points(arrows(sc)[2])))

    def test_path_inputs(self):
        self.edges[2]['label'] = '<i>'
        src = story.parse(self.raw)
        for name, field in [('rakugaki', 'points'), ('fuda', 'via')]:
            q = story.project(src, name)
            sc = q['scenes'][0]
            edge = arrows(sc)[2]
            html = styles.of(q).render_scene(q, sc, check.estimate_segments(q)['slides'][0], 0)
            self.assertIn('&lt;', html)
            self.assertNotIn('<i>', html)
            for value in (None, [1], [], [[1, 1]] * 4, [[1, 1], [2, 2], [3, 3], [4, 4]]):
                with self.subTest(name=name, value=value), patch.dict(edge, {field: value}):
                    self.assertTrue(check.check(q))
            for value in (float('inf'), float('nan'), True, 10 ** 400, '0;display:none', {}):
                bad = deepcopy(edge[field])
                bad[0][0] = value
                with patch.dict(edge, {field: bad}):
                    self.assertTrue(check.check(q))
            with patch.dict(edge, bend=0):
                self.assertTrue(check.check(q))
            if name == 'rakugaki':
                with patch.dict(edge, label_pos=[True, 1]):
                    self.assertTrue(check.check(q))

    def test_path_obstacles_and_screen(self):
        self.assertTrue(routes.hits([[4, 8], [4, 0], [10, 0]], (3, 1, 6, 2)))
        self.assertFalse(routes.hits([[4, 8], [4, 0], [10, 0]], (6, 2, 7, 4)))
        q = story.project(story.parse(self.raw), 'fuda')
        arrow = arrows(q['scenes'][0])[2]
        for x, error in [(960, '横切っている'), (-10, '画面外')]:
            with patch.dict(arrow, via=[[x, y] for _, y in arrow['via']]):
                self.assertEqual(check.check(q), [])
                self.assertIn(error, str(check.quality(q)))

    def test_new_script_and_dense_labels_before_recording(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / 'review'
            self.assertEqual(quiet(cli.main, ['new', str(project), '--like', 'feedback'])[0], 0)
            self.assertEqual(load(project / voice.LOCK), load(EXAMPLE.parent / voice.LOCK))
            self.assertEqual(quiet(cli.main, ['check', str(project), '--strict', *BOTH])[0], 0)
            self.assertEqual(quiet(cli.main, ['script', str(project)])[0], 0)
            md = (project / 'script.md').read_text()
            self.assertIn('台本の修正 ─ 再利用 → 組み立て', md)
            self.assertIn('音声の確認 ─ 再修正 → 台本の修正', md)
            ids = ['edit', 'voice', 'build', 'sound', 'finish']
            used = {(e['from'], e['to']) for e in self.edges}
            self.edges.extend({'from': a, 'to': b, 'label': '確認'} for a in ids for b in ids if (a, b) not in used)
            (project / 'video.json').write_text(json.dumps(self.raw))
            rc, log = quiet(cli.main, ['check', str(project), '--strict', *BOTH])
            self.assertEqual(rc, 0, log)
            self.assertIn('自動分割', log)
            # 分割によって矢印のラベルの長さ制限が回避されることはない。
            self.edges[-1]['label'] = '確認する'
            (project / 'video.json').write_text(json.dumps(self.raw))
            with patch.object(voice, 'record') as record:
                rc, log = quiet(cli.main, ['all', str(project), '--tts', 'silent', *BOTH])
                self.assertEqual(rc, 1)
                self.assertIn('3字以内', log)
                record.assert_not_called()
