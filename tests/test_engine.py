"""土台（code_as_video）のテスト: スタイルの読み込み、共通の点検、札ならべの点検、命令。声・書き出しは使わない。"""
import contextlib
import io
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from code_as_video import assets, check, cli, styles

ROOT = Path(__file__).resolve().parent.parent
FUDA = ROOT / 'styles' / 'fuda' / 'examples'


def load(p):
    return json.loads(Path(p).read_text(encoding='utf-8'))


def quiet(f, *a):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        rc = f(*a)
    return rc, out.getvalue() + err.getvalue()


class Styles(unittest.TestCase):
    def test_both_styles_are_found(self):
        self.assertEqual(styles.available()[:2], ['fuda', 'rakugaki'])
        for name in ('rakugaki', 'fuda'):
            st = styles.load(name)
            self.assertTrue(st.css.is_file(), name)
            self.assertIn('width', st.tokens['canvas'])
            self.assertTrue(st.examples)
            for ex in st.examples.values():
                self.assertTrue((st.folder / 'examples' / ex / 'video.json').is_file(), ex)

    def test_default_style_is_rakugaki(self):
        self.assertEqual(styles.of({}).name, 'rakugaki')

    def test_unknown_or_unsafe_style_name(self):
        for bad in ('nope', '../fuda', 'Fuda', 'a b'):
            q = {'slug': 'x', 'title': 'x', 'style': bad, 'scenes': [{'id': 's01', 'phrases': [{'text': 'あ'}]}]}
            self.assertTrue(check.check(q), bad)

    def test_style_outside_the_repository(self):
        """CODE_AS_VIDEO_STYLES に書いたフォルダのスタイルも読める。点検が無いスタイルは、組んでみて確かめる。"""
        d = Path(tempfile.mkdtemp())
        try:
            s = d / 'plain'
            s.mkdir()
            (s / 'plain.css').write_text('.slide{}', encoding='utf-8')
            (s / 'scenes.py').write_text(
                'from pathlib import Path\n'
                'TOKENS = {"canvas": {"width": 1920, "height": 1080, "fps": 30}, "font": {}}\n'
                'CSS = Path(__file__).parent / "plain.css"\n'
                'def render_scene(q, sc, seg, idx):\n'
                '    if sc.get("boom"):\n'
                '        raise ValueError("boom")\n'
                '    return "<section></section>"\n', encoding='utf-8')
            old = os.environ.get('CODE_AS_VIDEO_STYLES')
            os.environ['CODE_AS_VIDEO_STYLES'] = str(d)
            styles._CACHE.pop('plain', None)
            try:
                q = {'slug': 'x', 'title': 'x', 'style': 'plain', 'scenes': [{'id': 's01', 'phrases': [{'text': 'あ'}]}]}
                self.assertEqual(check.check(q), [])
                self.assertEqual(check.quality(q), [])
                self.assertEqual(check.gates(q), (None, None))
                q['scenes'][0]['boom'] = True
                self.assertIn('組み立てられない', '\n'.join(check.check(q)))
            finally:
                styles._CACHE.pop('plain', None)
                if old is None:
                    del os.environ['CODE_AS_VIDEO_STYLES']
                else:
                    os.environ['CODE_AS_VIDEO_STYLES'] = old
        finally:
            shutil.rmtree(d)


class Common(unittest.TestCase):
    def test_base_checks_names_and_phrases(self):
        self.assertIn('slug', '\n'.join(check.check({'slug': '../x', 'title': 'x', 'scenes': [{'id': 's01', 'phrases': [{'text': 'あ'}]}]})))
        self.assertIn('phrases', '\n'.join(check.check({'slug': 'x', 'title': 'x', 'scenes': [{'id': 's01', 'phrases': []}]})))
        self.assertIn('重なって', '\n'.join(check.check({'slug': 'x', 'title': 'x', 'style': 'fuda', 'scenes': [
            {'id': 's01', 'phrases': [{'text': 'あ'}], 'items': []}, {'id': 's01', 'phrases': [{'text': 'い'}], 'items': []}]})))


class Fuda(unittest.TestCase):
    def q(self):
        return load(FUDA / 'asset-demo' / 'video.json')

    def test_examples_pass(self):
        for p in sorted(FUDA.glob('*/video.json')):
            self.assertEqual(check.check(load(p)), [], p)

    def test_values_that_go_into_html_are_checked(self):
        bad = [('tilt', '0deg)"><script>'), ('x', '10px'), ('w', float('nan')), ('shape', 'star'), ('at', [9, 'あ']), ('id', 'a"b')]
        for k, v in bad:
            q = self.q()
            q['scenes'][1]['items'][0][k] = v
            self.assertTrue(check.check(q), k)

    def test_card_state_must_be_a_known_color(self):
        q = load(FUDA / 'kana-kanji-henkan' / 'video.json')
        found = []

        def walk(v):
            if isinstance(v, dict):
                if 'state' in v:
                    found.append(v)
                for x in v.values():
                    walk(x)
            elif isinstance(v, list):
                for x in v:
                    walk(x)
        walk(q)
        self.assertTrue(found)
        found[0]['state'] = 'accent" onmouseover="alert(1)'
        self.assertTrue(any('state' in e for e in check.check(q)))

    def test_card_state_is_escaped(self):
        from styles.fuda import scenes as fuda
        html = fuda.card_html('札', 40, [('x" onload="y', 0, None)])
        self.assertNotIn('" onload="', html)

    def test_unknown_item_and_ground(self):
        q = self.q()
        q['scenes'][0]['items'][0]['type'] = 'video'
        self.assertIn('type', '\n'.join(check.check(q)))
        q = self.q()
        q['scenes'][0]['ground'] = 'red'
        self.assertIn('ground', '\n'.join(check.check(q)))

    def test_text_is_escaped(self):
        from styles.fuda import scenes as fuda
        q = assets.resolve(self.q(), FUDA / 'asset-demo')
        q['scenes'][0]['step'] = '<b>"x"</b>'
        sc = q['scenes'][0]
        seg = check.estimate_segments(q)['slides'][0]
        html = fuda.render_scene(q, sc, seg, 0)
        self.assertNotIn('<b>"x"', html)

    def test_layout_gate_without_density(self):
        self.assertTrue(check.has_quality(self.q()))
        self.assertEqual(check.gates(self.q()), (None, None))


class Assets(unittest.TestCase):
    def test_unsafe_paths_are_rejected(self):
        q = {'slug': 'x', 'title': 'x', 'scenes': [{'id': 's01', 'phrases': [{'text': 'あ'}], 'nodes': [
            {'id': 'a', 'kind': 'image', 'asset': 'p', 'pos': [0, 0]}]}]}
        for f in ('assets/../secret.png', 'assets/a".png', '/etc/x.png'):
            errs, _ = assets.problems(q, ROOT, {'p': {'file': f, 'kind': 'icon'}})
            self.assertTrue(errs, f)
        errs, _ = assets.problems(q, ROOT, {'bad name': {'file': 'assets/a.png', 'kind': 'icon'}})
        self.assertTrue(any('名前' in e for e in errs))

    def test_values_that_are_neither_a_name_nor_a_path_are_rejected(self):
        for v in ('https:evil.example', 'ロゴ', 'a b'):
            q = {'slug': 'x', 'title': 'x', 'scenes': [{'id': 's01', 'phrases': [{'text': 'あ'}], 'nodes': [
                {'id': 'a', 'kind': 'image', 'img': v, 'pos': [0, 0]}]}]}
            errs, _ = assets.problems(q, ROOT, {})
            self.assertTrue(errs, v)


class Commands(unittest.TestCase):
    def test_new_with_a_style_copies_the_example_and_its_asset_list(self):
        d = Path(tempfile.mkdtemp())
        try:
            rc, _ = quiet(cli.main, ['new', str(d / 'demo'), '--style', 'fuda', '--like', 'assets'])
            self.assertEqual(rc, 0)
            q = load(d / 'demo' / 'video.json')
            self.assertEqual((q['slug'], q['style']), ('demo', 'fuda'))
            self.assertTrue((d / 'demo' / 'assets.json').is_file())
            rc, out = quiet(cli.main, ['new', str(d / 'demo2'), '--style', 'fuda', '--like', 'quote'])
            self.assertEqual(rc, 1)
            self.assertIn('見本の型', out)
        finally:
            shutil.rmtree(d)

    def test_styles_command(self):
        rc, out = quiet(cli.main, ['styles'])
        self.assertEqual(rc, 0)
        self.assertIn('rakugaki', out)
        self.assertIn('fuda', out)

    def test_check_command_on_every_example(self):
        for p in sorted((ROOT / 'styles').glob('*/examples/*/video.json')):
            rc, out = quiet(cli.main, ['check', str(p.parent), '--strict'])
            self.assertEqual(rc, 0, f'{p}\n{out}')


if __name__ == '__main__':
    unittest.main()
