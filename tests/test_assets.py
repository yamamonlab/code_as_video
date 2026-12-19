"""本物の画像を取り込むしくみ（rakugaki/assets.py）のテスト。声・書き出しは使わない。"""
import json
import shutil
import struct
import tempfile
import unittest
import zlib
from pathlib import Path

from code_as_video import assets, review
from styles.rakugaki import check, scenes

ROOT = Path(__file__).resolve().parent.parent
DEMO = ROOT / 'styles' / 'fuda' / 'examples' / 'asset-demo'


def png(path, w, h, alpha):
    raw = b''.join(b'\x00' + b'\x00' * (w * (4 if alpha else 3)) for _ in range(h))
    def chunk(t, d):
        return struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    path.write_bytes(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 6 if alpha else 2, 0, 0, 0))
                     + chunk(b'IDAT', zlib.compress(raw)) + chunk(b'IEND', b''))


def graph(nodes):
    return {'slug': 't', 'title': 't', 'sources': ['x'], 'scenes': [{
        'id': 's01', 'type': 'graph', 'headline': '見出し',
        'phrases': [{'text': 'アルファの論文を読む'}], 'nodes': nodes}]}


MANIFEST = {
    'alpha': {'file': 'assets/alpha.png', 'kind': 'logo', 'what': 'Alpha のロゴ', 'source': 'https://example.com/brand', 'credit': 'Alpha', 'license': '商標'},
    'paper': {'file': 'assets/paper.png', 'kind': 'document', 'what': '論文の1ページ目', 'source': '自作', 'credit': 'me', 'license': '自作'},
}


class Assets(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        (self.dir / 'assets').mkdir()
        (self.dir / 'assets.json').write_text(json.dumps(MANIFEST), encoding='utf-8')
        png(self.dir / 'assets' / 'alpha.png', 40, 20, True)

    def tearDown(self):
        shutil.rmtree(self.dir)

    def q(self):
        return graph([
            {'id': 'a', 'kind': 'box', 'label': 'Alpha', 'img': 'alpha', 'pos': [0, 0], 'at': [0, 'アルファ']},
            {'id': 'p', 'kind': 'image', 'asset': 'paper', 'w': 200, 'label': '論文', 'pos': [1, 0], 'at': [0, '論文']}])

    def test_reads_size_and_alpha(self):
        self.assertEqual(assets.info(self.dir / 'assets' / 'alpha.png'), (40, 20, True))
        png(self.dir / 'x.png', 30, 10, False)
        self.assertEqual(assets.info(self.dir / 'x.png'), (30, 10, False))
        self.assertEqual(assets.info(DEMO / 'assets' / 'paper-page.svg')[:2], (850.0, 1100.0))

    def test_missing_file_is_named_with_what_to_get(self):
        errs, warns = assets.problems(self.q(), self.dir)
        self.assertEqual(errs, [])
        self.assertEqual(assets.missing(self.q(), self.dir), ['paper'])
        self.assertTrue(any('論文の1ページ目' in w for w in warns))

    def test_unknown_name_and_missing_source_are_errors(self):
        m = dict(MANIFEST, beta={'file': 'assets/b.png', 'kind': 'logo'})
        q = self.q()
        q['scenes'][0]['nodes'][0]['img'] = 'gamma'
        errs, _ = assets.problems(q, self.dir, m)
        self.assertTrue(any('gamma' in e for e in errs))
        self.assertTrue(any('beta' in e and 'source' in e for e in errs))

    def test_file_outside_assets_dir_is_an_error(self):
        errs, _ = assets.problems(self.q(), self.dir, {'alpha': dict(MANIFEST['alpha'], file='logo.png')})
        self.assertTrue(any('assets/' in e for e in errs))

    def test_resolve_names_to_paths_and_aspect(self):
        q = assets.resolve(self.q(), self.dir)
        a, p = q['scenes'][0]['nodes']
        self.assertEqual(a['img'], 'assets/alpha.png')
        self.assertEqual(a['_aspect'], 2.0)
        self.assertEqual(p['src'], 'assets/paper.png')
        self.assertNotIn('asset', p)

    def test_draft_puts_a_placeholder(self):
        out = self.dir / 'build' / 'video'
        q = assets.resolve(self.q(), self.dir, draft=True, out_dir=out)
        p = q['scenes'][0]['nodes'][1]
        self.assertTrue(p['src'].startswith('assets/_missing/'))
        self.assertTrue((out / p['src']).is_file())

    def test_image_node_renders_and_counts(self):
        q = assets.resolve(self.q(), self.dir)
        self.assertEqual(check.check(q), [])
        seg = {'id': 's01', 'phrases': [{'text': 'アルファの論文を読む', 'offset': 0.3, 'duration': 2.0}], 'slide_duration': 3.0}
        html = scenes.render_scene(q, q['scenes'][0], seg, 0)
        self.assertIn('href="assets/alpha.png"', html)
        self.assertIn('href="assets/paper.png"', html)
        self.assertEqual(check.marks(self.q()['scenes'][0]), 1 + 3 + 2)   # 見出し、箱（箱・字・img）、画像（画像・字）

    def test_image_node_tilt_and_id_are_checked(self):
        for k, v in (('tilt', '5" onload="x'), ('tilt', float('inf')), ('id', 'a" onload="x'), ('id', '')):
            q = assets.resolve(self.q(), self.dir)
            q['scenes'][0]['nodes'][1][k] = v
            self.assertTrue(check.check(q), (k, v))

    def test_image_node_tilt_renders_as_a_number(self):
        q = assets.resolve(self.q(), self.dir)
        q['scenes'][0]['nodes'][1].update(shape='circle', tilt=-4)
        self.assertEqual(check.check(q), [])
        seg = {'id': 's01', 'phrases': [{'text': 'アルファの論文を読む', 'offset': 0.3, 'duration': 2.0}], 'slide_duration': 3.0}
        html = scenes.render_scene(q, q['scenes'][0], seg, 0)
        self.assertIn('rotate(-4 ', html)

    def test_script_lists_the_images(self):
        review.write(self.q(), self.dir / 'script.md')
        text = (self.dir / 'script.md').read_text(encoding='utf-8')
        self.assertIn('## 使う画像', text)
        self.assertIn('まだ無い', text)

    def test_credits(self):
        self.assertIn('https://example.com/brand', assets.credits(self.q(), self.dir))

    def test_candidates_find_names_without_images(self):
        q = graph([{'id': 'a', 'kind': 'box', 'label': 'ChatGPT', 'pos': [0, 0]},
                   {'id': 'b', 'kind': 'box', 'label': 'DNS', 'pos': [1, 0]},
                   {'id': 'c', 'kind': 'box', 'label': 'Alpha', 'img': 'alpha', 'pos': [2, 0]}])
        words = [w for _, w in assets.candidates(q, MANIFEST)]
        self.assertEqual(words, ['ChatGPT'])


class Demo(unittest.TestCase):
    def test_fuda_asset_demo_is_complete(self):
        q = json.loads((DEMO / 'video.json').read_text(encoding='utf-8'))
        errs, warns = assets.problems(q, DEMO)
        self.assertEqual(errs, [])
        self.assertEqual(warns, [])

    def test_fuda_zoom_and_marks_render(self):
        from styles.fuda import scenes as fuda
        q = assets.resolve(json.loads((DEMO / 'video.json').read_text(encoding='utf-8')), DEMO)
        sc = q['scenes'][2]
        seg = {'id': sc['id'], 'slide_duration': 12.0,
               'phrases': [{'text': p['text'], 'offset': i * 3.0, 'duration': 2.5} for i, p in enumerate(sc['phrases'])]}
        html = fuda.render_scene(q, sc, seg, 2)
        self.assertIn('fd-zoom', html)
        self.assertEqual(html.count('class="fd-mark"'), 2)
        self.assertNotIn('Math.random', html)


if __name__ == '__main__':
    unittest.main()
