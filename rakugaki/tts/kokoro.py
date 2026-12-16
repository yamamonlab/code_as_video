"""kokoro-onnx（ローカルで動く TTS）。下書き向け。

必要なもの: pip install kokoro-onnx "misaki[ja]" soundfile
モデル: kokoro-v1.0.onnx と voices-v1.0.bin を model_dir に置く（scripts/fetch_kokoro.sh）。
"""
from pathlib import Path


class Kokoro:
    def __init__(self, model_dir='.cache/kokoro', voice='jm_kumo', **_):
        from kokoro_onnx import Kokoro as _K
        from misaki import ja
        d = Path(model_dir)
        self.k = _K(str(d / 'kokoro-v1.0.onnx'), str(d / 'voices-v1.0.bin'))
        self.g2p = ja.JAG2P()
        self.voice = voice
        self.name = f'kokoro-onnx v1.0 {voice}'

    def synth(self, text, role, speed):
        r = self.g2p(text)
        phon = r[0] if isinstance(r, tuple) else r
        s, sr = self.k.create(phon, voice=self.voice, speed=speed, lang='ja', is_phonemes=True)
        return s, sr
