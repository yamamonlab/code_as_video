"""読み上げと矢印を保ったまま、両デザインで読める大きさに区切る。"""
import json
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from code_as_video import ROOT, check, cli, pages, relations, routes, story, styles, voice
from .test_engine import load, quiet
from .test_feedback import arrows
from .test_story import BOTH

EXAMPLE = ROOT / 'examples/network/video.json'
DESIGNS = ('rakugaki', 'fuda')


def chain(n):
    nodes = [dict(id=f'n{i}', label=f'項目{i}', detail='補足', text=f'{i}番です。') for i in range(n)]
    edges = [{'from': f'n{i}', 'to': f'n{i+1}'} for i in range(n - 1)]
    sc = dict(id='line', headline='並び順', type='graph', nodes=nodes, edges=edges)
    return dict(format='story-v1', slug='demo', title='読み上げ順', scenes=[sc])


class Pages(unittest.TestCase):
    def assert_preserved(self, sc, pages):
        self.assertEqual([p['text'] for page in pages for p in page['phrases']], [n['text'] for n in sc['nodes']])
        self.assertCountEqual([e for page in pages for e in page['edges']], sc['edges'])
        seen = set()
        for page in pages:
            items = [n['id'] for n in page['nodes']]
            self.assertLessEqual(len(items), 9)
            self.assertLessEqual(len(page['layers']), 5)
            self.assertLessEqual(max(map(len, page['layers'])), 3)
            self.assertEqual(set(items), {k for row in page['layers'] for k in row})
            self.assertEqual(seen.intersection(items), set(items[:page['carry']]))
            self.assertEqual(len(items) - page['carry'], len(page['phrases']))
            for e in page['edges']:
                self.assertTrue({e['from'], e['to']} <= set(items))
                self.assertFalse({e['from'], e['to']} <= seen)
            seen.update(items)
        self.assertEqual(seen, {n['id'] for n in sc['nodes']})

    def test_record_once_and_keep_context(self):
        raw = load(EXAMPLE)
        original = deepcopy(raw)
        src = story.parse(raw)
        pages = src['scenes']
        self.assertEqual([s['id'] for s in pages], ['production', 'production_2'])
        self.assertEqual([s['carry'] for s in pages], [0, 2])
        self.assert_preserved(raw['scenes'][0], pages)
        self.assertEqual(raw, original)
        lock = load(EXAMPLE.parent / voice.LOCK)
        for name in DESIGNS:
            q = story.project(src, name)
            self.assertEqual(q, story.project(src, name))
            self.assertEqual(check.check(q) + check.quality(q) + check.quality(q, lock), [])
            self.assertTrue(voice.matches(lock, q))
            second = q['scenes'][1]
            if name == 'rakugaki':
                self.assertEqual([n['at'] for n in second['nodes'][:2]], [0, 0])
                self.assertNotIn('slot_at', second['nodes'][0])
            else:
                rows = [it for it in second['items'] if it['type'] == 'row']
                self.assertEqual([it['cards'][0]['at'] for it in rows[:2]], [0, 0])
            self.assertEqual([e['at'][0] for e in arrows(second)], [0, 1, 0, 1, 2, 2, 3, 3, 4])
        raw['scenes'][0]['nodes'][7]['tts'] = '読み直します。'
        self.assertFalse(voice.matches(lock, story.parse(raw)))

    def test_crossings_on_the_actual_routes(self):
        src = story.parse(load(EXAMPLE))
        route = routes.route
        for name in DESIGNS:
            counts = []

            def observe(*args, **kwargs):
                result = route(*args, **kwargs)
                before = kwargs['straight']
                after = {**before, **{i: points for i, (points, _) in result.items()}}
                counts.append((len(list(routes.intersections(before))), len(list(routes.intersections(after)))))
                return result

            with patch.object(routes, 'route', observe):
                story.project(src, name)
            self.assertEqual(counts, [(1, 0), (1, 0)])

    def test_intersections_ignore_parallel_and_shared_ends(self):
        self.assertTrue(routes.crosses((0, 0), (1, 1), (0, 1), (1, 0)))
        self.assertFalse(routes.crosses((0, 0), (1, 1), (0, 0), (1, 0)))
        self.assertFalse(routes.crosses((0, 0), (0, 5), (0, 1), (0, 2)))
        paths = {1: [(0, 0), (1, 0), (1, 3), (0, 3)], 2: [(.5, -1), (.5, 4)]}
        self.assertEqual(list(routes.intersections(paths)), [(1, 2), (1, 2)])
        self.assertEqual(routes.route([], {}, {}, 1, (0, 1), 1), {})

    def test_no_space_for_a_detour(self):
        edges = [{'from': 'a', 'to': 'd'}, {'from': 'b', 'to': 'c'}]
        boxes = {'a': (0, 0, 20, 20), 'b': (0, 40, 20, 60), 'c': (80, 0, 100, 20), 'd': (80, 40, 100, 60)}
        straight = {0: ((20, 10), (80, 50)), 1: ((20, 50), (80, 10))}
        # 迂回が任意なら直線を残し、必須なら分割を促す。従来の予約矩形リストも使える。
        self.assertEqual(routes.route(edges, {}, boxes, 80, (0, 60), 10, straight=straight), {})
        with self.assertRaisesRegex(relations.NoRoom, '余白'):
            routes.route(edges, {0: 'skip'}, boxes, 80, (0, 60), 10, reserved=[])

    def test_large_cycles_and_long_chain(self):
        for length in (10, 64):
            raw = chain(length)
            sc = raw['scenes'][0]
            sc['nodes'][0]['id'] = sc['edges'][0]['from'] = 'order1'
            sc['edges'].append({'from': f'n{length-1}', 'to': 'order1', 'label': '戻る'})
            sc['nodes'][-1]['tts'] = 'ここから戻ります。'
            src = story.parse(raw)
            pages = src['scenes']
            self.assertGreaterEqual(len(pages), 3)
            self.assert_preserved(sc, pages)
            self.assertEqual(pages[-1]['phrases'][-1]['tts'], sc['nodes'][-1]['tts'])
            for name in DESIGNS:
                q = story.project(src, name)
                self.assertEqual(check.check(q) + check.quality(q), [])
                self.assertEqual(voice.fingerprint(q), voice.fingerprint(src))
                self.assertEqual(arrows(q['scenes'][-1])[-1]['at'], [len(pages[-1]['phrases']) - 1])

    def test_large_network_only_draws_the_selected_windows_when_they_fit(self):
        raw = chain(64)
        sc = raw['scenes'][0]
        sc['edges'] += [{'from': f'n{i}', 'to': f'n{i+2}'} for i in range(62)]
        with patch.object(pages, '_check_fit', wraps=pages._check_fit) as probe:
            result = story.parse(raw)['scenes']
        self.assertEqual(len(result), 9)
        self.assertEqual(probe.call_count, len(result))
        self.assert_preserved(sc, result)

    def test_safe_ids_and_later_authored_scene(self):
        raw = chain(10)
        raw['scenes'][0]['id'] = 'x' * 64
        raw['scenes'].append(dict(chain(3)['scenes'][0], id='x' * 62 + '_2'))
        src = story.parse(raw)
        self.assertEqual(src, story.parse(raw))
        self.assertEqual(check.base(src), [])
        self.assertEqual([s['id'][-2:] for s in src['scenes']], ['xx', '_3', '_4', '_2'])
        raw['scenes'][-1]['id'] = raw['scenes'][-1]['id'].upper()
        self.assertEqual(story.parse(raw)['scenes'][1]['id'], 'x' * 62 + '_3')
        self.assertNotIn('carry', src['scenes'][-1])
        self.assertTrue(src['scenes'][2]['headline'].endswith('3/3'))

    def test_split_if_only_one_design_runs_out_of_space(self):
        for name in DESIGNS:
            style = styles.load(name)
            raw = chain(5)
            # どちらか一方の実寸検査で余白不足。残りの組み合わせは通常どおり検査する。
            inspect = style.check.graph_issues

            def no_space(sc, slide):
                return ['余白'] if len(sc['phrases']) == 5 else inspect(sc, slide)

            with patch.object(style.check, 'graph_issues', no_space):
                pages = story.parse(raw)['scenes']
            self.assertEqual(len(pages), 2)
            self.assert_preserved(raw['scenes'][0], pages)

    def test_reject_bad_graph_before_partition(self):
        for n in (1, 65):
            with self.assertRaisesRegex(ValueError, '2〜64'):
                story.parse(chain(n))
        raw = chain(2)
        raw['scenes'][0]['edges'] *= 5
        with self.assertRaisesRegex(ValueError, '矢印が多すぎる'):
            story.parse(raw)
        with patch.object(relations, '_flow_rank', side_effect=AssertionError):
            with self.assertRaisesRegex(relations.NoRoom, '9項目'):
                relations.layers(list(range(10)), [], 'test')
        for edge, reason in (({'from': 'n0', 'to': 'n1'}, '重複'), ({'from': 'n8', 'to': 'missing'}, '存在しない')):
            raw = chain(10)
            raw['scenes'][0]['edges'].append(edge)
            with self.assertRaisesRegex(ValueError, reason):
                story.parse(raw)
        raw = chain(10)
        raw['scenes'][0]['edges'].pop(5)
        with self.assertRaisesRegex(ValueError, '孤立'):
            story.parse(raw)

    def test_cli_explains_split_and_rejects_unplaceable_edges_before_voice(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / 'demo'
            self.assertEqual(quiet(cli.main, ['new', str(project), '--like', 'network'])[0], 0)
            self.assertEqual(load(project / voice.LOCK), load(EXAMPLE.parent / voice.LOCK))
            rc, message = quiet(cli.main, ['check', str(project), '--strict', *BOTH])
            self.assertEqual(rc, 0)
            self.assertIn('1 → 2 場面', message)
            self.assertEqual(quiet(cli.main, ['script', str(project)])[0], 0)
            md = (project / 'script.md').read_text()
            self.assertIn('再掲・手描き版', md)
            self.assertEqual(md.count('手描き版は、左から右へ。'), 1)
            raw = chain(10)
            raw['scenes'][0]['edges'] += [{'from': f'n{i}', 'to': 'n9'} for i in range(8)]
            # 以前は合流先に10個の箱が集中していた。予告に分散できる。
            (project / 'video.json').write_text(json.dumps(raw))
            self.assertEqual(quiet(cli.main, ['check', str(project), '--strict', *BOTH])[0], 0)
            raw['scenes'][0]['edges'] = [{'from': f'n{i}', 'to': f'n{j}'} for i in range(10) for j in range(i)]
            (project / 'video.json').write_text(json.dumps(raw))
            self.assertEqual(quiet(cli.main, ['check', str(project), '--strict', *BOTH])[0], 0)
            # 両スタイルで単独の線すら置けない場合には、録音前に止まる。
            with patch.object(voice, 'record') as record, \
                    patch.object(pages, '_check_fit', side_effect=relations.NoRoom('余白')):
                rc, message = quiet(cli.main, ['all', str(project), '--tts', 'silent', *BOTH])
                self.assertEqual(rc, 1)
                self.assertIn('自動分割でも収まらない', message)
                record.assert_not_called()
