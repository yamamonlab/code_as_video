"""句ごとに声を録り、決まった間でつないで、1場面1本の WAV と segments.json（実測）を作る。"""
import json
import struct
import subprocess
import wave
from pathlib import Path

from .scenes import TOKENS

V = TOKENS['voice']


def _trim(s, sr):
    """合成の頭と尻の無音を詰める（句の開始位置を正確にするため）。"""
    idx = [i for i, x in enumerate(s) if abs(x) > 0.01]
    if not idx:
        return list(s)
    return list(s[max(0, idx[0] - int(0.02 * sr)): idx[-1] + int(0.06 * sr)])


def _write_wav(path, samples, sr):
    with wave.open(str(path), 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(b''.join(struct.pack('<h', max(-32767, min(32767, int(x * 32767)))) for x in samples))


def _duration(path):
    out = subprocess.check_output(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', str(path)])
    return float(out.decode().strip())


def record(quote, build_dir, provider):
    audio = Path(build_dir) / 'audio'
    audio.mkdir(parents=True, exist_ok=True)
    slides = []
    silent = provider.__class__.__name__ == 'Silent'
    for sc in quote['scenes']:
        buf, meta, sr, t, prev = [], [], None, V['head_pad'], None
        for i, ph in enumerate(sc['phrases']):
            role = ph.get('role', 'narration')
            speed = V['speed_quote'] if role == 'quote' else V['speed_narration']
            s, psr = provider.synth(ph['text'] if silent else ph.get('tts', ph['text']), role, speed)
            if sr is None:
                sr = psr
                buf += [0.0] * int(V['head_pad'] * sr)
            elif psr != sr:
                raise ValueError('TTS の sample rate が句ごとに違う')
            if i > 0:
                gap = V['gap']
                if role == 'quote' and prev != 'quote':
                    gap = V['gap_before_quote']
                elif prev == 'quote':
                    gap = V['gap_after_quote_line']
                buf += [0.0] * int(gap * sr)
                t += gap
            s = list(s) if silent else _trim(s, sr)
            d = len(s) / sr
            meta.append({'text': ph['text'], 'role': role, 'offset': round(t, 3), 'duration': round(d, 3)})
            buf += s
            t += d
            prev = role
        buf += [0.0] * int((V['tail_pad_quote'] if prev == 'quote' else V['tail_pad']) * sr)
        raw, out = audio / f"{sc['id']}.raw.wav", audio / f"{sc['id']}.wav"
        _write_wav(raw, buf, sr)
        af = ['-ar', '48000', '-ac', '1'] if silent else ['-af', 'loudnorm=I=-16:TP=-1.5:LRA=11', '-ar', '48000', '-ac', '1']
        subprocess.check_call(['ffmpeg', '-v', 'error', '-y', '-i', str(raw), *af, str(out)])
        raw.unlink()
        slides.append({'id': sc['id'], 'file': f"audio/{sc['id']}.wav", 'phrases': meta, 'slide_duration': round(_duration(out), 3)})
    seg = {'provider': provider.name, 'scene_gap': V['scene_gap'], 'slides': slides}
    (Path(build_dir) / 'segments.json').write_text(json.dumps(seg, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return seg


LOCK = 'voice.lock.json'


def matches(seg, quote):
    """時刻の記録が、いまの台本（場面と句の文）と合っているか。台本を直したあとの古い記録を使わないため。"""
    got = {s['id']: [p['text'] for p in s['phrases']] for s in seg.get('slides', [])}
    return got == {sc['id']: [p['text'] for p in sc['phrases']] for sc in quote['scenes']}


def load_timing(proj, quote):
    """句の時刻。固定した記録（voice.lock.json）、なければ録ったまま（build/）。台本と合わないものは使わない。なければ None。"""
    for p in (Path(proj) / LOCK, Path(proj) / 'build' / 'segments.json'):
        if p.exists():
            seg = json.loads(p.read_text(encoding='utf-8'))
            if matches(seg, quote):
                return seg
    return None


def drift(seg, lock):
    """録り直した声と、固定した記録との、場面ごとの長さの差（秒）。"""
    old = {s['id']: s['slide_duration'] for s in lock['slides']}
    return {s['id']: round(s['slide_duration'] - old[s['id']], 2) for s in seg['slides'] if s['id'] in old}


def write_lock(proj, seg):
    keep = {'provider': seg['provider'], 'scene_gap': seg.get('scene_gap', 0.4),
            'slides': [{'id': s['id'], 'phrases': s['phrases'], 'slide_duration': s['slide_duration']} for s in seg['slides']]}
    (Path(proj) / LOCK).write_text(json.dumps(keep, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
