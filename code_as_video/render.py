"""build/video/ を HyperFrames で MP4 に書き出す。"""
import os
import re
import shutil
import subprocess
from pathlib import Path

from . import ROOT


def _cli():
    local = ROOT / 'node_modules' / 'hyperframes' / 'bin' / 'hyperframes.mjs'
    if local.exists():
        return ['node', str(local)]
    raise FileNotFoundError('hyperframes がない。リポジトリの直下で npm install を実行する')


def _run(cmd, **kw):
    """書き出しの経過を短く表示する。画面のスクリプトが止まっていたら、絵の抜けた動画を成功にしない。"""
    broken, shown = [], -1
    with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace', **kw) as p:
        for line in p.stdout:   # \r だけの行の区切りも、text=True では改行として届く
            line = line.rstrip()
            frame = re.search(r'frame (\d+)/(\d+)', line)
            if 'PAGEERROR' in line:
                broken.append(line.split('] ', 1)[-1])
            if re.search(r'sub_timeline_(readiness_timeout|script_failure)', line):
                broken.append('場面の読み込みが済む前に、撮り始めた（読み込めないファイルがないか、look で確かめる）')
            if re.search(r'\[INFO\]', line) or not line.strip():
                continue
            if frame:   # コマごとの行は、1割ごとに1行だけ
                tenth = int(frame[1]) * 10 // max(1, int(frame[2]))
                if tenth == shown:
                    continue
                shown = tenth
            print(line, flush=True)
    if p.returncode:
        raise subprocess.CalledProcessError(p.returncode, cmd)
    if broken:
        raise ValueError('書き出し中に、画面のスクリプトが止まった（動画の絵が抜けている）: ' + ' / '.join(dict.fromkeys(broken)))


def render(build_dir, out, lint=True):
    video = Path(build_dir) / 'video'
    out = Path(out).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    if not shutil.which('ffmpeg'):
        raise FileNotFoundError('ffmpeg がない')
    env = dict(os.environ)
    if lint:
        subprocess.check_call([*_cli(), 'lint'], cwd=video, env=env)
    # 並列キャプチャの区切りで、別の時刻の字幕や札が数フレーム混じるのを防ぐ。
    part = out.with_name(f'{out.stem}.part{out.suffix}')   # 書き出せたときだけ、前の動画と入れ替える
    try:
        _run([*_cli(), 'render', '--workers', '1', '-o', str(part)], cwd=video, env=env)
        part.replace(out)
    finally:
        part.unlink(missing_ok=True)
    return out
