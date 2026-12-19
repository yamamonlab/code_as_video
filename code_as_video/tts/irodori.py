"""Irodori-TTS v5（手元で動く日本語の TTS）。標準の声。

Irodori は依存が大きく Python の版も違うので、Irodori 側の Python で irodori_worker.py を1つ動かし、
句を1行ずつ渡す（モデルを読むのは1回だけ）。このリポジトリの Python には何も足さない。

置き場所: root の設定、環境変数 CODE_AS_VIDEO_IRODORI、.cache/irodori の順に探す（docs/extending.md）。
声: 最初の1回だけ、説明文と種から参照の声を作って .cache/irodori-voice/ に置き、全部の句をその声で読む。
    自分で用意した声を使うなら ref=声.wav。本人の同意がない人の声は使わない。
"""
import array
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

from .. import ROOT

LOCK = json.loads((ROOT / 'versions.lock.json').read_text(encoding='utf-8'))['irodori']
WORKER = Path(__file__).with_name('irodori_worker.py')
VOICE = '落ち着いた低めの声の男性'
REF_STYLE = '穏やかに、ゆっくりと話す'   # 参照の声を作るときだけ使う
STYLE = 'はっきりと、ほどよい速さで読むナレーション'
PACE = 1.4   # 見本3本が合格の基準に届く速さ（1秒6字前後）。遅いと、10秒あたりの図の量が足りなくなる
REF_TEXT = 'こんにちは。イロドリの新しいバージョンで、音声を作るテストをしています。'
SETUP = 'Irodori-TTS v5 が要る（入れ方は docs/extending.md の「Irodori」）。入れずに試すなら --tts kokoro か --tts silent'


def find(root=None):
    """Irodori-TTS の置き場所と、その中の Python。"""
    d = Path(root or os.environ.get('CODE_AS_VIDEO_IRODORI') or ROOT / '.cache' / 'irodori').expanduser()
    for py in (d / '.venv' / 'bin' / 'python', d / '.venv' / 'Scripts' / 'python.exe'):
        if py.exists() and (d / 'irodori_tts').is_dir():
            return d, py
    raise ValueError(f'{d} に Irodori-TTS がない。{SETUP}')


def read_wav(path):
    with wave.open(str(path), 'rb') as w:
        if w.getnchannels() != 1 or w.getsampwidth() != 2:
            raise ValueError('Irodori の WAV がモノラル 16bit ではない')
        a = array.array('h', w.readframes(w.getnframes()))
        if sys.byteorder == 'big':
            a.byteswap()
        return [x / 32768 for x in a], w.getframerate()


class Irodori:
    def __init__(self, root=None, ref=None, voice=VOICE, style=STYLE, seed='42', device='auto', steps='40', pace=PACE, **other):
        if other:
            raise ValueError(f'irodori の設定にない名前: {" ".join(other)}（root / ref / voice / style / seed / device / steps / pace）')
        self.seed, self.style, self.steps = int(seed), style, int(steps)
        self.pace = float(pace)
        if not 0.5 <= self.pace <= 2:
            raise ValueError('pace は 0.5 から 2 まで')
        if ref and not Path(ref).expanduser().is_file():
            raise ValueError(f'参照の声がない: {ref}')
        d, py = find(root)
        self.proc = None
        self.tmp = tempfile.TemporaryDirectory()
        self.proc = subprocess.Popen([str(py), str(WORKER), str(d), device, LOCK['model'], LOCK['revision']],
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding='utf-8')
        try:
            self._read()   # モデルを読み終えた合図
            if ref:
                self.ref = Path(ref).expanduser().resolve()
                who = 'ref ' + hashlib.sha256(self.ref.read_bytes()).hexdigest()[:8]
            else:
                self.ref = self._reference(voice)
                who = f'{voice} / seed {self.seed}'
        except BaseException:
            self.close()
            raise
        self.name = f'Irodori-TTS-v5-Small {who} / {style} / pace {self.pace:g}'

    def _reference(self, voice):
        key = json.dumps([LOCK['revision'], voice, REF_STYLE, self.seed, self.steps, REF_TEXT], ensure_ascii=False)
        out = ROOT / '.cache' / 'irodori-voice' / (hashlib.sha256(key.encode('utf-8')).hexdigest()[:16] + '.wav')
        if not out.exists():
            out.parent.mkdir(parents=True, exist_ok=True)
            part = out.with_suffix('.part.wav')
            self._ask(text=REF_TEXT, voice_caption=voice, style_caption=REF_STYLE, out=str(part))
            part.replace(out)
        return out

    def _read(self):
        line = self.proc.stdout.readline()
        if not line:
            raise RuntimeError(f'Irodori が止まった（終了 {self.proc.wait()}）。上の表示を見る')
        r = json.loads(line)
        if 'error' in r:
            raise RuntimeError('Irodori: ' + r['error'])
        return r

    def _ask(self, **req):
        try:
            self.proc.stdin.write(json.dumps({'seed': self.seed, 'num_steps': self.steps, **req}, ensure_ascii=False) + '\n')
            self.proc.stdin.flush()
        except OSError:
            pass   # 係が止まっている。理由は _read が伝える
        return self._read()

    def synth(self, text, role, speed):
        out = Path(self.tmp.name) / 'out.wav'
        self._ask(text=text, ref_wav=str(self.ref), style_caption=self.style or None,
                  duration_scale=1 / (speed * self.pace), out=str(out))
        return read_wav(out)

    def close(self):
        if self.proc:
            try:
                self.proc.stdin.close()
            except OSError:
                pass   # 先に止まっていても、後片づけは続ける
            try:
                self.proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait()
            self.proc.stdout.close()
            self.proc = None
        self.tmp.cleanup()
