"""自由に描く場面、音、画面の測り方のテスト。ブラウザ・声・書き出しは使わない。"""
import contextlib
import io
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
import wave
from array import array
from pathlib import Path
from unittest.mock import patch

from code_as_video import ROOT, assemble, assets, check, cli, free, look, render, review, sound, story, styles, tts, voice
from .test_engine import load, quiet

EXAMPLES = ROOT / 'styles/free/examples'
CANVAS = {'width': 1920, 'height': 1080, 'fps': 30}


def script(**scene):
    return {'slug': 'demo', 'title': '例', 'style': 'free', 'scenes': [
        {'id': 's01', 'type': 'free', 'shows': '丸が右へ動く', 'phrases': [{'text': '丸が、右へ動きます。'}], **scene}]}


class Project(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.proj = Path(tmp.name) / 'demo'
        (self.proj / 'scenes').mkdir(parents=True)

    def write(self, name, text):
        path = self.proj / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text if isinstance(text, str) else json.dumps(text, ensure_ascii=False), encoding='utf-8')
        return path

    def build(self, q):
        """無音の声で、書体を使わずに組む。"""
        with contextlib.redirect_stdout(io.StringIO()):
            voice.record(q, self.proj / 'build', tts.get('silent'))
        with patch.object(assemble, 'subset_fonts') as fonts:
            assemble.assemble(q, self.proj / 'build')
        return self.proj / 'build/video', fonts


class Script(Project):
    def test_examples_pass_and_can_be_copied(self):
        for like in ('blank', 'town'):
            with self.subTest(like=like):
                path = self.proj.parent / like
                self.assertEqual(quiet(cli.main, ['new', str(path), '--style', 'free', '--like', like])[0], 0)
                rc, log = quiet(cli.main, ['check', str(path), '--strict'])
                self.assertEqual(rc, 0, log)
        self.assertTrue((path / 'sound.py').is_file() and (path / 'scenes/town.js').is_file())
        self.assertTrue(voice.matches(load(path / voice.LOCK), load(path / 'video.json')))

    def test_new_starts_from_the_blank_page(self):
        path = self.proj.parent / 'fresh'
        self.assertEqual(quiet(cli.main, ['new', str(path), '--style', 'free'])[0], 0)
        self.assertEqual(len(load(path / 'video.json')['scenes']), 1)

    def test_mistakes_are_named(self):
        for scene, word in [({'shows': ''}, 'shows'), ({'nodes': []}, '未知の項目 nodes'), ({'file': '../x.html'}, 'file'),
                            ({'cues': {'go': [3, '丸']}}, 'go'), ({'cues': {'go': [0, '無い語']}}, 'go'), ({'images': {'a': 'x'}}, 'images')]:
            with self.subTest(word=word):
                self.assertIn(word, '\n'.join(check.check(script(**scene))))
        self.assertEqual(check.check(script(cues={'go': [0, '右'], 'end': [0, '$', -.2]})), [])

    def test_canvas_size_needs_every_scene_to_be_free(self):
        self.assertEqual(check.check(dict(script(), canvas={'width': 1080, 'height': 1920})), [])
        for bad in ({'width': 1081}, {'height': 99999}, {'fps': 0}, {'depth': 3}, 'wide'):
            self.assertTrue(check.check(dict(script(), canvas=bad)), bad)
        q = load(ROOT / 'styles/rakugaki/examples/dns-no-shikumi/video.json')
        self.assertTrue(check.check(dict(q, canvas={'width': 1080, 'height': 1920})))

    def test_free_scenes_mix_with_a_style(self):
        """スタイルの部品の場面と並べても、スタイルの点検は自由な場面を見ない。"""
        q = load(ROOT / 'styles/rakugaki/examples/dns-no-shikumi/video.json')
        alone = check.quality(q)
        q['scenes'].insert(1, script(id='s99')['scenes'][0])
        self.assertEqual((check.check(q), check.quality(q)), ([], alone))
        self.assertNotIn('s99', [row[0] for row in check.density(q)])

    def test_shared_story_accepts_free_scenes(self):
        raw = load(ROOT / 'examples/process/video.json')
        raw['scenes'].append(script(id='s99')['scenes'][0])
        source = story.parse(raw)
        for name in ('rakugaki', 'fuda'):
            self.assertEqual(check.check(story.project(source, name)), [], name)

    def test_script_for_people_shows_the_picture_in_words(self):
        review.write(script(), self.proj / 'script.md')
        self.assertIn('丸が右へ動く', (self.proj / 'script.md').read_text(encoding='utf-8'))


class Files(Project):
    def problems(self, html, **scene):
        self.write('scenes/s01.html', html)
        return '\n'.join(free.problems(script(**scene), self.proj))

    def test_only_what_breaks_the_video_is_stopped(self):
        self.assertIn('まだ無い', '\n'.join(free.problems(script(), self.proj)))
        self.assertIn('中身だけ', self.problems('<html><body></body></html>'))
        self.assertIn('images に無い', self.problems('<img src="{{image:logo}}">'))
        for outside in ('<script src="https://cdn.example.com/x.js"></script>', '<style>@import "//example.com/a.css";</style>',
                        '<style>a{background:url(https://example.com/a.png)}</style>', '<script type="module">import x from "https://example.com/x.js"</script>',
                        '<script>fetch("https://example.com/data.json")</script>'):
            self.assertIn('外から', self.problems(outside), outside)
        # 絵の作りには口を出さない。URL の字、SVG の名前空間も止めない
        for fine in ('<canvas></canvas><script>cav.scene(() => () => {})</script>', '<p>出典 https://example.com/</p>',
                     '<svg xmlns="http://www.w3.org/2000/svg"></svg>', '<div class="anything" style="color:#123456">字</div>'):
            self.assertEqual(self.problems(fine), '', fine)

    def test_materials_need_a_record(self):
        self.write('scenes/s01.html', '<img src="./assets/cat.png">')
        self.write('assets/cat.png', 'x')
        self.assertIn('assets.json に無い', '\n'.join(assets.problems(script(), self.proj)[0]))
        cat = {'kind': 'photo', 'what': 'ねこ', 'file': 'assets/cat.png'}
        self.write('assets.json', {'cat': cat})
        self.assertIn('license', '\n'.join(assets.problems(script(), self.proj)[0]))
        self.write('assets.json', {'cat': dict(cat, source='https://example.com/cat', license='CC0')})
        self.assertEqual(assets.problems(script(), self.proj)[0], [])
        self.assertIn('ねこ', assets.credits(script(), self.proj))

    def test_everything_placed_needs_a_record(self):
        """プログラムで組み立てた道筋は字から分からないので、置いたものを全部、一覧と比べる。"""
        self.write('scenes/s01.html', '<script>for (const n of ["a", "b"]) load(`./assets/${n}.png`);</script>')
        for name in ('ねこ.png', 'my cat.png', 'three/three.module.js', 'three/LICENSE', '.DS_Store', '.cache/x'):
            self.write('assets/' + name, 'x')
        errs = '\n'.join(assets.problems(script(), self.proj)[0])
        self.assertEqual(errs.count('assets.json に無い'), 4, errs)
        (self.proj / 'assets/ねこ.png').unlink()
        (self.proj / 'assets/my cat.png').unlink()
        lib = {'kind': 'code', 'what': 'three.js', 'file': 'assets/three', 'source': 'https://example.com/three', 'license': 'MIT'}
        self.write('assets.json', {'three': lib})   # フォルダごとに1行でもよい
        errs, warns = assets.problems(script(), self.proj)
        self.assertEqual(errs, [])
        self.assertIn('使っている所が見つからない', '\n'.join(warns))
        self.assertIn('three.js', assets.credits(script(), self.proj))   # 使い方が読み取れなくても、出典は落とさない
        for use in ('/assets/three/three.module.js', './scenes/../assets/three/three.module.js', '../assets/three/three.module.js'):
            self.write('scenes/s01.html', f'<script type="module">import "{use}";</script>')
            self.assertEqual(assets.problems(script(), self.proj), ([], []), use)
        self.write('../shared/1.png', 'x')
        (self.proj / 'assets/lib').symlink_to(self.proj.parent / 'shared', target_is_directory=True)
        self.assertIn('assets/lib/1.png', '\n'.join(assets.problems(script(), self.proj)[0]))
        for n in range(2):
            (self.proj / f'assets/loop{n}').symlink_to('.', target_is_directory=True)
        (self.proj / 'scenes/old.html').symlink_to('gone.html')   # 切れたリンク
        self.assertEqual(len(assets.problems(script(), self.proj)[0]), 1)
        for name in ('assets/lib', 'assets/loop0', 'assets/loop1', 'scenes/old.html'):
            (self.proj / name).unlink()
        video, _ = self.build(script())
        self.assertEqual(sorted(p.name for p in (video / 'assets').rglob('*')), ['LICENSE', 'three', 'three.module.js'])   # 確かめていないものは写さない
        style = load(ROOT / 'styles/rakugaki/examples/dns-no-shikumi/video.json')
        self.write('assets.json', {})
        self.assertEqual(assets.problems(style, self.proj)[0], [])   # スタイルだけの動画は、これまでどおり

    def test_materials_are_found_wherever_they_are_used(self):
        self.write('scenes/s01.html', '<link rel="stylesheet" href="./scenes/look.css">')
        self.write('scenes/look.css', 'p { background: url(../assets/cat.png) }')
        self.write('assets/cat.png', 'x')
        self.assertIn('assets/cat.png', '\n'.join(assets.problems(script(), self.proj)[0]))
        self.assertEqual(free.problems(script(), self.proj), [])
        self.write('scenes/cat.png', 'x')   # 絵のコードの所に素材を置くと、出所の確認をすり抜ける
        self.write('scenes/.DS_Store', 'x')
        self.assertRegex('\n'.join(free.problems(script(), self.proj)), r'^scenes/cat\.png: .*assets\.json に書く$')

    def test_mistakes_do_not_become_tracebacks(self):
        for image in ({'src': ''}, {'asset': ''}, {'src': 3}, {}):
            self.assertIn('images', '\n'.join(check.check(script(images={'logo': image}))), image)
        (self.proj / 'scenes/s01.html').write_bytes('<p>字</p>'.encode('cp932'))
        self.write('video.json', script())
        rc, log = quiet(cli.main, ['check', str(self.proj)])
        self.assertEqual(rc, 1)
        self.assertIn('scenes/s01.html: 文字コードを UTF-8 にする', log)
        for name in ('assets.json', 'video.json'):
            for data, word in (('{"字"'.encode('cp932'), 'UTF-8'), (b'{', 'JSON として読めない')):
                (self.proj / name).write_bytes(data)
                rc, log = quiet(cli.main, ['check', str(self.proj)])
                self.assertEqual((rc, f'{name}: ' in log, word in log), (1, True, True), log)

    def test_a_sound_cannot_be_used_as_a_picture(self):
        self.write('scenes/s01.html', '<p></p>')
        self.write('assets/a.mp3', 'x')
        self.write('assets.json', {'bgm': {'kind': 'sound', 'what': '曲', 'file': 'assets/a.mp3', 'source': '自作', 'license': '自作'}})
        self.assertIn('画像ではない', '\n'.join(assets.problems(script(images={'x': {'asset': 'bgm'}}), self.proj)[0]))


class Build(Project):
    def test_scene_gets_the_times_of_the_voice(self):
        self.write('scenes/s01.html', '<h1 id="{{ID}}-t">見出し</h1>\n<script>\ncav.scene(() => () => {});\n</script>\n<script type="application/json">{"a": 1}</script>')
        self.write('scenes/lib/pen.js', 'const pen = "筆";')
        video, fonts = self.build(dict(script(cues={'go': [0, '右']}), canvas={'width': 1080, 'height': 1920, 'fps': 24}))
        html = (video / 'index.html').read_text(encoding='utf-8')
        for part in ('data-width="1080" data-height="1920"', 'data-fps="24"', 'id="s01-t"', '--p0:0.45s;', '<script src="./cav.js"></script>', '{"a": 1}'):
            self.assertIn(part, html)
        cue = float(re.search(r'--cue-go:([\d.]+)s', html)[1])
        self.assertGreater(cue, .45)
        data = json.loads(re.search(r'class="cav-data">(.*?)</script>', html)[1])
        self.assertEqual((data['W'], data['H'], data['cues']['go'], data['phrases'][0]['start']), (1080, 1920, cue, .45))
        self.assertTrue((video / 'scenes/lib/pen.js').is_file())
        self.assertLessEqual(set('見筆'), set(fonts.call_args.args[-1]))   # 台本の外の字も書体に入れる

    def test_page_scripts_become_files(self):
        """HyperFrames は、ページの中のスクリプトを1つにつないで移す。src で読む形にしておかないと、場面が真っ黒になる。"""
        q = script()
        q['scenes'].append(dict(q['scenes'][0], id='s02'))
        for sid in ('s01', 's02'):
            self.write(f'scenes/{sid}.html', '<canvas></canvas>\n<script>const pen = 1;\ncav.scene(() => () => {});</script>')
        video, _ = self.build(q)
        html = (video / 'index.html').read_text(encoding='utf-8')
        self.assertNotIn('cav.scene', html)
        for sid in ('s01', 's02'):
            self.assertIn(f'<script src="./cav/{sid}-1.js"></script>', html)
            code = (video / f'cav/{sid}-1.js').read_text(encoding='utf-8')
            self.assertTrue(code.startswith('\n(() => {const pen = 1;\ncav.scene('), code)   # 行の番号は元のファイルと同じ。名前は場面の中だけ
        q['scenes'].pop()
        self.build(q)
        self.assertEqual([p.name for p in (video / 'cav').iterdir()], ['s01-1.js'])

    def test_modules_tell_when_they_are_done(self):
        """module の最上位の await が済む前に、書き出しを始めない。"""
        note = '<!-- <script type="module">cav.scene("s01", 0)</script> <script>x()</script> -->'   # 注釈の中は動かないので、待たない
        self.write('scenes/s01.html', note + '<script type="module">\nawait 0; // 待つ</script>\n<script type="module" src="./scenes/a.js"></script>')
        self.write('scenes/a.js', 'cav.scene("s01", () => () => {});')
        html = (self.build(script())[0] / 'index.html').read_text(encoding='utf-8')
        data = json.loads(re.search(r'class="cav-data">(.*?)</script>', html)[1])
        self.assertEqual(data['modules'], ['s01-module-1', 's01-module-2'])
        self.assertIn(note, html)
        self.assertIn('// 待つ\n;cav.passed("s01-module-1");</script>', html)
        self.assertRegex(html, r'src="\./scenes/a\.js"></script><script type="module">await import\(.*\);cav\.passed\("s01-module-2"\);</script>')

    def test_materials_can_be_named_from_a_style_sheet(self):
        self.write('scenes/s01.html', '<link rel="stylesheet" href="./scenes/a/look.css"><img src="../assets/cat.png">')
        self.write('scenes/a/look.css', 'p { background: url("../../assets/cat.png"), url(./my-assets/x.png) }')
        self.write('assets/cat.png', 'x')
        self.write('assets.json', {'cat': {'kind': 'icon', 'what': 'ねこ', 'file': 'assets/cat.png'}})
        video, _ = self.build(script())
        self.assertEqual((video / 'scenes/a/look.css').read_text(encoding='utf-8'), 'p { background: url("/assets/cat.png"), url(./my-assets/x.png) }')
        self.assertIn('<img src="/assets/cat.png">', (video / 'index.html').read_text(encoding='utf-8'))

    def test_no_gap_between_scenes(self):
        """開始と長さを別々に丸めると、場面の間に何も映らないコマができる。"""
        q = script()
        q['scenes'] = [dict(q['scenes'][0], id=f's{n:03}') for n in range(50)]
        for sc in q['scenes']:
            self.write(f'scenes/{sc["id"]}.html', '<p></p>')
        self.build(q)
        path = self.proj / 'build/segments.json'
        seg = load(path)
        for i, s in enumerate(seg['slides']):
            s['slide_duration'] = round(4 + i * .005, 3)
        path.write_text(json.dumps(seg), encoding='utf-8')
        with patch.object(assemble, 'subset_fonts'):
            assemble.assemble(q, self.proj / 'build')
        html = (self.proj / 'build/video/index.html').read_text(encoding='utf-8')
        total = re.search(r'data-start="0" data-duration="([\d.]+)"', html)[1]
        spans = re.findall(r'data-no-timeline\n\s+data-start="([\d.]+)" data-duration="([\d.]+)" data-scene-type="free"', html)
        self.assertEqual(len(spans), 50)
        ends = [round(float(a) + float(b), 2) for a, b in spans]
        self.assertEqual(ends, [float(a) for a, _ in spans[1:]] + [float(total)])

    def test_every_font_works_in_any_style(self):
        """スタイルの動画に混ぜた自由な場面でも、docs にある書体が使える。"""
        self.write('scenes/s99.html', '<p></p>')
        want = {f['family'] for f in styles.load('free').tokens['font'].values()}
        for name, like in (('rakugaki', 'dns-no-shikumi'), ('fuda', 'asset-demo')):
            q = load(ROOT / f'styles/{name}/examples/{like}/video.json')
            q['scenes'] = [q['scenes'][0], script(id='s99')['scenes'][0]]
            video, fonts = self.build(q)
            css = (video / 'fonts.css').read_text(encoding='utf-8')
            self.assertEqual([f for f in want if f not in css], [], name)
            self.assertLessEqual(want, {f['family'] for f in fonts.call_args.args[3]['font'].values()})

    def test_styles_without_free_scenes_do_not_change(self):
        q = {'slug': 'demo', 'title': '例', 'scenes': [load(ROOT / 'styles/rakugaki/examples/dns-no-shikumi/video.json')['scenes'][0]]}
        video, _ = self.build(q)
        self.assertNotIn('cav', (video / 'index.html').read_text(encoding='utf-8'))
        self.assertFalse((video / 'cav.js').exists())


class Sound(Project):
    def test_bed_follows_the_voice(self):
        self.write('scenes/s01.html', '<p></p>')
        self.write('sound.py', 'def sound(bed, film):\n    bed.note(0, 60, length=film.total, volume=.5)\n    bed.thud(film.at("s01", 0, "右"))\n')
        video, _ = self.build(script())
        self.assertIn('id="cav_bed"', (video / 'index.html').read_text(encoding='utf-8'))
        with wave.open(str(video / 'audio/bed.wav')) as w:
            self.assertEqual((w.getnchannels(), w.getframerate()), (2, sound.RATE))
        self.assertFalse((self.proj / '__pycache__').exists())
        (self.proj / 'sound.py').unlink()
        video, _ = self.build(script())
        self.assertNotIn('cav_bed', (video / 'index.html').read_text(encoding='utf-8'))
        self.assertFalse((video / 'audio/bed.wav').exists())

    def test_quieter_under_the_voice_and_never_clips(self):
        n = 100
        loud = array('f', [1.0]) * (n * sound.BLOCK)
        voiced = [0.0] * 40 + [.6] * 20 + [0.0] * 40
        g = sound._gains(voiced, loud, loud)
        self.assertLess(g[50], .3)
        self.assertGreater(g[5], .8)
        self.assertTrue(all(v + k <= sound.CEILING + 1e-6 for v, k in zip(voiced, g)))
        soft = array('f', [.1]) * (n * sound.BLOCK)
        g = sound._gains(voiced, soft, soft)
        self.assertAlmostEqual(g[50], sound.DUCK)
        self.assertAlmostEqual(g[99], 1.0)

    def test_same_script_same_sound(self):
        a, b = sound.Bed(1), sound.Bed(1)
        for bed in (a, b):
            bed.noise(.1, .3)
            bed.note(-.01, 64)   # 頭より前から始まる音は、はみ出した分を切る
        self.assertEqual(a.left, b.left)

    def test_music_needs_a_record(self):
        with self.assertRaisesRegex(ValueError, 'assets.json'):
            sound.Bed(1, self.proj, {}).file(0, 'bgm')
        self.write('sound.py', 'x = 1\n')
        with self.assertRaisesRegex(ValueError, 'def sound'):
            sound.make(self.proj, self.proj, {'total': 1, 'slides': []}, {'slides': []})

    def test_mistakes_are_named(self):
        film = sound.Film({'total': 3, 'slides': [{'id': 's01', 'start': 0}]},
                          {'slides': [{'id': 's01', 'slide_duration': 3, 'phrases': [{'text': '丸が、右へ動きます。', 'offset': .4, 'duration': 2.2}]}]})
        for ask, word in [(lambda: film.at('s09'), '場面 s09 がない'), (lambda: film.start('s09'), 's09'), (lambda: film.end('s09'), 's09'),
                          (lambda: film.at('s01', 4), '句の番号 4'), (lambda: film.at('s01', '右'), '2つめは句の番号'), (lambda: film.at('s01', 0, '左'), '「左」')]:
            with self.assertRaisesRegex(ValueError, word):
                ask()
        self.assertEqual(film.at('s01', -1), film.at('s01', 0))

    @unittest.skipUnless(shutil.which('ffmpeg'), 'ffmpeg がない')
    def test_music_from_a_file(self):
        with wave.open(str(self.proj / 'a.wav'), 'wb') as w:
            w.setparams((2, 2, sound.RATE, 0, 'NONE', 'not compressed'))
            w.writeframes(array('h', [16384] * 2 * sound.RATE).tobytes())
        self.write('b.wav', 'x')
        bed = sound.Bed(2, self.proj, {n: {'kind': 'sound', 'file': f'{n}.wav'} for n in 'ab'})
        bed.file(5, 'a')        # 動画が終わったあと
        self.assertFalse(bed.used)
        bed.file(.5, 'a', volume=1, fade=.2)
        level = [round(bed.left[int(t * sound.RATE)], 2) for t in (.4, 1, 1.4, 1.6)]
        self.assertEqual((level[0], level[1], level[3]), (0, .5, 0))
        self.assertLess(0, level[2])
        self.assertLess(level[2], .3)
        with self.assertRaisesRegex(ValueError, '「b」.*を読めない'):
            bed.file(0, 'b')


def text(s, x, y, w, h, order=5, **k):
    return dict(text=s, x=x, y=y, w=w, h=h, size=k.pop('size', 40), angle=k.pop('angle', 0), order=order, canvas=True, **k)


def box(x, y, w, h, order=1, **k):
    return dict(x=x, y=y, w=w, h=h, angle=k.pop('angle', 0), order=order, canvas=True, **k)


class Look(unittest.TestCase):
    def kinds(self, texts, boxes=()):
        return [k for k, _, _ in look.measure({'texts': texts, 'boxes': list(boxes)}, 1920, 1080)]

    def test_measures_what_is_on_the_screen(self):
        self.assertEqual(self.kinds([text('字', 500, 500, 200, 40)], [box(500, 500, 300, 80)]), [])
        self.assertEqual(self.kinds([text('字', 1900, 500, 200, 40)]), ['cut'])
        self.assertEqual(self.kinds([text('字', 500, 500, 90, 18, size=18)]), ['small'])
        self.assertEqual(self.kinds([text('字', 500, 500, 340, 40)], [box(500, 500, 300, 80)]), ['over'])
        self.assertEqual(self.kinds([text('字', 500, 500, 200, 40)], [box(560, 500, 200, 80, order=9)]), ['hidden'])
        self.assertEqual(self.kinds([text('あ', 500, 500, 200, 40), text('い', 520, 510, 200, 40)]), ['overlap'])

    def test_does_not_cry_wolf(self):
        tilted = [text('字', 500, 500, 280, 40, angle=.4)], [box(500, 500, 300, 80, angle=.4)]
        self.assertEqual(self.kinds(*tilted), [])                                                             # 傾いた札
        self.assertEqual(self.kinds([text('字', 2300, 500, 200, 40)]), [])                                    # 画面の外で待つ字
        self.assertEqual(self.kinds([text('%', 540, 500, 40, 40), text('86%', 500, 500, 120, 40)]), [])       # 同じ字を、別の色で上に重ねた
        page = dict(text('字', 500, 500, 200, 40), canvas=None, holder=0)
        near = [dict(box(500, 500, 300, 80, order=0), canvas=None), dict(box(500, 500, 150, 60, order=1), canvas=None)]
        self.assertEqual(self.kinds([page], near), [])                                                       # HTML では、いちばん近い親だけを入れ物とみる
        self.assertEqual(self.kinds([dict(page, w=700, x=700)], near), ['over'])

    def test_only_lasting_trouble_is_reported(self):
        shots = [{'scene': 's01', 't': i * .5} for i in range(12)]
        bad, good = {'texts': [text('字', 1900, 500, 200, 40)], 'boxes': []}, {'texts': [], 'boxes': []}
        frames = [dict(bad if i in (2, 7, 8, 9) else good, hash=str(i)) for i in range(12)]
        self.assertEqual([(f[1], f[2], f[3]) for f in look.findings(shots, frames, 1920, 1080)], [(3.5, 4.5, 'cut')])
        frames = [dict(good, hash='same') for _ in range(12)]
        self.assertEqual([(f[1], f[2], f[3]) for f in look.findings(shots, frames, 1920, 1080)], [(0, 5.5, 'still')])

    def test_small_words_are_one_line(self):
        shots = [{'scene': 's01', 't': i * .5} for i in range(4)]
        frames = [{'texts': [text(f'字{n}', 200 + n * 300, 500, 90, 18, size=18 + n) for n in range(5)], 'boxes': [], 'hash': str(i)} for i in range(4)]
        (f,) = look.findings(shots, frames, 1920, 1080)
        self.assertEqual((f[3], f[4]), ('small', '字が小さい（18〜22px）: 「字0」「字1」「字2」 ほか2つ'))

    def test_result(self):
        with tempfile.TemporaryDirectory() as tmp:
            build = Path(tmp)
            (build / 'video').mkdir()
            (build / 'video/index.html').write_text('<main data-width="1920" data-height="1080">', encoding='utf-8')
            (build / 'timing.json').write_text(json.dumps({'total': 2, 'slides': [{'id': 's01', 'start': 0, 'duration': 2}]}))

            def run(job, **bad):
                return {'frames': [{'texts': [], 'boxes': [], 'hash': str(i)} for i in range(len(job['shots']))], 'errors': [], 'outside': [], 'changed': [], **bad}

            with patch.object(look, 'browser', return_value='chrome'):
                for bad, broken in [({}, False), ({'errors': ['x is not defined']}, True), ({'outside': ['https://example.com/']}, True), ({'changed': [1]}, True)]:
                    with patch.object(look, '_run', side_effect=lambda job: run(job, **bad)):
                        out = io.StringIO()
                        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                            self.assertEqual(look.look(script(), build), broken)
                        self.assertEqual('NG' in out.getvalue(), broken)
                with patch.object(look, '_run', return_value={'frames': [], 'errors': ['終わらない'], 'outside': [], 'changed': [], 'stopped': True}):
                    self.assertTrue(quiet(lambda: look.look(script(), build))[0])
                with self.assertRaisesRegex(ValueError, '--at'):
                    look.look(script(), build, ['s09:1'])

    @unittest.skipUnless(shutil.which('node'), 'node がない')
    def test_gives_up_instead_of_waiting_forever(self):
        with tempfile.TemporaryDirectory() as tmp:
            chrome = Path(tmp) / 'chrome'   # 起動の知らせを出さないブラウザ
            chrome.write_text('#!/bin/sh\necho $$ > "$0.pid"\nexec sleep 60\n')
            chrome.chmod(0o755)
            before = set(Path(tempfile.gettempdir()).glob('cav-look-*'))
            job = {'browser': str(chrome), 'dir': tmp, 'out': tmp, 'width': 10, 'height': 10, 'scenes': [], 'shots': []}
            with patch.object(look, 'LIMIT', 2), self.assertRaisesRegex(look.NoBrowser, '2 秒たっても終わらない'):
                look._run(job)
            with self.assertRaises(ProcessLookupError):
                os.kill(int(Path(f'{chrome}.pid').read_text()), 0)
            self.assertEqual(set(Path(tempfile.gettempdir()).glob('cav-look-*')) - before, set())


class Render(unittest.TestCase):
    def test_a_broken_page_is_not_a_finished_video(self):
        ok = [sys.executable, '-c', 'print("\\r".join(f" {i}%  Streaming frame {i}/100" for i in range(101)))']
        rc, log = quiet(lambda: render._run(ok))
        self.assertEqual(log.count('Streaming frame'), 11)
        with self.assertRaisesRegex(ValueError, 'x is not defined'):
            quiet(lambda: render._run([sys.executable, '-c', 'print("[Browser:PAGEERROR] x is not defined")']))
        with self.assertRaisesRegex(ValueError, '済む前に'):
            quiet(lambda: render._run([sys.executable, '-c', 'print("[WARN] sub_timeline_readiness_timeout")']))
        with self.assertRaisesRegex(ValueError, '済む前に'):
            quiet(lambda: render._run([sys.executable, '-c', 'print("[WARN] sub_timeline_script_failure")']))
        with self.assertRaises(render.subprocess.CalledProcessError):
            quiet(lambda: render._run([sys.executable, '-c', 'raise SystemExit(3)']))

    def test_a_failed_render_keeps_the_last_good_video(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'demo.mp4'
            out.write_text('前の動画')

            def run(cmd, fail, **_):
                Path(cmd[-1]).write_text('新しい動画')
                if fail:
                    raise ValueError('途中で止まった')

            with patch.object(render, '_cli', return_value=['hyperframes']), patch.object(render.shutil, 'which', return_value='ffmpeg'):
                with patch.object(render, '_run', side_effect=lambda cmd, **k: run(cmd, True)), self.assertRaises(ValueError):
                    render.render(tmp, out, lint=False)
                self.assertEqual(([p.name for p in Path(tmp).iterdir()], out.read_text()), (['demo.mp4'], '前の動画'))
                with patch.object(render, '_run', side_effect=lambda cmd, **k: run(cmd, False)):
                    render.render(tmp, out, lint=False)
                self.assertEqual(([p.name for p in Path(tmp).iterdir()], out.read_text()), (['demo.mp4'], '新しい動画'))


if __name__ == '__main__':
    unittest.main()
