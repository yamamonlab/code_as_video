"""制作の入口から、読み直しと時刻の判定までの回帰テスト。"""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from code_as_video import ROOT, assemble, check, cli, render, review, voice
from .test_engine import load, quiet

DNS = ROOT / 'styles/rakugaki/examples/dns-no-shikumi'
KANA = ROOT / 'styles/fuda/examples/kana-kanji-henkan'


class Production(unittest.TestCase):
    def test_render_uses_one_continuous_capture(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(render, '_cli', return_value=['hf']), \
                patch.object(render.shutil, 'which', return_value='ffmpeg'), \
                patch.object(render.subprocess, 'check_call') as lint, patch.object(render, '_run', side_effect=lambda cmd, **_: Path(cmd[-1]).touch()) as run:
            out = Path(tmp) / 'video.mp4'
            render.render(tmp, out)
            commands = [call.args[0] for call in (*lint.call_args_list, *run.call_args_list)]
            self.assertEqual(commands, [['hf', 'lint'], ['hf', 'render', '--workers', '1', '-o', str(out.resolve().with_name('video.part.mp4'))]])
            self.assertTrue(out.is_file())

    def test_new_then_strict(self):
        for style, like in [('rakugaki', 'explainer'), ('rakugaki', 'quote'), ('fuda', 'explainer'), ('fuda', 'assets')]:
            with self.subTest(style=style, like=like), tempfile.TemporaryDirectory() as tmp:
                path = str(Path(tmp) / 'demo')
                self.assertEqual(quiet(cli.main, ['new', path, '--style', style, '--like', like])[0], 0)
                rc, log = quiet(cli.main, ['check', path, '--strict'])
                self.assertEqual(rc, 0, log)
                self.assertIn('合格', log)
                if style == 'rakugaki':
                    self.assertTrue(voice.matches(load(Path(path) / voice.LOCK), load(Path(path) / 'video.json')))

    def test_build_rejects_stale_voice_before_touching_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            b = Path(tmp) / 'build'
            old = b / 'video/assets/old.svg'
            old.parent.mkdir(parents=True)
            old.touch()
            seg = load(DNS / voice.LOCK)
            (b / 'audio').mkdir()
            for slide in seg['slides']:
                slide['file'] = f"audio/{slide['id']}.wav"
                (b / slide['file']).touch()
            (b / 'segments.json').write_text(json.dumps(seg))
            for key, value in [('tts', '読み直し'), ('role', 'quote')]:
                q = load(DNS / 'video.json')
                q['scenes'][0]['phrases'][0][key] = value
                with self.assertRaisesRegex(ValueError, '台本と合わない'):
                    assemble.assemble(q, b)
                self.assertTrue(old.exists())

    def test_script_includes_pronunciation(self):
        with tempfile.TemporaryDirectory() as tmp:
            q = load(DNS / 'video.json')
            script = Path(tmp) / 'script.md'
            review.write(q, script)
            for k in ('text', 'tts'):
                self.assertIn(q['scenes'][0]['phrases'][0][k], script.read_text())

    def test_late_cues_in_both_styles(self):
        for folder in (DNS, KANA):
            q = load(folder / 'video.json')
            sc = q['scenes'][0]
            item = sc['nodes'][-1] if folder == DNS else sc['items'][0]['cards'][0]
            item['at'] = [len(sc['phrases']) - 1, '$', 2]
            self.assertTrue(any('時刻' in s for s in check.quality(q, voice.load_timing(folder, q))))

    def test_typo_is_not_silent(self):
        for folder, typo in [(DNS, 'att'), (KANA, 'outt')]:
            q = load(folder / 'video.json')
            sc = q['scenes'][0]
            item = sc['nodes'][0] if folder == DNS else sc['items'][0]['cards'][0]
            item[typo] = [0]
            self.assertIn(typo, ' '.join(check.check(q)))

    def test_quote_only_checks_fit(self):
        d = DNS.parent / 'yozan-nasebanaru'
        q = load(d / 'video.json')
        q['scenes'] = [s for s in q['scenes'] if s['type'] == 'quote']
        self.assertEqual(check.quality(q), [])
        q['quote']['lines'][0] *= 6
        self.assertTrue(check.quality(q))

    def test_fuda_geometry_and_time(self):
        q = load(KANA / 'video.json')
        sc = q['scenes'][0]
        a = dict(type='box', x=40, y=20, w=400, h=100, label='札', at=0, out=1)
        sc['items'] = [a, dict(a, at=1, out=2)]
        self.assertEqual(check.quality(q), [])
        for change in [dict(at=.5), dict(x=1800), dict(size=6), dict(out=.5)]:
            sc['items'][1] = dict(a, at=1, out=2) | change
            self.assertTrue(check.quality(q), change)

    def test_inherited_exit_and_missing_card(self):
        q = load(KANA / 'video.json')
        row = q['scenes'][0]['items'][0]
        row['out'] = .2
        del row['cards'][0]['out']
        self.assertTrue(any('表示する時間' in s for s in check.quality(q)))
        row['states'] = [dict(card='none', state='gray', at=[0])]
        self.assertIn('card', ' '.join(check.check(q)))

    def test_cue_reference_errors(self):
        q = load(DNS / 'video.json')
        q['scenes'][0]['nodes'][1]['slot_at'] = [100]
        self.assertIn('slot_at', ' '.join(check.check(q)))
        q = load(KANA / 'video.json')
        q['scenes'][0]['items'][0]['cards'][0]['until'] = [-1]
        self.assertIn('until', ' '.join(check.check(q)))

    def test_misplaced_fields(self):
        for key in ('bars', 'box'):
            q = load(KANA / 'video.json')
            row = q['scenes'][0]['items'][0]
            if key == 'bars':
                row[key] = True
            else:
                row['cards'][0][key] = [0, 0, 1, 1]
            self.assertIn(key, ' '.join(check.check(q)))
        q = load(DNS / 'video.json')
        q['scenes'][0]['nodes'][0]['slot_at'] = [0]
        self.assertIn('slot_at', ' '.join(check.check(q)))

    def test_example_icon_credit(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'demo'
            self.assertEqual(quiet(cli.main, ['new', str(path), '--style', 'fuda'])[0], 0)
            self.assertEqual(quiet(cli.main, ['script', str(path)])[0], 0)
            table = (path / 'script.md').read_text()
            self.assertIn('自作見本', table)
            self.assertIn('MIT License', table)

    def test_recheck_after_recording(self):
        q = load(DNS / 'video.json')
        seg = load(DNS / voice.LOCK)
        sc = q['scenes'][0]
        sc['nodes'][-1]['at'] = seg['slides'][0]['slide_duration'] - .2
        self.assertEqual(check.quality(q, seg), [])
        seg['slides'][0]['slide_duration'] -= .3
        self.assertTrue(voice.matches(seg, q))
        self.assertTrue(any('時刻' in e for e in check.quality(q, seg)))

    def test_quote_text_matches_narration(self):
        q = load(DNS.parent / 'yozan-nasebanaru/video.json')
        self.assertEqual(check.check(q), [])
        q['quote']['lines'][0] = '別の言葉'
        self.assertIn('quote.lines', ' '.join(check.check(q)))
        self.assertTrue(check.quality(q))

    def test_fuda_golden(self):
        from scripts.update_golden import fuda_snapshot
        self.assertEqual(fuda_snapshot(), load(ROOT / 'tests/golden/fuda.json'))
