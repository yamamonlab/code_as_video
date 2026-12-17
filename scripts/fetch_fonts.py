#!/usr/bin/env python3
"""書体を .cache/fonts/ に取ってくる（どれも SIL Open Font License 1.1。リポジトリには入れない）。

  python3 scripts/fetch_fonts.py [出力先]

  Excalifont      npm の @excalidraw/excalidraw に入っている woff2（7分割）を1つの TTF にまとめる
  Xiaolai         npm の @fontsource/xiaolai の woff2 を TTF にする
  Shippori Mincho google/fonts の TTF をそのまま取る
取ってきたものは versions.lock.json の sha256 と照合する（違えば止まる）。
必要なもの: npm、fonttools、brotli
"""
import hashlib
import io
import json
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path

from fontTools.merge import Merger
from fontTools.ttLib import TTFont

EXCALIDRAW = '@excalidraw/excalidraw@0.18.1'
XIAOLAI = '@fontsource/xiaolai@5.2.1'
SHIPPORI = 'https://raw.githubusercontent.com/google/fonts/99c71a05dd6b9e1224bd42d3ecef52ad91f72f65/ofl/shipporimincho/ShipporiMincho-SemiBold.ttf'


LOCK = json.loads((Path(__file__).resolve().parent.parent / 'versions.lock.json').read_text(encoding='utf-8'))['fonts']


def verify(data, want, what):
    got = hashlib.sha256(data).hexdigest()
    if got != want:
        raise SystemExit(f'NG  {what} が、固定した版と違う（sha256 {got}）。versions.lock.json を確かめる')


def npm_pack(spec, tmp):
    name = subprocess.check_output(['npm', 'pack', spec, '--silent'], cwd=tmp).decode().strip().splitlines()[-1]
    verify((Path(tmp) / name).read_bytes(), LOCK[spec]['tarball_sha256'], spec)
    d = Path(tmp) / (name + '.d')
    with tarfile.open(Path(tmp) / name) as t:
        t.extractall(d, filter='data')
    return d / 'package'


def to_ttf(src, dst):
    f = TTFont(src)
    f.flavor = None
    f.save(dst)


def main():
    out = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / '.cache' / 'fonts')
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        pkg = npm_pack(EXCALIDRAW, tmp)
        parts = []
        for i, w in enumerate(sorted((pkg / 'dist' / 'prod' / 'fonts' / 'Excalifont').glob('*.woff2'))):
            p = Path(tmp) / f'ex{i}.ttf'
            to_ttf(w, p)
            parts.append(str(p))
        Merger().merge(parts).save(out / 'Excalifont-Regular.ttf')
        print('OK  Excalifont-Regular.ttf')

        pkg = npm_pack(XIAOLAI, tmp)
        to_ttf(next((pkg / 'files').glob('*400-normal.woff2')), out / 'Xiaolai-Regular.ttf')
        print('OK  Xiaolai-Regular.ttf')

    with urllib.request.urlopen(SHIPPORI) as r:
        data = r.read()
    verify(data, LOCK['ShipporiMincho-SemiBold.ttf']['sha256'], 'ShipporiMincho-SemiBold.ttf')
    TTFont(io.BytesIO(data))   # 壊れていないか確かめる
    (out / 'ShipporiMincho-SemiBold.ttf').write_bytes(data)
    print('OK  ShipporiMincho-SemiBold.ttf')
    print(f'書体は {out} に置いた')


if __name__ == '__main__':
    main()
