"""関係表から全ての有向辺を復元し、長さ、表示とタイミングも両スタイルで確認する。"""
import json
import tempfile
import unittest
from collections import Counter
from copy import deepcopy
from pathlib import Path

from code_as_video import ROOT, check, cli, dense, review, story, styles, tables, voice
from code_as_video.cues import Continuation
from scripts.large_graph import example
from styles import table
from .test_connections import graph
from .test_dense import complete
from .test_engine import load, quiet
from .test_pages import DESIGNS
from .test_relations import screen_text
from .test_story import BOTH


def signature(edge):
    return edge['from'], edge['to'], edge.get('label')


def reconstruct(q, ids):
    for page in q['scenes']:
        for row in page['rows']:
            for value, col in zip(row['cells'], page['columns']):
                if value is not None:
                    for k in range(col['first'] - 1, col['last']):
                        yield ids[row['number'] - 1], ids[k], value or None


class Tables(unittest.TestCase):
    def verify(self, raw):
        original = deepcopy(raw)
        src = story.parse(raw)
        g = raw['scenes'][0]
        ids = [n['id'] for n in g['nodes']]
        expected = Counter(map(signature, g['edges']))
        pages = src['scenes']
        self.assertEqual(Counter(signature(e) for s in pages for e in s['edges']), expected)
        self.assertEqual([p['text'] for s in pages for p in s['phrases']], [n['text'] for n in g['nodes']])
        for i, page in enumerate(pages, 1):
            self.assertIsInstance(page, tables.Table)
            self.assertEqual(page['page'], i)
            self.assertEqual(isinstance(page, Continuation), not page['phrases'])
            self.assertLessEqual(len(page['rows']), 8)
            self.assertLessEqual(len(page['columns']), 8)
            for k, ref in page['references'].items():
                self.assertIn(i, ref['shown'])
                home = pages[ref['home'] - 1]
                self.assertIn(k, home['rows'])
                self.assertTrue(home['phrases'])
                self.assertEqual(ids[ref['number'] - 1], k)
        for name in DESIGNS:
            q = story.project(src, name)
            self.assertEqual(voice.fingerprint(src), voice.fingerprint(q))
            self.assertEqual(Counter(reconstruct(q, ids)), expected)
            self.assertEqual(check.check(q) + check.quality(q), [])
            for page in q['scenes']:
                self.assertEqual(isinstance(page, tables.More), not page['phrases'])
                for i, row in enumerate(page['rows']):
                    if page['phrases']:
                        self.assertEqual(row['at'], [i])
                    else:
                        self.assertTrue(0 < row['at'] < page.duration)
        self.assertEqual(raw, original)
        return src

    def test_both_large_inputs_reduce_pages_and_runtime(self):
        for size, count, pages, holds, limit in [(24, 553, 9, 6, 85), (64, 4096, 8, 0, 110)]:
            raw = example(size)
            self.assertEqual(len(raw['scenes'][0]['edges']), count)
            src = self.verify(raw)
            self.assertEqual(len(src['scenes']), pages)
            self.assertEqual(sum(not p['phrases'] for p in src['scenes']), holds)
            seg = check.estimate_segments(src)
            estimate = sum(x['slide_duration'] for x in seg['slides']) + voice.V['scene_gap'] * (pages - 1)
            self.assertLess(estimate, limit)
            self.assertEqual(story.parse(raw), src)
            for name in DESIGNS:
                q = story.project(src, name)
                self.assertIn('始点（行）→ 終点（列）', screen_text(q, 0))
                if size == 64:
                    self.assertIn('57–64', screen_text(q, 0))
                    self.assertIn('512本', screen_text(q, 0))
                else:
                    self.assertIn('始点は1枚目を参照', screen_text(q, 1))

    def test_nonuniform_graph_at_the_limit(self):
        raw = example(64)
        for i, e in enumerate(raw['scenes'][0]['edges']):
            e['label'] = str(i % 64)
        src = self.verify(raw)
        self.assertEqual(len(src['scenes']), 64)
        self.assertTrue(all(len(s['edges']) == 64 for s in src['scenes']))

    def test_range_cannot_swallow_a_gap_or_change_of_label(self):
        raw = complete(15, loops=True)
        edges = raw['scenes'][0]['edges']
        del edges[5]['label']
        edges[6]['label'] = '→'
        edges[9]['label'] = '≠'
        del edges[4]
        self.verify(raw)
        for size in (9, 10, 11, 12):
            raw = complete(size, loops=True)
            for edge in raw['scenes'][0]['edges']:
                del edge['label']
            self.verify(raw)

    def test_fan_in_only_and_no_outgoing_arrows(self):
        raw = graph(16, [(i, j) for i in range(8) for j in range(16)])
        src = self.verify(raw)
        self.assertFalse(src['scenes'][-1]['columns'])
        self.assertIn('接続なし', screen_text(story.project(src, 'fuda'), -1))

    def test_long_explanations_without_outgoing_arrows_keep_the_original_layout(self):
        raw = graph(16, [(i, j) for i in range(8) for j in range(16)])
        for node in raw['scenes'][0]['nodes']:
            node['text'] = 'あ' * 25
        src = story.parse(raw)
        self.assertFalse(any(isinstance(page, tables.Table) for page in src['scenes']))
        for name in DESIGNS:
            q = story.project(src, name)
            self.assertEqual(check.check(q) + check.quality(q), [])

    def test_prefer_arrows_if_a_table_would_lengthen_the_video(self):
        # 多数の空きセルを含む表は「続き」の表示時間が長くなる。
        self.assertFalse(dense._shorter([None] * 65, [dict(phrases=[1])] * 8 + [dict(phrases=[])] * 56, 64))

    def test_script_references_escaping_and_reserved_fields(self):
        raw = example(24)
        first = raw['scenes'][0]
        first['headline'] = '<img src=x>'
        first['nodes'][0]['label'] = '<i>|'
        first['nodes'][0]['detail'] = '<script>'
        first['edges'][0]['label'] = '<b>'
        src = self.verify(raw)
        for name in DESIGNS:
            q = story.project(src, name)
            seg = check.estimate_segments(q)
            html = ''.join(styles.of(q).render_scene(q, s, a, i)
                           for i, (s, a) in enumerate(zip(q['scenes'], seg['slides'])))
            for text in ('&lt;img src=x&gt;', '&lt;i&gt;|', '&lt;script&gt;', '&lt;b&gt;'):
                self.assertIn(text, html)
            self.assertNotIn('<script>', html)
            self.assertTrue(check.check(json.loads(json.dumps(q))))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'script.md'
            review.write(src, path)
            self.assertEqual(path.read_text().count(' → '), 553)
            self.assertIn('図の続き（読み上げなし）', path.read_text())
        for field in ('rows', 'columns', 'tones', 'pages'):
            with self.assertRaisesRegex(ValueError, '未知の項目'):
                story.parse(dict(raw, scenes=[dict(first, **{field: []})]))

    def test_real_size_and_time_checks(self):
        q = story.project(story.parse(example(24)), 'rakugaki')
        page = q['scenes'][0]
        seg = check.estimate_segments(q)['slides'][0]
        for key, val in [('text', 27), ('row', 65), ('header', 65), ('top', 180), ('source', 210),
                         ('margin', 120), ('value', 65)]:
            tokens = deepcopy(styles.of(q).tokens)
            tokens['table'][key] = val
            self.assertTrue(table.issues(page, seg, tokens), key)
        self.assertTrue(table.issues(page, dict(seg, slide_duration=.5), styles.of(q).tokens))
        page['count'] -= 1
        self.assertTrue(check.quality(q))

    def test_new_weather_example_and_reuse(self):
        raw = load(ROOT / 'examples/weather/video.json')
        src = self.verify(raw)
        self.assertEqual(len(src['scenes']), 2)
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp) / 'weather'
            self.assertEqual(quiet(cli.main, ['new', str(proj), '--like', 'weather'])[0], 0)
            rc, log = quiet(cli.main, ['check', str(proj), '--strict', *BOTH])
            self.assertEqual(rc, 0, log)
            self.assertIn('関係表 6行 8列、矢印66本', log)
