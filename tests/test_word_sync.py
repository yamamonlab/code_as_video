"""録音の単語境界と別名候補。標準の検査に音声モデルは不要。"""
import json
import tempfile
import unittest
import wave
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from code_as_video import ROOT, aliases, check, cli, highlights, story, voice, word_sync
from .test_engine import load, quiet
from .test_highlights import render
from .test_pages import DESIGNS
from .test_story import BOTH


class SyncEnvironment(unittest.TestCase):
    def test_optional_requirements_match_lock(self):
        lines = (ROOT / 'requirements-word-sync.txt').read_text().splitlines()
        self.assertEqual(dict(line.split('==') for line in lines if line and not line.startswith('#')),
                         word_sync.LOCK['python'])
        self.assertEqual(word_sync.model_dir().name, word_sync.LOCK['revision'])

    def test_missing_wrong_and_matching_dependencies(self):
        cmd = ['doctor', '--word-sync']
        with (tempfile.TemporaryDirectory() as tmp,
              patch.object(word_sync, 'model_dir', return_value=Path(tmp)),
              patch.object(word_sync.metadata, 'version') as version):
            version.side_effect = word_sync.metadata.PackageNotFoundError('missing')
            rc, out = quiet(cli.main, cmd)
            self.assertEqual(rc, 1)
            self.assertIn('ない faster-whisper', ' '.join(out.split()))
            self.assertIn('model.bin', out)
            for name in word_sync.LOCK['files']:
                (Path(tmp) / name).write_bytes(b'bad')
            version.side_effect = None
            version.return_value = 'wrong'
            rc, out = quiet(cli.main, cmd)
            self.assertEqual(rc, 1)
            self.assertIn('違う faster-whisper', ' '.join(out.split()))
            self.assertIn('違う Systran', ' '.join(out.split()))
            with self.assertRaisesRegex(ValueError, 'doctor'):
                word_sync._recognizer()
            version.side_effect = word_sync.LOCK['python'].__getitem__
            with patch.object(word_sync, 'digest', side_effect=lambda p: word_sync.LOCK['files'][p.name]):
                self.assertEqual(quiet(cli.main, cmd)[0], 0)


class Suggestions(unittest.TestCase):
    def test_suggest_without_editing(self):
        path = ROOT / 'examples/feedback'
        before = (path/'video.json').read_bytes()
        rc, out = quiet(cli.main, ['suggest', str(path)])
        self.assertEqual(rc, 0)
        terms = {item['alias']: item['node'] for item in json.loads(out)}
        self.assertEqual((terms['映像'], terms['文字や矢印'], terms['音声'], terms['録り直す']),
                         ('picture', 'picture', 'sound', 'voice'))
        self.assertEqual(before, (path/'video.json').read_bytes())
        self.assertEqual(list(aliases.suggest(load(ROOT/'examples/sequence/video.json'))), [])

    def test_distinct_registered_and_ambiguous(self):
        raw = load(ROOT/'examples/feedback/video.json')
        a, b = raw['scenes'][0]['nodes'][:2]
        a.update(label='作業の準備', text='作業の準備（下調べ）、作業の準備、略して「予習」。')
        b.update(label='作業の確認', text='作業、作業の確認（下調べ）、「点検」こと作業の確認。')
        b['aliases'] = ['点検']
        got = list(aliases.suggest(raw))
        self.assertEqual(got, list(aliases.suggest(raw)))
        values = {c['alias'] for c in got}
        self.assertIn('予習', values)
        self.assertFalse(values & {'作業', '下調べ', '点検'})

    def test_suggestion_survives_table_split(self):
        raw = load(ROOT/'examples/weather/video.json')
        candidate, = aliases.suggest(raw)
        self.assertEqual((candidate['node'], candidate['alias']), ('isle1', '浜辺'))
        sc = raw['scenes'][0]
        sc['highlights'] = 'auto'
        sc['nodes'][0]['aliases'] = [candidate['alias']]
        src = story.parse(raw)
        self.assertEqual(len(src['scenes']), 2)
        for design in DESIGNS:
            q = story.project(src, design)
            seg = check.estimate_segments(q)
            slide = seg['slides'][0]
            p = slide['phrases'][4]
            p['words'] = [dict(text='花の島の気温は、', start=0, end=1.56),
                          dict(text=p['text'][8:], start=1.56, end=3)]
            cell, = (m for m in highlights.timed(q['scenes'][0], slide) if 'col' in m)
            self.assertEqual((cell['number'], cell['start']), (1, p['offset'] + 1.56))
            self.assertIn(f' + {cell["start"]:.3f}s)', render(q, 0, seg))


def fake(pcm, text, spans):
    words = [dict(text=t, start=i*.1, end=(i+1)*.1) for i, t in enumerate(text)]
    return list(word_sync._join(words, spans))


class WordSync(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.proj = Path(tmp.name)/'demo'
        self.build = self.proj/'build'
        self.path = self.build/'segments.json'
        self.wav = self.build/'audio/revision.wav'
        self.assertEqual(quiet(cli.main, ['new', str(self.proj), '--like', 'sequence'])[0], 0)
        self.src = story.parse(load(self.proj/'video.json'))
        seg = load(self.proj/voice.LOCK)
        slide = seg['slides'][0]
        slide['file'] = 'audio/revision.wav'
        self.wav.parent.mkdir(parents=True)
        with wave.open(str(self.wav), 'wb') as f:
            f.setparams((1, 2, 48000, 0, 'NONE', 'not compressed'))
            f.writeframes(bytes(round(slide['slide_duration']*48000)*2))
        self.path.write_text(json.dumps(seg))
        self.cmd = ['align', str(self.proj), *BOTH]

    def test_cli_align_reuse_and_actual_onsets(self):
        lock = (self.proj/voice.LOCK).read_bytes()
        with patch.object(word_sync, '_recognizer', return_value=fake):
            rc, out = quiet(cli.main, self.cmd)
            self.assertEqual(rc, 0, out)
            seg = load(self.path)
            self.assertEqual(quiet(cli.main, self.cmd)[0], 0)
            self.assertEqual(seg, load(self.path))
        self.assertEqual(lock, (self.proj/voice.LOCK).read_bytes())
        self.assertTrue(voice.matches(seg, self.src))
        slide = seg['slides'][0]
        p = slide['phrases'][1]
        for design in DESIGNS:
            q = story.project(self.src, design)
            self.assertFalse(check.quality(q, seg))
            marks = list(highlights.timed(q['scenes'][0], slide))
            start = next(m['start'] for m in marks if m['cue'] == 1)
            self.assertAlmostEqual(start, p['offset'] + .1*p['text'].index('録り直します'))
            self.assertIn(f' + {start:.3f}s)', render(q, 0, seg))
            last = [m for m in marks if m['cue'] == 5]
            self.assertEqual([m['node'] for m in last if 'node' in m], ['picture', 'sound', 'finish'])
            self.assertEqual(last[0]['start'], last[1]['start'])
            self.assertAlmostEqual(last[2]['start'] - last[0]['start'], .6)
            self.assertAlmostEqual(last[-1]['start'], slide['phrases'][-1]['offset'] + 1.4)

    def test_reject_stale_audio_and_partial_results(self):
        seg = word_sync.align(self.src, self.build, fake)
        self.wav.write_bytes(b'changed')
        rc, msg = quiet(cli.main, ['build', str(self.proj)])
        self.assertEqual(rc, 1)
        self.assertIn('align', msg)
        old = self.path.read_bytes()
        with self.assertRaises(ValueError):
            word_sync.align(self.src, self.build, fake)
        self.assertEqual(self.path.read_bytes(), old)
        seg['word_sync'] = 'unknown'
        self.assertFalse(voice.matches(seg, self.src))

    def test_voice_option_and_silent_preflight(self):
        with patch.object(word_sync, '_recognizer', return_value=fake), patch('code_as_video.cli._record') as record:
            rc, out = quiet(cli.main, ['voice', str(self.proj), '--word-sync'])
            self.assertEqual(rc, 0, out)
            record.assert_called_once()
            self.assertIn('word_sync', load(self.path))
        with patch.object(word_sync, '_recognizer', side_effect=ValueError('missing')), patch('code_as_video.cli._record') as record:
            self.assertEqual(quiet(cli.main, ['all', str(self.proj), '--word-sync'])[0], 1)
            record.assert_not_called()

    def test_changed_alias_boundary_requires_realign(self):
        word_sync.align(self.src, self.build, fake)
        raw = load(self.proj/'video.json')
        raw['scenes'][0]['nodes'][0]['aliases'][0] = '動画'
        (self.proj/'video.json').write_text(json.dumps(raw))
        rc, msg = quiet(cli.main, ['build', str(self.proj)])
        self.assertEqual(rc, 1)
        self.assertIn('align', msg)
        updated = story.parse(raw)
        self.assertTrue(voice.matches(word_sync.align(updated, self.build, fake), updated))

    def test_invalid_word_times(self):
        seg = word_sync.align(self.src, self.build, fake)
        for value in [None, [], [{}], ['bad'], [dict(text='x', start=0, end=1)]]:
            other = deepcopy(seg)
            other['slides'][0]['phrases'][0]['words'] = value
            self.assertFalse(voice.matches(other, self.src))
        for value in [-1, True, None, float('nan'), float('inf'), 99, 0]:
            other = deepcopy(seg)
            other['slides'][0]['phrases'][0]['words'][1]['start'] = value
            self.assertFalse(voice.matches(other, self.src))
        for key in ('word_sync', 'wav_sha256', 'words'):
            other = deepcopy(seg)
            slide = other['slides'][0]
            for row in (other, slide, slide['phrases'][0]):
                row.pop(key, None)
            self.assertFalse(voice.matches(other, self.src))

    def test_bad_alignment_does_not_overwrite(self):
        original = self.path.read_bytes()
        for result in (lambda *args: [], lambda pcm, text, spans: [dict(text=text, start=0, end=1)]):
            with self.assertRaises(ValueError):
                word_sync.align(self.src, self.build, result)
            self.assertEqual(self.path.read_bytes(), original)
        with self.assertRaises(ValueError):
            list(word_sync._join([dict(text='あ', start=0, end=.2)], {0: 2}))

    def test_no_implicit_fallback_or_external_wav(self):
        with patch.object(word_sync, '_recognizer', side_effect=ValueError('missing model')):
            self.assertIn('missing model', quiet(cli.main, self.cmd)[1])
        seg = load(self.path)
        seg['slides'][0]['file'] = '../outside.wav'
        self.path.write_text(json.dumps(seg))
        with self.assertRaisesRegex(ValueError, '録音'):
            word_sync.align(self.src, self.build, fake)
        seg['provider'] = 'silent'
        self.path.write_text(json.dumps(seg))
        self.assertEqual(quiet(cli.main, self.cmd)[0], 1)
        self.assertEqual(quiet(cli.main, ['all', str(self.proj), '--word-sync', '--tts', 'silent'])[0], 1)
        with self.assertRaises(ValueError):
            word_sync.prepare(story.parse(load(ROOT/'examples/process/video.json')))

    def test_repeated_words_with_nonuniform_intervals(self):
        from .test_pages import chain
        raw = chain(3)
        sc = raw['scenes'][0]
        sc['nodes'][0]['text'] = '最初が項目1、次が項目2、また項目1。'
        sc['highlights'] = 'sequence'
        q = story.project(story.parse(raw), 'fuda')
        slide = check.estimate_segments(q)['slides'][0]
        p = slide['phrases'][0]
        p['words'] = [dict(text=w, start=t) for w, t in
                      [('最初が', 0), ('項目1、次が', .7), ('項目2、また', 1.4), ('項目1。', 2.6)]]
        marks = [m for m in highlights.timed(q['scenes'][0], slide) if m['cue'] == 0 and 'node' in m]
        self.assertEqual([round(m['start'] - p['offset'], 2) for m in marks], [.7, 1.4, 2.6])
        p['words'][0]['text'] = '途中'
        with self.assertRaisesRegex(ValueError, 'align'):
            list(highlights.timed(q['scenes'][0], slide))
