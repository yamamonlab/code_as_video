"""文中の順序・繰り返し・分割・実測時刻と、両スタイルの出力を照合する。"""
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

from code_as_video import ROOT, check, cli, highlights, sequence, story, voice
from scripts.large_graph import itinerary
from .test_dense import complete
from .test_engine import load, quiet
from .test_highlights import mark, pair, render
from .test_pages import DESIGNS, chain
from .test_story import BOTH


def ordered(raw):
    return mark(raw, 'sequence')


def times(q, i=0, seg=None):
    slide = (seg or check.estimate_segments(q))['slides'][i]
    return list(highlights.timed(q['scenes'][i], slide))


class Sequence(unittest.TestCase):
    def test_alias_input(self):
        for value in ([], 'a', None, {}, [None], [True], [[]], [' '], [' a'], ['a\n'],
                      ['a', 'a'], ['項目0'], ['長' * 41], [str(i) for i in range(17)]):
            raw = chain(2)
            raw['scenes'][0]['nodes'][0]['aliases'] = value
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, 'aliases'):
                ordered(raw)

    def test_longest_literal_and_ambiguous_names(self):
        nodes = chain(11)['scenes'][0]['nodes']
        nodes[1]['aliases'] = ['共通', 'A.+', '窓口']
        nodes[2]['aliases'] = ['共通', '総合窓口', '窓口B']
        nodes[0]['text'] = '項目10、総合窓口、A.+、共通、窓口B、窓口'
        self.assertEqual([k for _, k in sequence.mentions(nodes)['n0']], ['n10', 'n2', 'n1', 'n2', 'n1'])
        nodes[0]['text'] = 'AAA、共通'
        self.assertEqual(sequence.mentions(nodes)['n0'], [])

    def test_graph_repeated_nodes_and_edges_start_before_own_phrase(self):
        raw = chain(3)
        sc = raw['scenes'][0]
        sc['edges'].append(pair('n0', 'n2'))
        sc['nodes'][0]['text'] = '最初に受付へ、その次に端末へ、もう一度受付に戻ります。'
        sc['nodes'][1]['aliases'] = ['受付']
        sc['nodes'][2]['aliases'] = ['端末']
        src = mark(raw, 'auto')
        for name in DESIGNS:
            q = story.project(src, name)
            spans = [m for m in times(q) if m['cue'] == 0]
            self.assertEqual([m['node'] for m in spans[::2]], ['n1', 'n2', 'n1'])
            self.assertEqual([m['edge'] for m in spans[1::2]], [0, 2, 0])
            self.assertEqual([m['start'] for m in spans[::2]], [m['start'] for m in spans[1::2]])
            scene = q['scenes'][0]
            edges = scene.get('edges') or [it for it in scene['items'] if it['type'] == 'arrow']
            self.assertEqual(edges[2]['at'], [0])
            html = render(q, 0)
            self.assertIn('animation-name:hl-stroke,hl-stroke;', html)
            self.assertIn('animation-name:hl-show,hl-show,hl-show;', html)
            self.assertEqual(html.count('data-edge="0"'), 1)
            self.assertEqual(html.count('data-node="n1"'), 1)

    def test_chain_and_self_loop(self):
        raw = chain(3)
        sc = raw['scenes'][0]
        sc['nodes'][0]['text'] = '項目0から項目0へ、項目1から項目2へ。'
        sc['edges'].append(pair('n0', 'n0'))
        marks = ordered(raw)['scenes'][0]['highlights']
        self.assertEqual([m['edge'] for m in marks if 'edge' in m], [2, 0, 1])

    def test_example_with_recorded_offsets_and_merge(self):
        path = ROOT / 'examples/sequence'
        raw = load(path / 'video.json')
        before = deepcopy(raw)
        src = story.parse(raw)
        self.assertEqual(raw, before)
        seg = load(path / 'voice.lock.json')
        for name in DESIGNS:
            q = story.project(src, name)
            self.assertTrue(voice.matches(seg, q))
            self.assertEqual(check.quality(q, seg), [])
            group = [m for m in times(q, seg=seg) if m['cue'] == 5]
            self.assertEqual([m['node'] for m in group if 'node' in m], ['picture', 'sound', 'finish'])
            self.assertEqual([m['from'] for m in group if 'edge' in m], ['picture', 'sound'])
            self.assertEqual([m['start'] for m in group], sorted(m['start'] for m in group))
            self.assertTrue(all(m['duration'] >= .59999 for m in group))

    def test_table_replay_merged_column_and_proportional_time(self):
        raw = load(ROOT / 'examples/weather/video.json')
        nodes = raw['scenes'][0]['nodes']
        nodes[0]['text'] = 'まず山頂、しばらく待ってから谷、また山頂へ。'
        nodes[11]['aliases'] = ['山頂']
        nodes[10]['aliases'] = ['谷']
        before = story.parse(raw)
        src = ordered(raw)
        self.assertEqual(voice.fingerprint(src), voice.fingerprint(before))
        self.assertEqual(check.estimate_segments(src), check.estimate_segments(before))
        for name in DESIGNS:
            q = story.project(src, name)
            seg = check.estimate_segments(q)
            phrase = seg['slides'][0]['phrases'][0]
            cells = [m for m in times(q) if m['cue'] == 0]
            self.assertEqual([m['number'] for m in cells], [12, 11, 12])
            self.assertEqual(len({m['col'] for m in cells}), 1)
            self.assertAlmostEqual(cells[1]['start'], phrase['offset'] + phrase['duration'] *
                                   phrase['text'].index('谷') / len(phrase['text']))
            html = render(q, 0)
            self.assertEqual(html.count('data-source="01" data-target="12"'), 2)
            self.assertIn('→ 11</small>', html)
            seg['slides'][0]['phrases'][1]['offset'] = 1.5
            self.assertIn('0.6秒', ' '.join(check.quality(q, seg)))

    def test_continuation_preserves_order_and_4096_relations(self):
        raw = itinerary()
        src = story.parse(raw)
        self.assertEqual(len(src['scenes']), 16)
        self.assertEqual(sum(len(p['edges']) for p in src['scenes']), 4096)
        for name in DESIGNS:
            q = story.project(src, name)
            self.assertEqual(check.quality(q), [])
            self.assertEqual([m['number'] for m in times(q) if 'col' in m], [19, 1])
            cells = times(q, 1)
            self.assertEqual([m['number'] for m in cells], [60, 38])
            self.assertEqual(cells[0]['start'], 1.26)
            self.assertAlmostEqual(cells[1]['start'] + cells[1]['duration'], 9.6)
            html = render(q, 1)
            self.assertLess(html.index('data-target="60"'), html.index('data-target="38"'))
            self.assertNotIn('mt-guided', render(q, 3))

    def test_dense_graph_continuation(self):
        raw = complete(8, True)
        before = story.parse(raw)
        page = before['scenes'][1]
        edge = next(e for e in page['edges'] if e['from'] != e['to'])
        nodes = {n['id']: n for n in raw['scenes'][0]['nodes']}
        nodes[edge['from']]['text'] = nodes[edge['to']]['label'] + 'へ伝えます。'
        src = ordered(raw)
        for name in DESIGNS:
            q = story.project(src, name)
            spans = times(q, 1)
            self.assertEqual(len(spans), 2)
            self.assertEqual(spans[0]['node'], edge['to'])
            self.assertEqual(spans[1]['from'], edge['from'])
            self.assertLess(spans[0]['start'], 2.8)

    def test_missing_edge_and_ambiguous_destinations(self):
        raw = load(ROOT / 'examples/weather/video.json')
        sc = raw['scenes'][0]
        sc['edges'] = [e for e in sc['edges'] if not (e['from'] == 'isle1' and e['to'] == 'isle2')]
        sc['nodes'][0]['text'] = '岬の島、中央、花の島に送ります。'
        for n in sc['nodes'][2:4]:
            n['aliases'] = ['中央']
        cells = [m for s in ordered(raw)['scenes'] for m in s.get('highlights', []) if 'col' in m]
        self.assertEqual([m['to'] for m in cells], ['isle5'])

    def test_cli_and_review(self):
        with tempfile.TemporaryDirectory() as temp:
            d = Path(temp) / 'talk'
            self.assertEqual(quiet(cli.main, ['new', str(d), '--like', 'sequence'])[0], 0)
            for cmd in ('check', 'script'):
                rc, report = quiet(cli.main, [cmd, str(d), '--strict', *BOTH])
                self.assertEqual(rc, 0, report)
            last = (d / 'script.md').read_text().split('第6句の強調順')[1]
            self.assertLess(last.index('映像の確認'), last.index('音声の確認'))
