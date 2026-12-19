"""Irodori の声のつなぎ（モデルは使わない。偽の係で、やり取りだけを確かめる）。"""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from code_as_video import cli, tts   # noqa: E402
from code_as_video.tts import irodori, irodori_worker   # noqa: E402

FAKE = '''
import json, sys, wave
print(json.dumps({"ready": True}), flush=True)
for line in sys.stdin:
    r = json.loads(line)
    with open(sys.argv[1] + "/asked.jsonl", "a", encoding="utf-8") as f: f.write(line)
    if r["text"] == "だめ":
        print(json.dumps({"error": "ValueError: x"}), flush=True); continue
    with wave.open(r["out"], "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(48000); w.writeframes(b"\\x00\\x40" * 480)
    print(json.dumps({"ok": True}), flush=True)
'''


class Irodori(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.d = Path(t.name)
        (self.d / 'worker.py').write_text(FAKE, encoding='utf-8')
        for p in (mock.patch.object(irodori, 'WORKER', self.d / 'worker.py'),
                  mock.patch.object(irodori, 'find', lambda root=None: (self.d, Path(sys.executable))),
                  mock.patch.object(irodori, 'ROOT', self.d)):
            p.start()
            self.addCleanup(p.stop)

    def asked(self):
        return [irodori.json.loads(x) for x in (self.d / 'asked.jsonl').read_text(encoding='utf-8').splitlines()]

    def test_one_reference_voice_for_every_phrase(self):
        p = tts.get('irodori')
        self.addCleanup(p.close)
        s, sr = p.synth('なせば なる、DNS の話。', 'narration', 0.8)
        p.synth('つぎ。', 'quote', 1.0)
        self.assertEqual((len(s), sr, s[0]), (480, 48000, 0.5))
        ref, a, b = self.asked()
        self.assertEqual(ref['voice_caption'], irodori.VOICE)
        self.assertEqual(a['text'], 'なせば なる、DNS の話。')
        self.assertEqual(a['ref_wav'], b['ref_wav'])
        self.assertNotIn('voice_caption', a)
        self.assertAlmostEqual(a['duration_scale'], 1 / (0.8 * irodori.PACE))
        again = tts.get('irodori')   # 2回目は、作ってある参照の声を使う
        again.close()
        self.assertEqual(len(self.asked()), 3)

    def test_own_voice_and_errors(self):
        wav = self.d / 'me.wav'
        wav.write_bytes(b'x')
        p = tts.get('irodori', ref=str(wav))
        self.assertIn('ref ', p.name)
        self.assertNotIn(str(self.d), p.name)   # 手元の場所を記録に残さない
        with self.assertRaisesRegex(RuntimeError, 'ValueError: x'):
            p.synth('だめ', 'narration', 1.0)
        p.close()
        with self.assertRaisesRegex(ValueError, '参照の声がない'):
            tts.get('irodori', ref=str(self.d / 'none.wav'))
        with self.assertRaisesRegex(ValueError, 'pace'):
            tts.get('irodori', pace='9')
        with self.assertRaisesRegex(ValueError, '設定にない名前'):
            tts.get('irodori', vioce='x')

    def test_worker_that_dies_is_reported(self):
        (self.d / 'worker.py').write_text('raise SystemExit(3)', encoding='utf-8')
        with self.assertRaisesRegex(RuntimeError, '終了 3'):
            tts.get('irodori')

    def test_worker_that_dies_between_phrases_is_reported_and_cleaned_up(self):
        p = tts.get('irodori')
        p.proc.kill()
        p.proc.wait()
        with self.assertRaisesRegex(RuntimeError, 'Irodori が止まった'):
            p.synth('つぎ。', 'narration', 1.0)
        tmp = Path(p.tmp.name)
        p.close()
        self.assertFalse(tmp.exists())


class Fetch(unittest.TestCase):
    def test_interrupted_download_is_resumed(self):
        with tempfile.TemporaryDirectory() as d:
            calls = []

            def download(local_files_only=False, **kw):
                calls.append(local_files_only)
                for f in irodori_worker.NEEDED if not local_files_only else ['tokenizer/tokenizer.json']:
                    (Path(d) / f).parent.mkdir(exist_ok=True)
                    (Path(d) / f).touch()
                return d

            self.assertEqual(irodori_worker.fetch(download, 'm', 'r'), d)
            self.assertEqual(calls, [True, False])   # 取り置きが途中までなら、取りに行く
            irodori_worker.fetch(download, 'm', 'r')
            self.assertEqual(calls, [True, False, True])   # そろえば、もう取りに行かない

    def test_nothing_downloaded_yet(self):
        def download(local_files_only=False, **kw):
            if local_files_only:
                raise FileNotFoundError
            return 'snap'
        self.assertEqual(irodori_worker.fetch(download, 'm', 'r'), 'snap')


class Missing(unittest.TestCase):
    def test_not_installed_stops_with_a_hint(self):
        ex = Path(__file__).resolve().parent.parent / 'styles/rakugaki/examples/dns-no-shikumi'
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {'CODE_AS_VIDEO_IRODORI': d}), \
                mock.patch('sys.stderr') as err:
            self.assertEqual(cli.main(['voice', str(ex)]), 1)
        self.assertIn('--tts kokoro', ''.join(c.args[0] for c in err.write.call_args_list))


if __name__ == '__main__':
    unittest.main()
