"""声の道具・書体・書き出しを使わずに確かめられる所のテスト。  npm test"""
import copy
import json
import re
import subprocess
import unittest
from pathlib import Path

from code_as_video import review, voice
from styles.rakugaki import check, scenes

ROOT = Path(__file__).resolve().parent.parent
STYLE = ROOT / 'styles' / 'rakugaki'
EXAMPLES = sorted((STYLE / 'examples').glob('*/video.json'))


def load(p):
    return json.loads(p.read_text(encoding='utf-8'))


def fake_segment(sc):
    """字数から句の長さを見積もる（声を録らずに場面を組むため）。"""
    t, ph = 0.45, []
    for p in sc['phrases']:
        d = max(len(p['text']) / 5.5, 0.6)
        ph.append({'text': p['text'], 'role': p.get('role', 'narration'), 'offset': round(t, 3), 'duration': round(d, 3)})
        t += d + 0.32
    return {'id': sc['id'], 'phrases': ph, 'slide_duration': round(t + 0.9, 3)}


class Examples(unittest.TestCase):
    def test_examples_exist(self):
        self.assertGreaterEqual(len(EXAMPLES), 3)

    def test_examples_pass_check(self):
        for p in EXAMPLES:
            self.assertEqual(check.check(load(p)), [], p)

    def test_scenes_render_without_clock_or_script(self):
        banned = re.compile(r'<script|setTimeout|requestAnimationFrame|Date\.now|Math\.random|transition\s*:|<animate')
        for p in EXAMPLES:
            q = load(p)
            for i, sc in enumerate(q['scenes']):
                html = scenes.render_scene(q, sc, fake_segment(sc), i)
                self.assertIn('--scene-start:{{START}}s', html)
                self.assertIn(f'@keyframes cam-{sc["id"]}', html)
                self.assertIsNone(banned.search(html), f'{p} {sc["id"]}')

    def test_render_is_deterministic(self):
        q = load(EXAMPLES[0])
        sc = q['scenes'][0]
        self.assertEqual(scenes.render_scene(q, sc, fake_segment(sc), 0), scenes.render_scene(q, sc, fake_segment(sc), 0))

    def test_review_table(self):
        import tempfile
        q = load(next(p for p in EXAMPLES if 'yozan' in str(p)))
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / 'script.md'
            review.write(q, out)
            text = out.read_text(encoding='utf-8')
        self.assertIn(q['quote']['source'], text)
        self.assertEqual(text.count('\n| s'), len(q['scenes']))


class Check(unittest.TestCase):
    def setUp(self):
        self.q = load(next(p for p in EXAMPLES if 'yozan' in str(p)))
        self.graph = next(s for s in self.q['scenes'] if s['type'] == 'graph')

    def errs(self):
        return '\n'.join(check.check(self.q))

    def test_word_not_in_phrase(self):
        self.graph['nodes'][0]['at'] = [0, 'この語は句にない']
        self.assertIn('この語は句にない', self.errs())

    def test_unknown_kind(self):
        self.graph['nodes'][0]['kind'] = 'hologram'
        self.assertIn('kind', self.errs())

    def test_edge_to_missing_node(self):
        self.graph.setdefault('edges', []).append({'from': self.graph['nodes'][0]['id'], 'to': 'nobody', 'at': [0, None]})
        self.assertIn('nobody', self.errs())

    def test_explainer_needs_no_person_or_quote(self):
        q = load(next(p for p in EXAMPLES if 'dns' in str(p)))
        self.assertNotIn('quote', q)
        self.assertEqual(check.check(q), [])

    def test_quote_scene_needs_person(self):
        del self.q['person']
        self.assertIn('person.name', self.errs())

    def test_source_required(self):
        self.q['quote']['source'] = ''
        self.assertIn('出典', self.errs())

    def test_quote_scene_needs_quote_phrase(self):
        sc = next(s for s in self.q['scenes'] if s['type'] == 'quote')
        for p in sc['phrases']:
            p.pop('role', None)
        self.assertIn('quote', self.errs())


class Parts(unittest.TestCase):
    """あとから足した部品（札・群れ・バー・注・箱の中の絵・曲げた矢印）が描けること。"""

    def scene(self):
        return {'id': 's01', 'type': 'graph', 'headline': '部品', 'phrases': [{'text': 'サーバーに人が集まり、負荷が上がります。'}],
                'nodes': [{'id': 'srv', 'kind': 'box', 'label': 'サーバー', 'icon': 'server', 'fill': 'blue', 'pos': [1, 0.5], 'at': [0, 'サーバー']},
                          {'id': 'req', 'kind': 'chip', 'label': 'GET /feed', 'pos': [1, 1.2], 'at': [0, '人']},
                          {'id': 'ppl', 'kind': 'crowd', 'n': 7, 'pos': [2.4, 0.5], 'at': [0, '人']},
                          {'id': 'cpu', 'kind': 'bar', 'label': 'CPU', 'to': 95, 'pos': [1, -0.2], 'at': [0, '負荷']},
                          {'id': 'memo', 'kind': 'note', 'label': 'もう限界', 'to': 'srv', 'pos': [0, 1.4], 'at': [0, '上がり']}],
                'edges': [{'from': 'ppl', 'to': 'srv', 'label': '押し寄せる', 'at': [0, '集まり'], 'bend': 0.2}],
                'states': [{'node': 'srv', 'to': 'red', 'at': [0, '上がり']}]}

    def test_new_parts_render(self):
        sc = self.scene()
        q = {'slug': 'x', 'title': 'x', 'scenes': [sc]}
        self.assertEqual(check.check(q), [])
        html = scenes.render_scene(q, sc, fake_segment(sc), 0)
        self.assertEqual(html.count('rk-grow'), 1)
        self.assertIn('--to:95', html)
        self.assertIn('GET /feed'[0], html)

    def test_marks_count_like_the_reference(self):
        # 見出し1 + 箱(1+字1+絵1) + 札1 + 群れ7 + バー(1+字1) + 注1 + 矢印(1+字1) + 状態1
        self.assertEqual(check.marks(self.scene()), 18)

    def test_note_target_must_come_first(self):
        sc = self.scene()
        sc['nodes'].insert(0, sc['nodes'].pop())
        self.assertIn('この注より前', '\n'.join(check.check({'slug': 'x', 'title': 'x', 'scenes': [sc]})))

    def test_names_used_for_files_are_checked(self):
        for bad in ('../../x', 'a"><script>', '', 's 1', '-x'):
            sc = self.scene()
            sc['id'] = bad
            self.assertIn('英数字', '\n'.join(check.check({'slug': 'x', 'title': 'x', 'scenes': [sc]})), bad)
            self.assertIn('slug', '\n'.join(check.check({'slug': bad, 'title': 'x', 'scenes': [self.scene()]})), bad)

    def test_bad_values_are_reported_not_raised(self):
        for kind, field, value, word in (('crowd', 'n', 'たくさん', '整数'), ('crowd', 'n', 120, '整数'), ('crowd', 'dx', 0.1, '重なる'),
                                         ('bar', 'to', '高い', '数'), ('box', 'pos', 'まんなか', 'pos')):
            sc = self.scene()
            next(n for n in sc['nodes'] if n['kind'] == kind)[field] = value
            self.assertIn(word, '\n'.join(check.check({'slug': 'x', 'title': 'x', 'scenes': [sc]})), (kind, field))

    def test_odd_types_are_reported_not_raised(self):
        def errs(change):
            sc = self.scene()
            change(sc)
            return check.check({'slug': 'x', 'title': 'x', 'scenes': [sc]})
        bar = lambda sc: next(n for n in sc['nodes'] if n['kind'] == 'bar')
        crowd = lambda sc: next(n for n in sc['nodes'] if n['kind'] == 'crowd')
        for change in (lambda sc: bar(sc).update(dur='1s"/><script>'), lambda sc: crowd(sc).update(h=0, dx=0, dy=0),
                       lambda sc: crowd(sc).update(h=-5), lambda sc: sc['nodes'].append('x'), lambda sc: sc['phrases'].append({}),
                       lambda sc: sc['nodes'][0].update(pos=[float('nan'), 1]), lambda sc: bar(sc).update(to=float('inf')),
                       lambda sc: sc['nodes'][0].update(w='広い'), lambda sc: sc['edges'][0].update(bend='大'),
                       lambda sc: sc['edges'][0].update(color='pink'), lambda sc: sc['nodes'][0].update(label=5),
                       lambda sc: sc['states'][0].update(at=[0, 5]), lambda sc: sc.update(color='pink')):
            self.assertNotEqual(errs(change), [])
        for q in ([], {'slug': 'x', 'title': 'x', 'scenes': 5}, {'slug': 'x', 'title': 'x', 'scenes': ['x']}):
            self.assertNotEqual(check.check(q), [])

    def test_person_and_quote_values_are_checked(self):
        base = load(next(p for p in EXAMPLES if 'yozan' in str(p)))
        evil = 'x.jpg" onerror="alert(1)'
        for change in (lambda q: q['person'].update(portrait={'file': evil}), lambda q: q['person'].update(portrait={'file': '../x.jpg'}),
                       lambda q: q.update(person='x'), lambda q: q.update(quote=[]), lambda q: q['quote'].update(circle={}),
                       lambda q: q['quote'].update(circle={'line': 99, 'text': 'x', 'note': 'y'}),
                       lambda q: next(sc for sc in q['scenes'] if sc['type'] == 'quote').update(person_at=['x']),
                       lambda q: next(sc for sc in q['scenes'] if sc['type'] == 'quote').update(person_at=[]),
                       lambda q: next(sc for sc in q['scenes'] if sc['type'] == 'quote').update(person_at='x')):
            q = json.loads(json.dumps(base))
            change(q)
            self.assertNotEqual(check.check(q), [])
        self.assertEqual(scenes.esc('a"b\'c'), 'a&quot;b&#39;c')

    def test_whatever_passes_check_can_be_built(self):
        """値を1つずつ壊しても、check は例外を出さず、通したものは必ず組み立てられ、細工した字はそのまま HTML に出ない。"""
        evil = '"><script>x</script>'
        junk = (None, evil, -1, 1e308, float('nan'), [], {})

        def walk(v, path=()):
            if isinstance(v, dict):
                for k in v:
                    yield path + (k,)
                    yield from walk(v[k], path + (k,))
            elif isinstance(v, list):
                for i in range(len(v)):
                    yield path + (i,)
                    yield from walk(v[i], path + (i,))
        for p in EXAMPLES:
            base = load(p)
            base['scenes'] = [sc for sc in base['scenes'] if sc['type'] == 'quote'] or base['scenes'][-1:]   # 速さのため、引用の場面と、解説の場面1つ
            self.assertEqual(check.check(base), [], p)
            for path in list(walk(base)):
                for j in junk:
                    q = json.loads(json.dumps(base))
                    at = q
                    for k in path[:-1]:
                        at = at[k]
                    at[path[-1]] = j
                    if check.check(q):
                        continue
                    check.quality(q)
                    seg = {x['id']: x for x in check.estimate_segments(q)['slides']}
                    html = ''.join(scenes.render_scene(q, sc, seg[sc['id']], i) for i, sc in enumerate(q['scenes']))
                    self.assertNotIn('<script', html, path)

    def test_density_flags_thin_scene(self):
        sc = self.scene()
        sc['nodes'], sc['edges'], sc['states'] = sc['nodes'][:1], [], []
        (_, m, _, per), = check.density({'scenes': [sc]})
        self.assertLess(per, check.DENSE)

    def test_dense_example_meets_the_target(self):
        q = load(next(p for p in EXAMPLES if 'dns' in str(p)))
        rows = check.density(q)
        self.assertGreaterEqual(max(m for _, m, _, _ in rows), 40)


class Reproducible(unittest.TestCase):
    """合格した見本と同じものが、いまのコードからも出ること。"""

    def test_examples_pass_the_quality_gate(self):
        for p in EXAMPLES:
            q = load(p)
            self.assertEqual(check.quality(q, voice.load_timing(p.parent, q)), [], p)

    def test_examples_have_a_voice_lock_that_matches_the_script(self):
        for p in EXAMPLES:
            lock = p.parent / voice.LOCK
            self.assertTrue(lock.exists(), f'{lock} がない。voice を実行して Git に入れる')
            self.assertTrue(voice.matches(load(lock), load(p)), f'{lock} が台本と合わない。voice --update-lock')

    def test_golden(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location('update_golden', ROOT / 'scripts' / 'update_golden.py')
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        want = load(ROOT / 'tests' / 'golden' / 'golden.json')
        self.assertEqual(mod.style(), want.pop('style')['sha256'],
                         '色・大きさ・動きが変わった。意図した変更なら、書き出してコマを確かめてから python3 scripts/update_golden.py')
        got = mod.snapshot()
        self.assertEqual(sorted(got), sorted(want))
        for name in want:
            self.assertEqual(got[name]['scenes'], want[name]['scenes'], f'{name}: 要素の数が変わった')
            self.assertEqual(got[name]['html_sha256'], want[name]['html_sha256'],
                             f'{name}: 絵が変わった。意図した変更なら、書き出してコマを確かめてから python3 scripts/update_golden.py')

    def test_stale_timing_is_not_used(self):
        p = next(p for p in EXAMPLES if 'dns' in str(p))
        q = load(p)
        q['scenes'][0]['phrases'][0]['text'] += '（直した）'
        self.assertFalse(voice.matches(load(p.parent / voice.LOCK), q))

    def test_edited_or_broken_timing_is_not_used(self):
        p = next(p for p in EXAMPLES if 'dns' in str(p))
        q, lock = load(p), load(p.parent / voice.LOCK)
        q2 = json.loads(json.dumps(q))
        q2['scenes'][0]['phrases'][0]['tts'] = 'べつの読み'          # 読ませ方だけ変えても、古い記録は使わない
        self.assertFalse(voice.matches(lock, q2))
        short = json.loads(json.dumps(lock))
        short['slides'][0]['slide_duration'] = 0.2                   # 句より短い場面
        self.assertFalse(voice.matches(short, q))
        fast = json.loads(json.dumps(lock))
        for ph in fast['slides'][0]['phrases']:
            ph['offset'], ph['duration'] = 0.0, 0.01                 # 読めない速さ
        self.assertFalse(voice.matches(fast, q))
        quick = json.loads(json.dumps(lock))
        for s in quick['slides']:                                    # 手で詰めた記録（1秒 20 字）
            t = 0.0
            for ph in s['phrases']:
                ph['offset'], ph['duration'] = round(t, 3), len(ph['text']) / 20
                t += ph['duration']
            s['slide_duration'] = t
        self.assertFalse(voice.matches(quick, q))
        nan = json.loads(json.dumps(lock))
        nan['slides'][0]['phrases'][0]['duration'] = float('nan')
        self.assertFalse(voice.matches(nan, q))
        self.assertFalse(voice.matches({'script': voice.fingerprint(q), 'slides': ['x']}, q))
        old = json.loads(json.dumps(lock))
        del old['script']                                            # 台本の指紋がない記録
        self.assertFalse(voice.matches(old, q))

    def test_bent_arrow_and_part_labels_are_checked(self):
        sc = {'id': 's01', 'type': 'graph', 'headline': '曲げた矢印', 'phrases': [{'text': 'あいうえおかきくけこ'}],
              'nodes': [{'id': 'a', 'kind': 'box', 'label': '左', 'pos': [0, 1], 'at': [0, 'あ']},
                        {'id': 'b', 'kind': 'box', 'label': '右', 'pos': [2, 1], 'at': [0, 'い']},
                        {'id': 'mid', 'kind': 'box', 'label': 'まんなか', 'pos': [1, 1], 'at': [0, 'う']},
                        {'id': 'cpu', 'kind': 'bar', 'label': 'まんなかの上の長い字', 'to': 50, 'pos': [1.6, 1], 'at': [0, 'え']}],
              'edges': [{'from': 'a', 'to': 'b', 'bend': 0.001, 'at': [0, 'お']}]}
        q = {'slug': 'x', 'title': 'x', 'scenes': [sc]}
        text = '\n'.join(scenes.layout_issues(q, sc, check.estimate_segments(q)['slides'][0]))
        self.assertIn('矢印「a→b」が「mid」の上を通っている', text)
        self.assertIn('「mid」と「cpu の字」が重なっている', text)

    def test_layout_check_finds_overlap_and_crossing(self):
        sc = {'id': 's01', 'type': 'graph', 'headline': '重なり', 'phrases': [{'text': 'あいうえおかきくけこ'}],
              'nodes': [{'id': 'a', 'kind': 'box', 'label': '左', 'pos': [0, 1], 'at': [0, 'あ']},
                        {'id': 'b', 'kind': 'box', 'label': '右', 'pos': [2, 1], 'at': [0, 'い']},
                        {'id': 'mid', 'kind': 'box', 'label': 'まんなか', 'pos': [1, 1], 'at': [0, 'う']},
                        {'id': 'dup', 'kind': 'box', 'label': '重ね', 'pos': [0.1, 1.1], 'at': [0, 'え']}],
              'edges': [{'from': 'a', 'to': 'b', 'at': [0, 'お']}]}
        q = {'slug': 'x', 'title': 'x', 'scenes': [sc]}
        text = '\n'.join(scenes.layout_issues(q, sc, check.estimate_segments(q)['slides'][0]))
        self.assertIn('「a」と「dup」が重なっている', text)
        self.assertIn('矢印「a→b」が「mid」の上を通っている', text)

    def test_versions_lock_matches_requirements_and_package(self):
        lock = load(ROOT / 'versions.lock.json')
        req = (ROOT / 'requirements.txt').read_text(encoding='utf-8')
        for pkg, v in lock['python'].items():
            self.assertRegex(req, rf'(?m)^{re.escape(pkg)}(\[\w+\])?=={re.escape(v)}$')
        self.assertEqual(load(ROOT / 'package.json')['devDependencies']['hyperframes'], lock['node']['hyperframes'])


class Design(unittest.TestCase):
    def test_tokens_drive_palette(self):
        t = json.loads((STYLE / 'tokens.json').read_text(encoding='utf-8'))
        self.assertEqual(scenes.PAL['blue'], tuple(t['color']['roles']['blue']))
        self.assertEqual(scenes.SW, t['stroke']['width'])
        for f in t['font'].values():
            self.assertEqual(f['license'], 'OFL-1.1')

    def test_css_paper_matches_tokens(self):
        t = json.loads((STYLE / 'tokens.json').read_text(encoding='utf-8'))
        self.assertIn(t['canvas']['paper'], (STYLE / 'rakugaki.css').read_text(encoding='utf-8'))


class Repository(unittest.TestCase):
    def test_skill_copies_match(self):
        src = ROOT / 'skills' / 'code-as-video' / 'SKILL.md'
        for t in ('.agents/skills', '.claude/skills'):
            self.assertEqual((ROOT / t / 'code-as-video' / 'SKILL.md').read_bytes(), src.read_bytes(),
                             f'{t} が古い。python3 scripts/sync_skill.py を実行する')

    def test_skill_frontmatter(self):
        text = (ROOT / 'skills' / 'code-as-video' / 'SKILL.md').read_text(encoding='utf-8')
        head = text.split('---')[1]
        self.assertIn('name: code-as-video', head)
        self.assertIn('description:', head)

    def test_no_private_data_in_tracked_files(self):
        """鍵・メールアドレス・手元の絶対パスが、Git に入るファイルにないこと。"""
        try:
            files = subprocess.check_output(['git', 'ls-files', '-co', '--exclude-standard'], cwd=ROOT).decode().split('\n')
        except (OSError, subprocess.CalledProcessError):
            self.skipTest('git がない')
        pat = re.compile(r'[\w.+-]+@[\w-]+\.[\w.]+\w|/home/[a-z]|/Users/[A-Za-z]|C:\\\\Users|'
                         r'sk-[A-Za-z0-9]{16,}|gh[pousr]_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY')
        allow = ('@excalidraw/excalidraw@0.18.1', '@fontsource/xiaolai@5.2.1')
        for f in filter(None, files):
            p = ROOT / f
            if p.suffix in ('.png', '.jpg', '.woff2', '.ttf', '.mp4', '.wav') or p.name == 'package-lock.json' or not p.is_file():
                continue
            text = p.read_text(encoding='utf-8', errors='ignore')
            for a in allow:
                text = text.replace(a, '')
            m = pat.search(text) if p.name != 'test_style_rakugaki.py' else None
            self.assertIsNone(m, f'{f}: {m.group(0) if m else ""}')

    def test_generated_dirs_ignored(self):
        ig = (ROOT / '.gitignore').read_text(encoding='utf-8')
        for d in ('build/', '.cache/', 'node_modules/'):
            self.assertIn(d, ig)


if __name__ == '__main__':
    unittest.main()
