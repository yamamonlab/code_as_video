"""明示実行用。両スタイルで new → all → MP4 と確認用のコマまでを通す。"""
import contextlib
import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from code_as_video import cli, look


class RenderSmoke(unittest.TestCase):
    def test_render(self):
        for style, like, index in [('rakugaki', 'quote', 1), ('fuda', 'explainer', 0)]:
            with self.subTest(style=style), tempfile.TemporaryDirectory() as tmp:
                project = Path(tmp) / style
                self.assertEqual(cli.main(['new', str(project), '--style', style, '--like', like]), 0)
                script = project / 'video.json'
                q = json.loads(script.read_text(encoding='utf-8'))
                q['scenes'] = [q['scenes'][index]]
                script.write_text(json.dumps(q, ensure_ascii=False), encoding='utf-8')
                self.assertEqual(cli.main(['all', str(project), '--tts', 'silent']), 0)
                self.assert_output(project / 'build', style)

    def test_shared_story(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / 'pair'
            build = project / 'build'
            self.assertEqual(cli.main(['new', str(project), '--like', 'process']), 0)
            self.assertEqual(cli.main(['all', str(project), '--tts', 'silent', '--style', 'rakugaki', '--style', 'fuda']), 0)
            timing = []
            for name in ('rakugaki', 'fuda'):
                variant = build / name
                self.assert_output(variant, project.name)
                timing.append((variant / 'timing.json').read_bytes())
                self.assertEqual((variant / 'video/audio/making.wav').read_bytes(), (build / 'audio/making.wav').read_bytes())
            self.assertEqual(*timing)
            self.assertNotEqual(*[(build / name / 'frames/sheet.png').read_bytes() for name in ('rakugaki', 'fuda')])

            # 表示だけの修正は再録不要。読みが変わったら古い音声で上書きしない。
            src = project / 'video.json'
            q = json.loads(src.read_text(encoding='utf-8'))
            first = q['scenes'][0]['steps'][0]['action']
            first['label'] = '台本を作る'
            src.write_text(json.dumps(q), encoding='utf-8')
            args = ['build', str(project), '--style', 'fuda']
            self.assertEqual(cli.main(args), 0)
            html = build / 'fuda/video/index.html'
            updated = html.read_text(encoding='utf-8')
            self.assertIn(first['label'], updated)
            self.assertNotIn(first['label'], (build / 'rakugaki/video/index.html').read_text(encoding='utf-8'))
            first['tts'] = '読み直し'
            src.write_text(json.dumps(q), encoding='utf-8')
            self.assertEqual(cli.main(args), 1)
            self.assertEqual(html.read_text(encoding='utf-8'), updated)

    def test_free(self):
        """縦長の画面で、Canvas と CSS の場面が、書き出した動画に出ている（真っ白・真っ黒でない）こと。"""
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / 'free'
            self.assertEqual(cli.main(['new', str(project), '--style', 'free']), 0)
            script = project / 'video.json'
            q = json.loads(script.read_text(encoding='utf-8'))
            q['canvas'] = {'width': 540, 'height': 960}
            q['scenes'] = [dict(q['scenes'][0], id=sid, phrases=[{'text': '左から、右へ。'}]) for sid in ('s01', 's02', 's03', 's04')]
            script.write_text(json.dumps(q, ensure_ascii=False), encoding='utf-8')
            setup = ("const g = root.querySelector('canvas').getContext('2d'), go = at(0, '右');\n"
                     "  return t => { g.fillStyle = '#fff'; g.fillRect(0, 0, W, H); g.fillStyle = '#000'; g.fillRect(x + W / 2 * ease(t, go - .1, go), 0, W / 2, H); };")
            sleep = 'await new Promise(ok => setTimeout(ok, 3000));'
            files = {
                # 読み込みに時間がかかる場面。済む前に撮り始めると、始めが白くなる
                'scenes/s01.html': f'<canvas width="540" height="960"></canvas>\n<script type="module">\nconst x = 0; {sleep}\n'
                                   f"cav.scene('s01', async ({{ root, W, H, at, ease }}) => {{ {sleep} {setup} }});\n</script>\n",
                # 同じ名前の変数を、2つの場面で使う
                **{f'scenes/{sid}.html': f'<canvas width="540" height="960"></canvas>\n<script>\nvar x = {x};\n'
                                         f'cav.scene(({{ root, W, H, at, ease }}) => {{ {setup.replace("x +", f"x - {x} +")} }});\n</script>\n' for sid, x in (('s02', 0), ('s04', 1000))},
                # CSS だけで動かし、素材を CSS から読む
                'scenes/s03.html': '<link rel="stylesheet" href="./scenes/bar.css"><div class="bar"></div>\n',
                'scenes/bar.css': '@keyframes go { from { left: 0 } to { left: 270px } }\n'
                                  '.bar { position: absolute; top: 0; width: 270px; height: 960px; background: url(../assets/black.svg);\n'
                                  '  animation: go .1s linear both; animation-delay: calc(var(--scene-start) + var(--p0) + .5s) }\n',
                'assets/black.svg': '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 270 960"><path d="M0 0h270v960H0z"/></svg>',
                'assets.json': '{"black": {"kind": "icon", "what": "黒い札", "file": "assets/black.svg"}}',
            }
            for name, text in files.items():
                (project / name).parent.mkdir(exist_ok=True)
                (project / name).write_text(text, encoding='utf-8')
            (project / 'sound.py').write_text('def sound(bed, film):\n    bed.note(0, 60, length=film.total)\n', encoding='utf-8')
            self.assertEqual(cli.main(['all', str(project), '--tts', 'silent']), 0)
            build = project / 'build'
            self.assert_output(build, 'free', (540, 960))
            for s in json.loads((build / 'timing.json').read_text(encoding='utf-8'))['slides']:
                for t, dark in ((.2, 0), (s['duration'] - .2, 1)):   # 黒い半分が、左から右へ移る
                    raw = subprocess.check_output(['ffmpeg', '-v', 'error', '-ss', f'{s["start"] + t:.2f}', '-i', str(build / 'free.mp4'), '-frames:v', '1',
                                                   '-vf', 'scale=2:1:flags=area', '-f', 'rawvideo', '-pix_fmt', 'gray', '-'])
                    self.assertLess(raw[dark], 60, (s['id'], t, list(raw)))
                    self.assertGreater(raw[1 - dark], 190, (s['id'], t, list(raw)))
            loud = subprocess.run(['ffmpeg', '-i', str(build / 'free.mp4'), '-af', 'volumedetect', '-f', 'null', '-'], capture_output=True, text=True).stderr
            self.assertGreater(float(loud.split('max_volume:')[1].split()[0]), -40)

    def test_look(self):
        """画面を測る命令を、本物のブラウザで動かす（all の中では、動かなくても注意を出して先へ進む）。"""
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / 'free'
            self.assertEqual(cli.main(['new', str(project), '--style', 'free']), 0)
            script, page = project / 'video.json', project / 'scenes/s01.html'
            q = json.loads(script.read_text(encoding='utf-8'))
            q['scenes'] = [dict(q['scenes'][0], id='s01', phrases=[{'text': '左から、右へ。'}])]
            script.write_text(json.dumps(q, ensure_ascii=False), encoding='utf-8')
            base = "const g = root.querySelector('canvas').getContext('2d'); return t => { g.clearRect(0, 0, W, H); g.fillRect(t * 100, 0, 50, 50); "
            for body, rc, said in [
                    ("g.font = '60px sans-serif'; g.fillText('はみ出す字', W - 100, 500); }", 0, '「はみ出す字」が画面の端で切れている'),
                    ('g.fillRect(0, 200, W * Math.random(), 50); }', 1, '描き直すと絵が変わる'),
                    ('nothing(); }', 1, 'nothing is not defined'),
                    ('while (t > .9); }', 1, 's01 1秒の絵が、5 秒たっても終わらない')]:
                with self.subTest(body=body):
                    page.write_text(f'<canvas width="1920" height="1080"></canvas>\n<script>cav.scene(({{ root, W, H }}) => {{ {base}{body} }});</script>\n', encoding='utf-8')
                    self.assertEqual(cli.main(['voice', str(project), '--tts', 'silent']), 0)
                    self.assertEqual(cli.main(['build', str(project)]), 0)
                    log = io.StringIO()
                    with patch.object(look, 'SLOW', 5), contextlib.redirect_stdout(log), contextlib.redirect_stderr(log):
                        self.assertEqual(cli.main(['look', str(project)]), rc, log.getvalue())
                    self.assertIn(said, log.getvalue())
                    if not rc:
                        self.assertEqual([f['kind'] for f in json.loads((project / 'build/look/report.json').read_text(encoding='utf-8'))], ['cut'])
                        self.assertGreater((project / 'build/look/sheet.png').stat().st_size, 0)

    def test_quote_and_relations(self):
        self._render_shared('relations', ['promise', 'sync'])

    def test_feedback(self):
        self._render_shared('feedback', ['revision'])

    def test_network(self):
        self._render_shared('network', ['production', 'production_2'])

    def test_junction(self):
        self._render_shared('junction', ['screening', 'screening_2', 'screening_3', 'screening_4'])

    def test_dense(self):
        self._render_shared('dense', ['post', *(f'post_{i}' for i in range(2, 11))])

    def test_sequence(self):
        self._render_shared('sequence', ['revision'])

    def test_highlights(self):
        self._render_shared('highlights', ['request'])

    def test_weather(self):
        self._render_shared('weather', ['weather', 'weather_2'])

    def _render_shared(self, like, scene_ids):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / like
            self.assertEqual(cli.main(['new', str(project), '--like', like]), 0)
            args = ['all', str(project), '--tts', 'silent', '--style', 'rakugaki', '--style', 'fuda']
            self.assertEqual(cli.main(args), 0)
            build = project / 'build'
            timings, audio = [], []
            for name in ('rakugaki', 'fuda'):
                variant = build / name
                self.assert_output(variant, project.name)
                timings.append(json.loads((variant / 'timing.json').read_text()))
                self.assertEqual([s['id'] for s in timings[-1]['slides']], scene_ids)
                if len(scene_ids) > 1:
                    # 場面間の無音でも引用を残し、次の開始時刻まで白紙にしない。
                    start = timings[-1]['slides'][1]['start']
                    html = (variant / 'video/index.html').read_text(encoding='utf-8')
                    self.assertIn(f'data-start="0.00" data-duration="{start:.2f}" data-scene-type=', html)
                for sid in scene_ids:
                    self.assertEqual((variant / f'video/audio/{sid}.wav').read_bytes(), (build / f'audio/{sid}.wav').read_bytes())
                    frame = f'frames/{sid}_end.png'
                    self.assertGreater((variant / frame).stat().st_size, 0)
                audio.append(subprocess.check_output(['ffmpeg', '-v', 'error', '-i', str(variant / f'{like}.mp4'),
                                                      '-map', '0:a:0', '-f', 'hash', '-hash', 'sha256', '-']))
            self.assertEqual(*timings)
            self.assertEqual(*audio)
            for sid in scene_ids:
                self.assertNotEqual(*[(build / name / f'frames/{sid}_end.png').read_bytes() for name in ('rakugaki', 'fuda')])

    def assert_output(self, build, slug, size=(1920, 1080)):
        timing = json.loads((build / 'timing.json').read_text(encoding='utf-8'))
        probe = subprocess.check_output([
            'ffprobe', '-v', 'error', '-show_entries', 'stream=codec_type,width,height,duration,nb_frames',
            '-of', 'json', str(build / f'{slug}.mp4')])
        streams = {s['codec_type']: s for s in json.loads(probe)['streams']}
        video = streams['video']
        self.assertEqual((video['width'], video['height']), size)
        self.assertAlmostEqual(int(video['nb_frames']), timing['total'] * 30, delta=1)
        for kind in ('video', 'audio'):
            self.assertAlmostEqual(float(streams[kind]['duration']), timing['total'], delta=.05)
        self.assertGreater((build / 'frames/sheet.png').stat().st_size, 0)
