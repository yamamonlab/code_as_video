"""build/video/ を HyperFrames で MP4 に書き出す。"""
import os
import shutil
import subprocess
from pathlib import Path

from .scenes import ROOT


def _cli():
    local = ROOT / 'node_modules' / 'hyperframes' / 'bin' / 'hyperframes.mjs'
    if local.exists():
        return ['node', str(local)]
    raise FileNotFoundError('hyperframes がない。リポジトリの直下で npm install を実行する')


def render(build_dir, out, lint=True):
    video = Path(build_dir) / 'video'
    out = Path(out).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    if not shutil.which('ffmpeg'):
        raise FileNotFoundError('ffmpeg がない')
    env = dict(os.environ)
    if lint:
        subprocess.check_call([*_cli(), 'lint'], cwd=video, env=env)
    subprocess.check_call([*_cli(), 'render', '-o', str(out)], cwd=video, env=env)
    return out
