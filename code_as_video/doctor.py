"""手元の道具が、固定した版（versions.lock.json）と同じかを確かめる。"""
import hashlib
import json
import shutil
import subprocess
from importlib import metadata

from . import ROOT


def _sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def report():
    """(印, 文) の並び。印は OK / 違う / ない。"""
    lock = json.loads((ROOT / 'versions.lock.json').read_text(encoding='utf-8'))
    out = []
    for pkg, want in lock['python'].items():
        try:
            got = metadata.version(pkg)
            out.append(('OK' if got == want else '違う', f'python {pkg} {got}' + ('' if got == want else f'（固定は {want}）')))
        except metadata.PackageNotFoundError:
            out.append(('ない', f'python {pkg}（固定は {want}）。pip install -r requirements.txt'))
    pj = ROOT / 'node_modules' / 'hyperframes' / 'package.json'
    want = lock['node']['hyperframes']
    if pj.exists():
        got = json.loads(pj.read_text(encoding='utf-8'))['version']
        out.append(('OK' if got == want else '違う', f'hyperframes {got}' + ('' if got == want else f'（固定は {want}）。npm ci')))
    else:
        out.append(('ない', f'hyperframes（固定は {want}）。npm ci'))
    for tool in ('ffmpeg', 'ffprobe', 'node'):
        out.append(('OK', tool) if shutil.which(tool) else ('ない', tool))
    for name in ('Excalifont-Regular.ttf', 'Xiaolai-Regular.ttf', 'ShipporiMincho-SemiBold.ttf', 'ZenKakuGothicNew-Black.ttf'):
        p = ROOT / '.cache' / 'fonts' / name
        if not p.exists():
            out.append(('ない', f'書体 {name}。python3 scripts/fetch_fonts.py'))
        elif name in lock['fonts'] and _sha(p) != lock['fonts'][name]['sha256']:
            out.append(('違う', f'書体 {name}（固定した版と中身が違う）'))
        elif name in lock['fonts']:
            out.append(('OK', f'書体 {name}'))
        else:   # まとめ直した TTF は作るたびに中身が変わるので、元の包みを取得時に照合している
            out.append(('OK', f'書体 {name}（ある。中身は fetch_fonts.py が取得時に照合）'))
    from .tts import irodori
    try:
        d, _ = irodori.find()
        got = subprocess.check_output(['git', '-C', str(d), 'rev-parse', 'HEAD'], stderr=subprocess.DEVNULL).decode().strip()
        ok = got == lock['irodori']['commit']
        out.append(('OK' if ok else '違う', f'Irodori-TTS {got[:8]}' + ('' if ok else f"（固定は {lock['irodori']['commit'][:8]}）")))
    except ValueError:
        out.append(('ない', 'Irodori-TTS（--tts irodori を使うときだけ要る）。入れ方は docs/extending.md'))
    except (OSError, subprocess.CalledProcessError):
        out.append(('ない', 'Irodori-TTS の版が分からない（Git で取ったものではない）'))
    for name in ('kokoro-v1.0.onnx', 'voices-v1.0.bin'):
        p = ROOT / '.cache' / 'kokoro' / name
        if not p.exists():
            out.append(('ない', f'声のモデル {name}（--tts kokoro を使うときだけ要る）。bash scripts/fetch_kokoro.sh'))
        else:
            ok = _sha(p) == lock['voice'][name]['sha256']
            out.append(('OK' if ok else '違う', f'声のモデル {name}' + ('' if ok else '（固定した版と中身が違う）')))
    try:
        v = subprocess.check_output(['ffmpeg', '-version'], stderr=subprocess.DEVNULL).decode().split('\n')[0]
        out.append(('OK', v[:60] + '（版は固定していない。音量の整えに使う）'))
    except (OSError, subprocess.CalledProcessError):
        pass
    return out
