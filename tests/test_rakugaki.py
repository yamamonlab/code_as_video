"""声の道具・書体・書き出しを使わずに確かめられる所のテスト。  npm test"""
import copy
import json
import re
import subprocess
import unittest
from pathlib import Path

from rakugaki import check, review, scenes

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = sorted((ROOT / 'examples').glob('*/video.json'))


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


class Design(unittest.TestCase):
    def test_tokens_drive_palette(self):
        t = json.loads((ROOT / 'design-system' / 'tokens.json').read_text(encoding='utf-8'))
        self.assertEqual(scenes.PAL['blue'], tuple(t['color']['roles']['blue']))
        self.assertEqual(scenes.SW, t['stroke']['width'])
        for f in t['font'].values():
            self.assertEqual(f['license'], 'OFL-1.1')

    def test_css_paper_matches_tokens(self):
        t = json.loads((ROOT / 'design-system' / 'tokens.json').read_text(encoding='utf-8'))
        self.assertIn(t['canvas']['paper'], (ROOT / 'design-system' / 'rakugaki-video.css').read_text(encoding='utf-8'))


class Repository(unittest.TestCase):
    def test_skill_copies_match(self):
        src = ROOT / 'skills' / 'rakugaki-video' / 'SKILL.md'
        for t in ('.agents/skills', '.claude/skills'):
            self.assertEqual((ROOT / t / 'rakugaki-video' / 'SKILL.md').read_bytes(), src.read_bytes(),
                             f'{t} が古い。python3 scripts/sync_skill.py を実行する')

    def test_skill_frontmatter(self):
        text = (ROOT / 'skills' / 'rakugaki-video' / 'SKILL.md').read_text(encoding='utf-8')
        head = text.split('---')[1]
        self.assertIn('name: rakugaki-video', head)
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
            m = pat.search(text) if p.name != 'test_rakugaki.py' else None
            self.assertIsNone(m, f'{f}: {m.group(0) if m else ""}')

    def test_generated_dirs_ignored(self):
        ig = (ROOT / '.gitignore').read_text(encoding='utf-8')
        for d in ('build/', '.cache/', 'node_modules/'):
            self.assertIn(d, ig)


if __name__ == '__main__':
    unittest.main()
