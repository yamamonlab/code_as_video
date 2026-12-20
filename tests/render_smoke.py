"""明示実行用。両スタイルで new → all → MP4 と確認用のコマまでを通す。"""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from code_as_video import cli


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

    def assert_output(self, build, slug):
        timing = json.loads((build / 'timing.json').read_text(encoding='utf-8'))
        probe = subprocess.check_output([
            'ffprobe', '-v', 'error', '-show_entries', 'stream=codec_type,width,height,duration,nb_frames',
            '-of', 'json', str(build / f'{slug}.mp4')])
        streams = {s['codec_type']: s for s in json.loads(probe)['streams']}
        video = streams['video']
        self.assertEqual((video['width'], video['height']), (1920, 1080))
        self.assertAlmostEqual(int(video['nb_frames']), timing['total'] * 30, delta=1)
        for kind in ('video', 'audio'):
            self.assertAlmostEqual(float(streams[kind]['duration']), timing['total'], delta=.05)
        self.assertGreater((build / 'frames/sheet.png').stat().st_size, 0)
