"""音楽と効果音。動画のフォルダに sound.py があれば、組み立てのときに声の下へ敷く。

    def sound(bed, film):
        for i in range(int(film.total / .3)):                       # 音楽は自由に作る
            bed.note(i * .3, [60, 64, 67, 72][i % 4], volume=.1)
        bed.file(0, 'bgm', volume=.3)                               # 用意した曲（assets.json の名前。出所と条件が要る）
        bed.thud(film.at('s02', 2, 'ルート'))                        # 効果音は、声の時刻に合わせる

作るのは build/audio/bed.wav。声が鳴っているあいだは自動で下げ、声と足しても音が割れない大きさに抑える。
標準ライブラリだけで動く。bed.put に数の並びを渡せば、どんな音でも置ける。
"""
import importlib.util
import math
import operator
import random
import struct
import subprocess
import sys
import wave
from array import array
from functools import lru_cache
from pathlib import Path

from . import assets
from .cues import seconds

RATE = 48000
BLOCK = 480          # 声の大きさを見る刻み（10ミリ秒）
DUCK = .5            # 声が鳴っているあいだの大きさ
CEILING = .89        # 声と足したときの上限（約 -1 dBFS）


class Film:
    """時刻を聞く相手。どれも動画の頭からの秒を返す。"""

    def __init__(self, timing, seg):
        self.total = timing['total']
        self._start = {s['id']: s['start'] for s in timing['slides']}
        self._slides = {s['id']: s for s in seg['slides']}
        self.scenes = list(self._start)

    def start(self, sid):
        self._phrases(sid)
        return self._start[sid]

    def end(self, sid):
        return self.start(sid) + self._slides[sid]['slide_duration']

    def at(self, sid, phrase=0, word=None, shift=0):
        """場面 sid の phrase 番目の句で word を言う時刻（'$' は句の終わり）。"""
        ph = self._phrases(sid)
        if not isinstance(phrase, int):
            raise ValueError(f'sound.py: film.at("{sid}", …) の2つめは句の番号（0 から）。語は3つめに書く')
        if not -len(ph) <= phrase < len(ph):
            raise ValueError(f'sound.py: {sid} に句の番号 {phrase} がない（句は {len(ph)} 個）')
        if word not in (None, '$') and word not in ph[phrase]['text']:
            raise ValueError(f'sound.py: {sid} の語「{word}」が句「{ph[phrase]["text"]}」にない')
        return self._start[sid] + seconds([phrase, word, shift], ph)

    def _phrases(self, sid):
        if sid not in self._slides:
            raise ValueError(f'sound.py: 場面 {sid} がない（場面は {" / ".join(self.scenes)}）')
        return self._slides[sid]['phrases']


@lru_cache(maxsize=512)
def _note(midi, length, bright):
    f, n = 440 * 2 ** ((midi - 69) / 12) * 2 * math.pi / RATE, int(length * RATE)
    d = 4.5 / RATE
    return array('f', [(math.sin(f * i) * math.exp(-i * d) + bright * math.sin(f * 2.76 * i) * math.exp(-i * d * 3.1)
                        + .2 * math.sin(f * 2 * i) * math.exp(-i * d * 1.6)) * min(1, i / 160, (n - i) / 960) for i in range(n)])


@lru_cache(maxsize=256)
def _noise(length, low, high, seed):
    rng, n = random.Random(seed), int(length * RATE)
    a, b = 1 - math.exp(-2 * math.pi * high / RATE), 1 - math.exp(-2 * math.pi * low / RATE)
    fast = slow = 0.0
    out = array('f')
    for _ in range(n):
        fast += a * (rng.uniform(-1, 1) - fast)
        slow += b * (fast - slow)
        out.append(fast - slow)
    top = max(map(abs, out), default=1) or 1
    return array('f', [x / top for x in out])


class Bed:
    def __init__(self, total, proj=None, manifest=None):
        self.n = round(total * RATE)
        self.left, self.right = array('f', bytes(4 * self.n)), array('f', bytes(4 * self.n))
        self.proj, self.manifest = proj, manifest or {}
        self.used = False

    def put(self, t, samples, volume=1.0, pan=0.0):
        """t 秒に、-1〜1 の数の並び（48kHz）を足す。pan は -1（左）〜1（右）。"""
        i = round(t * RATE)
        if i < 0:
            samples, i = samples[-i:], 0
        m = min(len(samples), self.n - i)
        if m <= 0:
            return
        self.used = True
        for side, gain in ((self.left, volume * min(1, 1 - pan)), (self.right, volume * min(1, 1 + pan))):
            side[i:i + m] = array('f', map(operator.add, side[i:i + m], (x * gain for x in samples[:m])))

    # ---- よく使う音。気に入らなければ put で自分の音を置く ----

    def note(self, t, midi, length=1.1, volume=.12, pan=0.0, bright=.35):
        """はじく音（カリンバや木琴に近い）。midi は 60 が真ん中のド。"""
        self.put(t, _note(midi, length, bright), volume, pan)

    def noise(self, t, length, low=500, high=4200, volume=.1, pan=0.0, shape=None, seed=1):
        """low〜high Hz のざわめき。shape は 0〜1 の進み具合から大きさを返す関数（書かなければ山なり）。"""
        x = _noise(round(length, 3), low, high, seed)
        shape = shape or (lambda k: math.sin(math.pi * k) ** 2)
        n = len(x)
        self.put(t, array('f', [v * shape(i / n) for i, v in enumerate(x)]), volume, pan)

    def thud(self, t, volume=.35, pan=0.0):
        """判子を押す、物が着く、のような低い音。"""
        self.put(t, array('f', [math.sin(2 * math.pi * (95 * i / RATE + 1 - math.exp(-40 * i / RATE))) * math.exp(-22 * i / RATE)
                                for i in range(int(.22 * RATE))]), volume, pan)
        self.noise(t, .06, 300, 2500, volume * .4, pan, lambda k: (1 - k) ** 3)

    def file(self, t, name, volume=.3, pan=0.0, start=0.0, length=None, fade=1.0):
        """用意した音（assets.json の kind が sound の名前）を置く。"""
        a = self.manifest.get(name)
        if not isinstance(a, dict) or a.get('kind') != 'sound':
            raise ValueError(f'音「{name}」が assets.json に無い（kind は sound。source と license も書く）')
        path = Path(self.proj) / a['file']
        if not path.is_file():
            raise FileNotFoundError(f'音「{name}」のファイル {a["file"]} がまだ無い')
        length = min(length or self.n / RATE, self.n / RATE - t)
        if length <= 0:   # 動画が終わったあと
            return
        got = subprocess.run(['ffmpeg', '-v', 'error', '-ss', str(start), '-t', str(length), '-i', str(path),
                              '-f', 'f32le', '-ac', '2', '-ar', str(RATE), '-'], capture_output=True)
        if got.returncode or not got.stdout:
            raise ValueError(f'音「{name}」（{a["file"]}）を読めない: {got.stderr.decode(errors="replace").strip()[-300:] or "音が入っていない"}')
        x = array('f')
        x.frombytes(got.stdout)
        f, m = max(1, int(fade * RATE)), len(x) // 2
        for side, own in ((0, -1), (1, 1)):
            y = x[side::2]
            for i in range(max(0, m - f), m):   # 終わりを消えるように下げる
                y[i] *= (m - i) / f
            self.put(t, y, volume * min(1, 1 + pan * own), own)


def _voice_levels(video, timing, blocks):
    """声の大きさ（10ミリ秒ごとの最大値）を、動画の頭からの並びにする。"""
    out = [0.0] * blocks
    for s in timing['slides']:
        with wave.open(str(video / 'audio' / f'{s["id"]}.wav')) as w:
            if w.getsampwidth() != 2:
                raise ValueError(f'{s["id"]}.wav は 16bit にする')
            step = w.getframerate() * BLOCK // RATE
            first = round(s['start'] * RATE / BLOCK)
            for i in range(first, blocks):
                data = array('h')
                data.frombytes(w.readframes(step))
                if not data:
                    break
                out[i] = max(max(data), -min(data)) / 32768
    return out


def _gains(voice, left, right):
    """声の下では下げ、足しても割れないようにする大きさ（刻みごと）。急に変わらないよう前後をならす。"""
    talk = [v > .02 for v in voice]
    want = [DUCK if any(talk[max(0, i - 12):i + 25]) else 1.0 for i in range(len(voice))]
    for i, v in enumerate(voice):
        a = i * BLOCK
        top = max(max(map(abs, left[a:a + BLOCK]), default=0), max(map(abs, right[a:a + BLOCK]), default=0))
        room = max(0.0, CEILING - v)
        if top * want[i] > room:
            want[i] = room / top
    low = [min(want[max(0, i - 6):i + 7]) for i in range(len(want))]
    return [sum(low[max(0, i - 6):i + 7]) / len(low[max(0, i - 6):i + 7]) for i in range(len(low))]


def finish(bed, voice, out):
    gains = _gains(voice, bed.left, bed.right) + [1.0]
    data = array('h', bytes(4 * bed.n))
    for k, side in enumerate((bed.left, bed.right)):
        for b in range(len(gains) - 1):
            g, d, a = gains[b], (gains[b + 1] - gains[b]) / BLOCK, b * BLOCK
            for i in range(a, min(a + BLOCK, bed.n)):
                data[2 * i + k] = round(max(-1.0, min(1.0, side[i] * (g + d * (i - a)))) * 32767)
    if struct.pack('=h', 1) != struct.pack('<h', 1):
        data.byteswap()
    with wave.open(str(out), 'wb') as w:
        w.setparams((2, 2, RATE, 0, 'NONE', 'not compressed'))
        w.writeframes(data.tobytes())


def make(proj, video, timing, seg):
    """sound.py があれば build/video/audio/bed.wav を作り、その道筋を返す。無ければ None。"""
    src = Path(proj) / 'sound.py'
    if not src.is_file():
        return None
    spec = importlib.util.spec_from_file_location('cav_sound', src)
    mod = importlib.util.module_from_spec(spec)
    keep, sys.dont_write_bytecode = sys.dont_write_bytecode, True   # 動画のフォルダに __pycache__ を作らない
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.dont_write_bytecode = keep
    if not callable(getattr(mod, 'sound', None)):
        raise ValueError('sound.py に def sound(bed, film) を書く')
    bed = Bed(timing['total'], proj, assets.load(proj))
    mod.sound(bed, Film(timing, seg))
    if not bed.used:
        return None
    out = Path(video) / 'audio' / 'bed.wav'
    finish(bed, _voice_levels(Path(video), timing, math.ceil(bed.n / BLOCK)), out)
    return out
