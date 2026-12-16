"""使い方:  python -m rakugaki <命令> <動画のフォルダ> [--tts kokoro|silent|command] [--tts-opt 名前=値 ...]

命令:
  check   video.json を確かめる
  script  人が読む台本 script.md を書く
  voice   句ごとに声を録る（build/audio/, build/segments.json）
  build   場面を組む（build/video/）
  render  MP4 に書き出す（build/<slug>.mp4）
  all     check から render まで通す
"""
import argparse
import json
import sys
from pathlib import Path


def main(argv=None):
    ap = argparse.ArgumentParser(prog='rakugaki', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('command', choices=['check', 'script', 'voice', 'build', 'render', 'all'])
    ap.add_argument('project', help='video.json があるフォルダ')
    ap.add_argument('--tts', default='kokoro', help='声の道具: kokoro / silent / command（既定 kokoro）')
    ap.add_argument('--tts-opt', action='append', default=[], metavar='名前=値', help='声の道具に渡す設定（何度でも）')
    ap.add_argument('--font-dir', default=None, help='書体の TTF がある所（既定 .cache/fonts）')
    ap.add_argument('--no-lint', action='store_true', help='render の前の HyperFrames lint を省く')
    a = ap.parse_args(argv)

    from . import assemble, check, review, render, tts, voice
    proj = Path(a.project)
    q = json.loads((proj / 'video.json').read_text(encoding='utf-8'))
    build = proj / 'build'
    steps = ['check', 'script', 'voice', 'build', 'render'] if a.command == 'all' else [a.command]

    for step in steps:
        if step == 'check' or a.command in ('voice', 'build') and step == a.command:
            errs = check.check(q)
            if errs:
                print('\n'.join('NG  ' + e for e in errs), file=sys.stderr)
                return 1
            if step == 'check':
                print(f'OK  {proj / "video.json"}（{len(q["scenes"])} 場面）')
                seg = json.loads((build / 'segments.json').read_text(encoding='utf-8')) if (build / 'segments.json').exists() else None
                for sid, m, d, per in check.density(q, seg):
                    mark = '    ' if per >= check.DENSE else '薄い'
                    print(f'{mark}  {sid}: 要素 {m} 個 / {d} 秒{"" if seg else "（見積もり）"} = 10秒あたり {per}（目安 {check.DENSE} 以上）')
        if step == 'script':
            review.write(q, proj / 'script.md')
            print(f'OK  {proj / "script.md"}')
        if step == 'voice':
            opts = dict(o.split('=', 1) for o in a.tts_opt)
            seg = voice.record(q, build, tts.get(a.tts, **opts))
            print(f'OK  声 {seg["provider"]}: ' + ' '.join(f'{s["id"]}={s["slide_duration"]}s' for s in seg['slides']))
        if step == 'build':
            kw = {'font_dir': a.font_dir} if a.font_dir else {}
            total = assemble.assemble(q, build, **kw)
            print(f'OK  {build / "video" / "index.html"}（{total:.1f} 秒）')
        if step == 'render':
            out = render.render(build, build / f'{q["slug"]}.mp4', lint=not a.no_lint)
            print(f'OK  {out}')
    return 0
