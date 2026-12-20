"""強調の有無で読み上げ、図の割り付け、矢印の方向、ラベルを変えない。"""
import json
import tempfile
import unittest
from collections import Counter
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch
from xml.etree.ElementTree import fromstring

from code_as_video import ROOT, check, cli, highlights, story, styles, tables, voice
from code_as_video.cues import Continuation, continuation_arrow
from scripts.large_graph import dispatch, guided
from .test_dense import complete
from .test_engine import load, quiet
from .test_pages import DESIGNS, chain
from .test_story import BOTH
from .test_tables import reconstruct, signature


def render(q, index, segments=None):
    slide = (segments or check.estimate_segments(q))['slides'][index]
    return styles.of(q).render_scene(q, q['scenes'][index], slide, index)


def mark(raw, targets):
    raw['scenes'][0]['highlights'] = targets
    return story.parse(raw)


def pair(a, b):
    return {'from': a, 'to': b}


class Highlights(unittest.TestCase):
    def test_bad_targets(self):
        node, link = {'node': 'n0'}, pair('n0', 'n1')
        for bad in [None, False, {}, 'n0', [], [[]], ['n0'], [{}], [{'node': []}],
                    [{'node': 'n33'}], [{'from': 'n0'}], [{'to': 'n1'}], [dict(link, at='0')],
                    [dict(node, **link)], [pair('n1', 'n0')], [pair('n1', 'n1')], [node, node],
                    [link, link], [{'node': 'n0" onload="'}], [node] * 4]:
            with self.subTest(value=bad), self.assertRaisesRegex(ValueError, 'highlights'):
                mark(chain(2), bad)
        with self.assertRaisesRegex(ValueError, '未知'):
            mark(load(ROOT / 'examples/process/video.json'), 'auto')

    def test_cli_and_auto_graph(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'library'
            self.assertEqual(quiet(cli.main, ['new', str(path), '--like', 'highlights'])[0], 0)
            for cmd in ('check', 'script'):
                self.assertEqual(quiet(cli.main, [cmd, str(path), '--strict', *BOTH])[0], 0)
            self.assertIn('強調（矢印）：メール → 読者', (path / 'script.md').read_text())
            raw = load(path / 'video.json')
        orig = deepcopy(raw)
        src = story.parse(raw)
        self.assertEqual(raw, orig)
        del raw['scenes'][0]['highlights']
        old = story.parse(raw)
        self.assertEqual(voice.fingerprint(src), voice.fingerprint(old))
        for name in DESIGNS:
            q = story.project(src, name)
            html = render(q, 0)
            self.assertEqual(html.count('class="hl-arrow"'), 8)
            self.assertEqual(html.count('class="hl-node"'), 6)
            self.assertIn('data-node="mail"', html)
            self.assertNotIn('hl-', render(story.project(old, name), 0))
            self.assertEqual(check.estimate_segments(q), check.estimate_segments(old))

    def test_rebuild_toggles_stylesheet_without_new_recording(self):
        raw = load(ROOT / 'examples/highlights/video.json')
        src = story.parse(raw)
        seg = check.estimate_segments(src)
        seg['script'] = voice.fingerprint(src)
        seg['slides'][0]['file'] = 'audio/request.wav'
        with tempfile.TemporaryDirectory() as tmp, patch('code_as_video.assemble.subset_fonts'):
            path = Path(tmp) / 'library'
            build = path / 'build'
            self.assertEqual(quiet(cli.main, ['new', str(path), '--like', 'highlights', *BOTH])[0], 1)
            (build / 'audio').mkdir(parents=True)
            (build / 'audio/request.wav').write_bytes(b'audio fixture')
            (build / 'segments.json').write_text(json.dumps(seg))
            for enabled in (True, False):
                if not enabled:
                    del raw['scenes'][0]['highlights']
                (path / 'video.json').write_text(json.dumps(raw))
                rc, report = quiet(cli.main, ['build', str(path), *BOTH])
                self.assertEqual(rc, 0, report)
                for name in DESIGNS:
                    out = build / name / 'video'
                    self.assertEqual('@keyframes hl-stroke' in (out / f'{name}.css').read_text(), enabled)
                    self.assertEqual('hl-arrow' in (out / 'index.html').read_text(), enabled)
                    self.assertEqual((out / 'audio/request.wav').read_bytes(), b'audio fixture')

    def test_measured_time_and_direction(self):
        raw = chain(3)
        raw['scenes'][0]['edges'].append(pair('n1', 'n0'))
        src = mark(raw, [{'node': 'n1'}, pair('n1', 'n0')])
        for name in DESIGNS:
            q = story.project(src, name)
            seg = check.estimate_segments(q)
            slide = seg['slides'][0]
            slide['phrases'][1]['offset'] = 1.722
            marks = list(highlights.timed(q['scenes'][0], slide))
            self.assertEqual([m['start'] for m in marks], [1.722, 1.722])
            self.assertAlmostEqual(marks[1]['duration'], slide['phrases'][2]['offset'] - 1.722)
            html = render(q, 0, seg)
            self.assertEqual(html.count('data-edge='), 1)
            self.assertIn('data-edge="2"', html)
            self.assertEqual(html.count('--hl-at:calc(var(--scene-start) + 1.722s)'), 2)

    def test_split_context_and_silent_arrows(self):
        for raw in (chain(13), complete(8, True)):
            src = mark(raw, 'auto')
            nodes, pairs = [], []
            for p in src['scenes']:
                for m in p['highlights']:
                    if 'node' in m:
                        nodes.append(m['node'])
                        self.assertEqual(p['references'][m['node']]['home'], p['page'])
                    else:
                        pairs.append((m['from'], m['to']))
                        self.assertEqual(m['from'], p['edges'][m['edge']]['from'])
            self.assertEqual(nodes, [n['id'] for n in raw['scenes'][0]['nodes']])
            self.assertCountEqual(pairs, [(e['from'], e['to']) for e in raw['scenes'][0]['edges']])
            for name in DESIGNS:
                q = story.project(src, name)
                for i, p in enumerate(src['scenes']):
                    html = render(q, i)
                    self.assertEqual(html.count('class="hl-arrow"'), len(p['edges']))
                    if isinstance(p, Continuation):
                        ready = continuation_arrow(len(p['edges']) - 1) + .55
                        self.assertIn(f'+ {ready:.3f}s)', html)
                        self.assertNotIn('hl-node', html)

    def test_auto_table_requires_one_named_target(self):
        raw = complete(9, True)
        nodes = raw['scenes'][0]['nodes']
        nodes[0]['text'] = '項目8に送ります。'
        nodes[1]['text'] = '項目5と項目6に送ります。'
        nodes[2]['label'] = '中央'
        nodes[3]['label'] = '中央'
        nodes[2]['text'] = '中央の観測です。'
        nodes[4]['text'] = '中央へ送ります。'
        src = mark(raw, 'auto')
        marks = [m for p in src['scenes'] for m in p['highlights']]
        self.assertEqual(len([m for m in marks if 'node' in m]), 9)
        self.assertEqual([(m['from'], m['to']) for m in marks if 'col' in m], [('n0', 'n8')])
        for name in DESIGNS:
            html = render(story.project(src, name), 0)
            self.assertIn('data-source="01" data-target="09"', html)
            self.assertIn('data-row="02"', html)
            self.assertNotIn('data-row="01"', html)

    def test_auto_prefers_full_destination_names_over_prefixes(self):
        raw = complete(12, True)
        nodes = raw['scenes'][0]['nodes']
        nodes[1]['text'] = '項目10へ送ります。'
        nodes[2]['text'] = '項目2は項目10へ送り、項目10の返事を待ちます。'
        nodes[3]['text'] = '項目1と項目10に送ります。'
        nodes[4]['text'] = '項目1へ送ります。'
        nodes[5]['label'] = '波(西)'
        nodes[6]['text'] = '波(西)へ送ります。'
        nodes[10]['text'] = '項目10の結果です。'
        src = mark(raw, 'auto')
        self.assertEqual([(m['from'], m['to']) for p in src['scenes']
                          for m in p['highlights'] if 'col' in m],
                         [('n1', 'n10'), ('n2', 'n10'), ('n4', 'n1'), ('n6', 'n5')])
        for name in DESIGNS:
            q = story.project(src, name)
            html = render(q, 0)
            self.assertIn('data-source="02" data-target="11"', html)
            self.assertIn('data-source="03" data-target="11"', html)
            self.assertIn('data-source="05" data-target="02"', html)
            self.assertNotIn('data-source="04"', html)
            self.assertIn('data-source="07" data-target="06"', render(q, 1))

    def test_merged_column_and_unlabelled_edge(self):
        raw = load(ROOT / 'examples/weather/video.json')
        sc = raw['scenes'][0]
        sc['nodes'][10]['label'] = '谷<&島'
        for e in sc['edges']:
            e.pop('label', None)
        src = mark(raw, [pair('isle6', 'isle11')])
        self.assertNotIn('highlights', src['scenes'][1])
        for name in DESIGNS:
            q = story.project(src, name)
            self.assertEqual(check.quality(q), [])
            html = render(q, 0)
            self.assertIn('10–12', html)
            self.assertIn('data-source="06" data-target="11"', html)
            self.assertIn('<div class="hl-cell">→ 11</div>', html)
            self.assertIn('11 谷&lt;&amp;島', html)
            self.assertNotIn('谷<&島', html)
            self.assertNotIn('mt-guided', render(q, 1))

    def test_multiple_cells_share_only_their_phrase(self):
        raw = load(ROOT / 'examples/weather/video.json')
        targets = [pair('isle1', 'isle11'), pair('isle1', 'isle4')]
        for edge in raw['scenes'][0]['edges']:
            if edge['from'] == 'isle1':
                edge['label'] = '<&>'
        src = mark(raw, targets)
        for name in DESIGNS:
            q = story.project(src, name)
            seg = check.estimate_segments(q)
            slide = seg['slides'][0]
            first, second = highlights.timed(q['scenes'][0], slide)
            self.assertEqual((first['number'], second['number']), (11, 4))
            self.assertAlmostEqual(first['start'] + first['duration'], second['start'])
            self.assertAlmostEqual(second['start'] + second['duration'], slide['phrases'][1]['offset'])
            html = render(q, 0)
            self.assertIn('<b>&lt;&amp;&gt;</b>', html)
            self.assertIn('&lt;&amp;&gt;<small>→ 11</small>', html)
            self.assertNotIn('<&>', html)
            slide['phrases'][1]['offset'] = slide['phrases'][0]['offset'] + 1
            self.assertIn('highlights', ' '.join(check.quality(q, seg)))
            with self.assertRaisesRegex(ValueError, '0.6秒'):
                render(q, 0, seg)

    def test_script_cell(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            raw = load(ROOT / 'examples/weather/video.json')
            raw['scenes'][0]['highlights'] = [pair('isle6', 'isle11')]
            (path / 'video.json').write_text(json.dumps(raw))
            self.assertEqual(quiet(cli.main, ['script', str(path)])[0], 0)
            self.assertIn('強調（マス）：06 塔の島 → 11 谷の島', (path / 'script.md').read_text())

    def test_wide_table_preserves_all_4096_edges(self):
        original = dispatch()
        plain = story.parse(original)
        src = story.parse(guided())
        self.assertEqual(voice.fingerprint(plain), voice.fingerprint(src))
        self.assertEqual(check.estimate_segments(plain), check.estimate_segments(src))
        expected = Counter(map(signature, original['scenes'][0]['edges']))
        for name in DESIGNS:
            q = story.project(src, name)
            self.assertEqual(Counter(reconstruct(q, [f'n{i}' for i in range(64)])), expected)
            self.assertEqual(check.quality(q), [])
            head = render(q, 0)
            self.assertEqual(head.count('data-row="01"'), 2)
            self.assertIn('data-source="05" data-target="07"', head)
            sc = q['scenes'][1]
            self.assertIsInstance(sc, tables.WideMore)
            self.assertEqual(sc.duration, 9.6)
            a, b = highlights.timed(sc, check.estimate_segments(q)['slides'][1])
            self.assertGreaterEqual(a['start'], sc['rows'][-1]['at'] + .32)
            self.assertAlmostEqual(a['start'] + a['duration'], b['start'])
            self.assertAlmostEqual(b['start'] + b['duration'], 9.6)
            root = fromstring(render(q, 1).replace(' data-no-timeline ', ' '))
            top, bottom = root.findall('.//div[@data-target]')
            for el, to, col, code in [(top, '38', 7, '125'), (bottom, '60', 13, '13B')]:
                self.assertEqual((el.get('data-source'), el.get('data-target')), ('05', to))
                self.assertEqual('lower' in el.get('class'), el is bottom)
                self.assertIn(f'--r:6;--c:{col}', el.get('style'))
                self.assertEqual(el.find('div[@class="hl-cell"]').text, code)
            self.assertEqual(len(q['scenes']), 16)
