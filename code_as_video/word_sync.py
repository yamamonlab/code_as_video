"""録音済みの各句と台本をローカルで強制アラインメントする。時刻は句の先頭からの秒数。"""
import json
import re
import tempfile
import wave
from importlib import metadata
from pathlib import Path

from . import ROOT
from .doctor import _sha as digest

LOCK = json.loads((ROOT / 'versions.lock.json').read_text(encoding='utf-8'))['word_sync']
ENGINE = 'faster-whisper-small-ja/' + LOCK['revision'] + '/' + ','.join(LOCK['python'].values())


def model_dir():
    name = 'models--' + LOCK['model'].replace('/', '--')
    return Path.home() / '.cache/huggingface/hub' / name / 'snapshots' / LOCK['revision']


def report():
    for name, expected in LOCK['python'].items():
        try:
            found = metadata.version(name)
        except metadata.PackageNotFoundError:
            yield 'ない', f'{name}（固定は {expected}、requirements-word-sync.txt を参照）'
        else:
            yield ('OK' if found == expected else '違う'), f'{name} {found}（固定は {expected}）'
    for name, expected in LOCK['files'].items():
        path = model_dir() / name
        if not path.is_file():
            yield 'ない', str(path)
        else:
            yield ('OK' if digest(path) == expected else '違う'), f"{LOCK['model']} {LOCK['revision'][:8]} {name}"


def audio_path(build, slide):
    expected = f'audio/{slide["id"]}.wav'
    path = build / expected
    if (slide.get('file') != expected or path.is_symlink() or path.parent.is_symlink()
            or not path.is_file()):
        raise ValueError(f'{expected} の録音を確認する')
    return path


def _join(words, spans):
    """一つの強調語に属する日本語のトークンを、先頭から末尾までまとめる。"""
    pos, stop = 0, 0
    for word in words:
        if pos >= stop:
            stop = pos + spans.get(pos, 0)
            unit = dict(word)
        else:
            unit['text'] += word['text']
            unit['end'] = word['end']
        pos += len(word['text'])
        if pos >= stop:
            yield unit
    if pos < stop:
        raise ValueError('強調語の末尾を検出できない')


def prepare(source):
    if not any(sc['phrases'] and sc.get('highlights') and 'pos' in sc['highlights'][0]
               for sc in source['scenes']):
        raise ValueError('単語同期には読み上げのある sequence の関係図が必要')
    return _recognizer()


def _recognizer():
    errors = [f'{mark} {label}' for mark, label in report() if mark != 'OK']
    if errors:
        raise ValueError('doctor --word-sync で環境を確認する。' + '、'.join(errors))
    try:
        from faster_whisper import WhisperModel
        from faster_whisper.tokenizer import Tokenizer
        import numpy as np
    except ImportError as e:
        raise ValueError('単語同期には faster-whisper 1.2.1 が必要') from e
    model = WhisperModel(str(model_dir()), device='cpu', compute_type='int8', local_files_only=True)
    tokenizer = Tokenizer(model.hf_tokenizer, True, task='transcribe', language='ja')

    def analyze(pcm, text, spans):
        # 48 kHz のモノラル PCM を 16 kHz に落とす。対象語の頭をまたいで符号化しない。
        samples = np.frombuffer(pcm, dtype='<i2').astype('float32')
        samples = samples[:len(samples)//3*3].reshape(-1, 3).mean(axis=1) / 32768
        if not 1600 <= len(samples) <= 480000 or np.max(np.abs(samples)) < .001:
            raise ValueError('無音、または句の長さが0.1〜30秒の範囲外')
        cuts = sorted({0, *spans, *(start + size for start, size in spans.items()), len(text)})
        tokens = [t for a, b in zip(cuts, cuts[1:]) for t in tokenizer.encode(text[a:b])]
        encoded = model.encode(model.feature_extractor(samples)[:, :3000])
        words = model.find_alignment(tokenizer, [tokens], encoded, len(samples)//160)[0]
        units = (dict(text=w['word'], start=round(float(w['start']), 3), end=round(float(w['end']), 3))
                 for w in words)
        return list(_join(units, spans))
    return analyze


def _measure(path, slide, marks, analyze):
    with wave.open(str(path), 'rb') as wav:
        if wav.getparams()[:3] != (1, 2, 48000) or abs(wav.getnframes()/48000 - slide['slide_duration']) > .002:
            raise ValueError(f'{path.name} の音声形式または長さが録音記録と違う')
        for i, p in enumerate(slide['phrases']):
            spans = {m['pos']: m['length'] for m in marks if m['cue'] == i and m['length']}
            if p['offset'] < 0 or not .1 <= p['duration'] <= 30:
                raise ValueError('単語同期は0.1〜30秒の句に対応')
            wav.setpos(round(p['offset'] * 48000))
            pcm = wav.readframes(round(p['duration'] * 48000))
            p['words'] = analyze(pcm, p['text'], spans)
    slide['wav_sha256'] = digest(path)


def indexed(phrase):
    pos = 0
    for word in phrase['words']:
        yield pos, word
        pos += len(word['text'])


def valid(slide, engine, scene):
    """通常の録音に単語記録を混ぜない。同期した句は文字列全体と区間を照合する。"""
    marks = getattr(scene, 'highlights', scene.get('highlights', []))
    required = bool(engine and slide['phrases'] and marks and 'pos' in marks[0])
    if not required and 'wav_sha256' not in slide:
        return all('words' not in p for p in slide['phrases'])
    sha = slide.get('wav_sha256')
    if engine != ENGINE or not isinstance(sha, str) or not re.fullmatch('[0-9a-f]{64}', sha):
        return False
    for p in slide['phrases']:
        words = p.get('words')
        if not isinstance(words, list) or not words:
            return False
        pos, prev = 0, 0
        for w in words:
            if not isinstance(w, dict) or not isinstance(w.get('text'), str) or not w['text']:
                return False
            a, b = w.get('start'), w.get('end')
            if (not all(type(t) in (int, float) and 0 <= t <= p['duration'] for t in (a, b))
                    or not prev <= a <= b or not p['text'].startswith(w['text'], pos)):
                return False
            pos += len(w['text'])
            prev = b
        if pos != len(p['text']) or prev == 0:
            return False
    if required:
        for mark in marks:
            if not mark['length']:
                continue
            p = slide['phrases'][mark['cue']]
            if not any(i == mark['pos'] and len(w['text']) == mark['length'] and w['end'] > w['start']
                       for i, w in indexed(p)):
                return False
    return True


def align(source, build, analyze=None):
    from . import voice
    path = build / 'segments.json'
    if path.is_symlink() or build.is_symlink() or not path.is_file():
        raise ValueError('先に voice で録音する')
    seg = json.loads(path.read_text(encoding='utf-8'))
    if isinstance(seg, dict) and 'word_sync' in seg and isinstance(seg.get('slides'), list):
        # 別名の追加やモデル変更後でも、同じ録音から再計算できる。
        seg.pop('word_sync')
        for slide in seg['slides']:
            if isinstance(slide, dict) and isinstance(slide.get('phrases'), list):
                slide.pop('wav_sha256', None)
                for phrase in slide['phrases']:
                    if isinstance(phrase, dict):
                        phrase.pop('words', None)
    if not voice.matches(seg, source) or str(seg.get('provider')).startswith('silent'):
        raise ValueError('台本に合う音声付きの録音が必要')
    analyze = analyze or prepare(source)
    for sc, slide in zip(source['scenes'], seg['slides']):
        marks = sc.get('highlights', [])
        if not slide['phrases'] or not marks or 'pos' not in marks[0]:
            continue
        try:
            _measure(audio_path(build, slide), slide, marks, analyze)
        except (wave.Error, EOFError, IndexError) as e:
            raise ValueError(f'{slide["id"]} の録音と単語を照合できない') from e
    seg['word_sync'] = ENGINE
    if not voice.matches(seg, source):
        raise ValueError('単語時刻が台本または句の範囲と一致しない')
    # 失敗時には直前の録音記録を維持する。
    with tempfile.TemporaryDirectory(dir=build) as folder:
        tmp = Path(folder) / path.name
        tmp.write_text(json.dumps(seg, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        tmp.replace(path)
    return seg
