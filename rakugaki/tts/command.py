"""外のコマンドで録る。好きな TTS をつなぐための入口。

--tts command --tts-opt cmd="mytts --text {text} --out {out} --speed {speed}"
コマンドは {out} に WAV を1つ書く。{text} {role} {speed} が置き換わる（シェルは通さない）。
"""
import shlex
import subprocess
import tempfile
from pathlib import Path


class Command:
    def __init__(self, cmd=None, **_):
        if not cmd:
            raise ValueError('--tts command には --tts-opt cmd="..." が要る')
        self.cmd = cmd
        self.name = 'command: ' + shlex.split(cmd)[0]

    def synth(self, text, role, speed):
        import soundfile as sf
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / 'out.wav'
            args = [a.format(text=text, out=str(out), role=role, speed=speed) for a in shlex.split(self.cmd)]
            subprocess.check_call(args)
            s, sr = sf.read(str(out), dtype='float32')
            if getattr(s, 'ndim', 1) > 1:
                s = s.mean(axis=1)
            return s, sr
