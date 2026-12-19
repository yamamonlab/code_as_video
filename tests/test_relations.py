"""共通台本の引用・分岐・合流。台本の検査は録音より先に行う。"""
import json
import re
import tempfile
import unittest
from copy import deepcopy
from html import unescape
from pathlib import Path
from unittest.mock import patch

from code_as_video import ROOT, check, cli, relations, story, styles, voice
from .test_engine import load, quiet
from .test_story import BOTH, EXAMPLE as PROCESS

EXAMPLE = ROOT / 'examples/relations/video.json'


def screen_text(q, i):
    slide = check.estimate_segments(q)['slides'][i]
    html = styles.of(q).render_scene(q, q['scenes'][i], slide, i)
    return unescape(re.sub('<[^>]+>', '', html))


class Relations(unittest.TestCase):
    def setUp(self):
        self.raw = load(EXAMPLE)
        self.quote, self.graph = self.raw['scenes']
        self.nodes = self.graph['nodes']
        self.edges = self.graph['edges']

    def test_reproduce_both_designs(self):
        original = deepcopy(self.raw)
        self.assertIn(''.join(line['text'] for line in self.quote['lines']), (ROOT / 'README.md').read_text())
        src = story.parse(self.raw)
        self.assertEqual([p['role'] for p in src['scenes'][0]['phrases']], ['lead', 'quote', 'quote'])
        self.assertEqual([p['text'] for p in src['scenes'][1]['phrases']], [n['text'] for n in self.nodes])
        for name in ('rakugaki', 'fuda'):
            q = story.project(src, name)
            self.assertEqual(q, story.project(src, name))
            self.assertEqual(check.check(q), [])
            self.assertEqual(check.quality(q), [])
            self.assertEqual(voice.fingerprint(q), voice.fingerprint(src))
            for text in (self.quote['author'], self.quote['source'], *(l['text'] for l in self.quote['lines'])):
                self.assertIn(text, screen_text(q, 0))
            diagram = screen_text(q, 1)
            for node in self.nodes:
                self.assertIn(node['label'], diagram)
                self.assertIn(node['detail'], diagram)
            for edge in self.edges:
                if 'label' in edge:
                    self.assertIn(edge['label'], diagram)
            sc = q['scenes'][1]
            edges = sc['edges'] if name == 'rakugaki' else [it for it in sc['items'] if it['type'] == 'arrow']
            self.assertEqual(len(edges), len(self.edges))
            self.assertEqual([e['at'] for e in edges], [[1], [3], [5], [2], [4], [6], [7], [7], [7]])
        self.assertEqual(self.raw, original)

    def test_lock_and_edited_reading(self):
        recorded = load(EXAMPLE.parent / voice.LOCK)
        original = story.parse(self.raw)
        self.assertTrue(voice.matches(recorded, original))
        self.quote['source'] = '出典の表記を修正'
        self.edges[3]['label'] = '測定'
        self.assertTrue(voice.matches(recorded, story.parse(self.raw)))
        self.quote['lines'][0]['tts'] = '変更した読み'
        self.assertFalse(voice.matches(recorded, story.parse(self.raw)))

    def test_projected_citation_is_checked(self):
        q = story.project(story.parse(self.raw), 'rakugaki')
        sc = q['scenes'][0]
        for bad in ([], {}, dict(sc['citation'], author=''), dict(sc['citation'], source=[]),
                    dict(sc['citation'], img='fake'), dict(sc['citation'], attribution='bad')):
            with patch.dict(sc, {'citation': bad}):
                self.assertTrue(check.check(q))
        with patch.dict(q['scenes'][1], {'citation': sc['citation']}):
            self.assertTrue(check.check(q))

    def test_multiple_quotes_and_process(self):
        other = dict(self.quote, id='second', author='別の著者', source='別の本', attribution='traditional',
                     lines=[{'text': '別の引用。'}])
        del other['lead']
        self.raw['scenes'] += [other, *load(PROCESS)['scenes']]
        src = story.parse(self.raw)
        for name in ('rakugaki', 'fuda'):
            q = story.project(src, name)
            self.assertEqual(check.check(q), [])
            self.assertEqual(check.quality(q), [])
            self.assertNotIn('別の本', screen_text(q, 0))
            second = screen_text(q, 2)
            for text in ('伝', '別の著者', '別の本', '別の引用。'):
                self.assertIn(text, second)
            self.assertNotIn(self.quote['source'], second)

    def test_source_and_graph_input_are_checked(self):
        q, g = self.quote, self.graph
        for obj, key, value in (
            (q, 'author', ''), (q, 'source', ' '), (q, 'attribution', 'unknown'), (q, 'lead', None),
            (q, 'lines', []), (q, 'lines', [1]), (q, 'lines', q['lines'] * 2), (q, 'phrases', []),
            (q['lines'][0], 'text', '字' * 21), (q['lines'][0], 'tts', 5), (q['lines'][0], 'at', [0]),
            (g, 'nodes', {}), (g, 'nodes', [None, None]), (g, 'nodes', self.nodes * 2),
            (g, 'edges', []), (g, 'edges', [None]), (g, 'layers', []), (self.nodes[0], 'id', '../x'),
            (self.nodes[1], 'id', self.nodes[0]['id']), (self.nodes[1], 'pos', [2, 1]),
            (self.edges[0], 'from', []), (self.edges[0], 'to', 'unknown'),
            (self.edges[0], 'label', '長すぎる'), (self.edges[0], 'at', [1]),
            (g, 'edges', self.edges + [self.edges[0]]), (g, 'edges', self.edges[:3]),
            (self.edges[0], 'via', []), (self.edges[0], 'points', []),
        ):
            with self.subTest(key=key), patch.dict(obj, {key: value}), self.assertRaises(ValueError):
                story.parse(self.raw)

    def test_detours_on_existing_branches(self):
        for edges, index in (
            ([dict(self.edges[0], to='story'), *self.edges[1:]], 0),
            (self.edges + [{'from': 'video', 'to': 'read'}], -1),
            (self.edges + [{'from': 'story', 'to': 'timing'}], -1),
            # 3分岐の中央への出入りは、他の矢印のラベルも避ける。
            (self.edges + [{'from': 'story', 'to': 'boxes', 'label': '直接'}], -1),
            (self.edges + [{'from': 'boxes', 'to': 'story', 'label': '戻る'}], -1),
            (self.edges + [{'from': 'sketch', 'to': 'sketch', 'label': '確認'}], -1),
        ):
            with self.subTest(edge=edges[index]), patch.dict(self.graph, edges=edges):
                source = story.parse(self.raw)
                for name in ('rakugaki', 'fuda'):
                    q = story.project(source, name)
                    self.assertEqual(check.check(q), [])
                    self.assertEqual(check.quality(q), [])
                    sc = q['scenes'][1]
                    if name == 'rakugaki':
                        self.assertIn('points', sc['edges'][index])
                    else:
                        self.assertIn('via', [it for it in sc['items'] if it['type'] == 'arrow'][index])

    def test_crossings_and_reverse_narration(self):
        self.graph['nodes'] = [self.nodes[i] for i in (7, 0, 1, 3, 5, 6, 4, 2)]
        src = story.parse(self.raw)
        sc = src['scenes'][1]
        self.assertEqual(sc['layers'][0], ('story',))
        self.assertEqual(sc['layers'][-1], ('video',))
        self.assertEqual(list(zip(*sc['layers'][1:3])), [('read', 'timing'), ('sketch', 'boxes'), ('cards', 'board')])
        self.assertEqual(sc['phrases'][0]['text'], self.nodes[-1]['text'])
        self.assertEqual(story.project(src, 'rakugaki')['scenes'][1]['edges'][-1]['at'], [5])

    def test_layout_limits(self):
        for pairs in [[(0, i) for i in range(1, 5)], [(i, i + 1) for i in range(5)]]:
            self.graph['nodes'] = self.nodes[:len(pairs) + 1]
            self.graph['edges'] = [{'from': self.nodes[a]['id'], 'to': self.nodes[b]['id']} for a, b in pairs]
            ids = [n['id'] for n in self.graph['nodes']]
            with self.assertRaisesRegex(relations.NoRoom, '5段'):
                relations.layers(ids, self.graph['edges'], 'graph')
            pages = story.parse(self.raw)['scenes'][1:]
            self.assertEqual(len(pages), 2)
            self.assertEqual([e for page in pages for e in page['edges']], self.graph['edges'])

    def test_text_is_escaped(self):
        self.quote['source'] = self.quote['lines'][0]['text'] = self.edges[3]['label'] = '<i>'
        for name in ('rakugaki', 'fuda'):
            q = story.project(story.parse(self.raw), name)
            for i, scene in enumerate(q['scenes']):
                slide = check.estimate_segments(q)['slides'][i]
                html = styles.of(q).render_scene(q, scene, slide, i)
                self.assertNotIn('<i>', html)
                self.assertIn('&lt;', html)

    def test_script_and_invalid_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'sample'
            self.assertEqual(quiet(cli.main, ['new', str(root), '--like', 'relations'])[0], 0)
            self.assertEqual(quiet(cli.main, ['script', str(root)])[0], 0)
            md = (root / 'script.md').read_text()
            for text in ('code-as-video', 'README.md 冒頭', '計測 → 音声と時刻', '動画の完成', 'びょうすう'):
                self.assertIn(text, md)
            del self.quote['source']
            with patch.object(voice, 'record') as record:
                (root / 'video.json').write_text(json.dumps(self.raw))
                rc, log = quiet(cli.main, ['all', str(root), *BOTH])
                self.assertEqual(rc, 1)
                self.assertIn('source', log)
                record.assert_not_called()
