"""多くの分岐や合流を、予告と再掲を使って説明する。"""
import json
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

from code_as_video import ROOT, check, cli, connections, story, styles, voice
from .test_engine import load, quiet
from .test_feedback import arrows
from .test_pages import chain, DESIGNS
from .test_relations import screen_text
from .test_story import BOTH

EXAMPLE = ROOT / 'examples/junction/video.json'


def graph(n, pairs):
    raw = chain(n)
    raw['scenes'][0]['edges'] = [{'from': f'n{i}', 'to': f'n{j}', 'label': '関係'} for i, j in pairs]
    return raw


class Connections(unittest.TestCase):
    def verify_graph(self, raw):
        original = deepcopy(raw)
        g = raw['scenes'][0]
        src = story.parse(raw)
        pages = src['scenes']
        self.assertGreater(len(pages), 1)
        self.assertCountEqual([e for p in pages for e in p['edges']], g['edges'])
        self.assertEqual([f['text'] for p in pages for f in p['phrases']], [n['text'] for n in g['nodes']])
        numbers = {n['id']: i for i, n in enumerate(g['nodes'], 1)}
        for name in DESIGNS:
            q = story.project(src, name)
            self.assertEqual(check.check(q) + check.quality(q), [])
            self.assertEqual(voice.fingerprint(q), voice.fingerprint(src))
            for i, page in enumerate(pages):
                keys = [n['id'] for n in page['nodes']]
                self.assertLessEqual(len(keys), 9)
                start, count = page['carry'], len(page['phrases'])
                spoken = keys[start:start + count]
                self.assertEqual(spoken, list(numbers)[page['first']:page['first'] + count])
                self.assertEqual(page['page'], i + 1)
                for key in keys:
                    ref = page['references'][key]
                    self.assertEqual(ref['number'], numbers[key])
                    self.assertEqual(ref['home'] == i + 1, key in spoken)
                    self.assertIn(i + 1, ref['shown'])
                rank = {k: j for j, row in enumerate(page['layers']) for k in row}
                drawn = arrows(q['scenes'][i])
                self.assertEqual(len(drawn), len(page['edges']))
                for e, arrow in zip(page['edges'], drawn):
                    a, b = e['from'], e['to']
                    cues = [spoken.index(k) for k in (a, b) if k in spoken]
                    self.assertTrue(cues)
                    self.assertEqual(arrow['at'], [max(cues)])
                    if name == 'rakugaki':
                        self.assertEqual((arrow['from'], arrow['to'], arrow.get('label')), (a, b, e.get('label')))
                    elif a != b:
                        self.assertEqual(arrow['from'][1] < arrow['to'][1], rank[a] < rank[b])
        self.assertEqual(original, raw)
        return src

    def test_fork_join_and_recording(self):
        raw = load(EXAMPLE)
        src = self.verify_graph(raw)
        self.assertEqual(src, story.parse(raw))
        self.assertEqual([len(p['phrases']) for p in src['scenes']], [3, 2, 3, 4])
        for p in src['scenes']:
            self.assertEqual(p['references']['show'], dict(home=4, number=12, shown=[1, 2, 3, 4]))
        lock = load(EXAMPLE.parent / voice.LOCK)
        for name in DESIGNS:
            q = story.project(src, name)
            self.assertTrue(voice.matches(lock, q))
            self.assertEqual(check.quality(q, lock), [])
            for i in range(4):
                text = screen_text(q, i)
                self.assertIn('01 試写', text)
                self.assertIn('12 上映開始', text)
                self.assertIn('再掲・1枚目' if i else '同じ映像で確認', text)
                self.assertIn('予告・4枚目' if i < 3 else '十項目すべて合格', text)
                self.assertEqual('十項目すべて合格' in text, i == 3)
                for e in src['scenes'][i]['edges']:
                    if 'label' in e:
                        self.assertIn(e['label'], text)
        raw['scenes'][0]['nodes'][-1]['tts'] = '別の読みです。'
        self.assertFalse(voice.matches(lock, story.parse(raw)))

    def test_multiple_inputs_outputs_and_reverse(self):
        pairs = [(i, 11) for i in range(11)]
        reverse = [(j, i) for i, j in pairs]
        for group in (pairs, reverse, pairs + reverse):
            raw = graph(12, group)
            for n in raw['scenes'][0]['nodes']:
                n.update(label='仮名番号その', detail='詳細はひらがなで書く')
            for e in raw['scenes'][0]['edges']:
                e['label'] = '確認用'
            self.verify_graph(raw)
        self.verify_graph(graph(12, [(0, i) for i in range(1, 11)] + [(i, 11) for i in range(1, 11)]
                                + [(11, 0), (2, 2)]))

    def test_many_to_many_and_local_overload(self):
        raw = graph(12, [(i, j) for i in range(6) for j in range(6, 12)])
        src = self.verify_graph(raw)
        self.assertEqual(src, story.parse(raw))
        self.assertEqual(len(src['scenes']), 12)
        # 全体に空きがあっても、4項目だけに16本集中すると割り当てられない。
        edges = [{'from': i, 'to': j} for i in range(4) for j in range(4)]
        self.assertIsNone(connections.distribute(edges, list(range(6))))

    def test_multiple_outputs_without_an_assigned_edge(self):
        for sources, targets in ((4, 4), (5, 5), (6, 4), (4, 6)):
            n = sources + targets
            raw = graph(n, [(i, j) for i in range(sources) for j in range(sources, n)])
            for edge in raw['scenes'][0]['edges']:
                del edge['label']
            self.verify_graph(raw)

    def test_maximum_fanout_and_join(self):
        pairs = [(0, i) for i in range(1, 63)] + [(i, 63) for i in range(1, 63)]
        self.verify_graph(graph(64, pairs))

    def test_script_includes_links_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / 'example'
            self.assertEqual(quiet(cli.main, ['new', str(project), '--like', 'junction'])[0], 0)
            rc, message = quiet(cli.main, ['check', str(project), '--strict', *BOTH])
            self.assertEqual(rc, 0)
            self.assertIn('再掲1件、予告1件', message)
            self.assertEqual(quiet(cli.main, ['script', str(project)])[0], 0)
            md = (project / 'script.md').read_text()
            self.assertIn('| screening | 01 試写 | — | 1 | 2、3、4 |', md)
            self.assertIn('| screening_4 | 12 上映開始 | 1、2、3 | 4 | — |', md)
            self.assertEqual(md.count(' → '), 20)
            self.assertEqual(md.count('いよいよ上映です。'), 1)
            raw = load(EXAMPLE)
            raw['scenes'][0]['nodes'][0]['label'] = '<i>|'
            (project / 'video.json').write_text(json.dumps(raw))
            self.assertEqual(quiet(cli.main, ['script', str(project)])[0], 0)
            self.assertIn(r'01 &lt;i&gt;\|', (project / 'script.md').read_text())

    def test_generated_fields_and_compact_boxes(self):
        for field in ('references', 'page', 'carry'):
            raw = chain(12)
            raw['scenes'][0][field] = 1
            with self.assertRaisesRegex(ValueError, '未知の項目'):
                story.parse(raw)
        q = story.project(story.parse(load(EXAMPLE)), 'rakugaki')
        badge = next(n for n in q['scenes'][0]['nodes'] if n.get('compact'))
        size = styles.load('rakugaki').scenes._box_size
        self.assertLess(size(badge)[0], size(dict(badge, compact=False))[0])
        badge['compact'] = 1
        self.assertTrue(any('compact' in error for error in check.check(q)))
