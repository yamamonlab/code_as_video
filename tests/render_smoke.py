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
                build = project / 'build'
                timing = json.loads((build / 'timing.json').read_text(encoding='utf-8'))
                probe = subprocess.check_output([
                    'ffprobe', '-v', 'error', '-show_entries', 'stream=codec_type,width,height,duration,nb_frames',
                    '-of', 'json', str(build / f'{style}.mp4')])
                streams = {s['codec_type']: s for s in json.loads(probe)['streams']}
                video = streams['video']
                self.assertEqual((video['width'], video['height']), (1920, 1080))
                self.assertAlmostEqual(int(video['nb_frames']), timing['total'] * 30, delta=1)
                for kind in ('video', 'audio'):
                    self.assertAlmostEqual(float(streams[kind]['duration']), timing['total'], delta=.05)
                self.assertGreater((build / 'frames/sheet.png').stat().st_size, 0)
