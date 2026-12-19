"""使い方:  python3 -m code_as_video <命令> <動画のフォルダ> [--tts irodori|kokoro|silent|command] [--tts-opt 名前=値 ...]

命令:
  new     見本を写して、新しい動画のフォルダを作る（--style でスタイル、--like で見本の型を選ぶ）
  styles  使えるスタイルと、その見本の型をならべる
  check   video.json を確かめる。--strict を付けると、合格の基準（密度・重なり・収まり。基準のあるスタイルだけ）も判定する
  script  人が読む台本 script.md を書く
  voice   句ごとに声を録る（build/audio/, build/segments.json）。時刻の記録 voice.lock.json と比べる
  build   場面を組む（build/video/）
  render  MP4 に書き出す（build/<slug>.mp4）
  frames  書き出した動画から、場面ごとの途中と終わりのコマを取り出す（build/frames/）
  assets  使う画像の一覧（assets.json）と、用意できているか、本物の画像を入れると伝わりやすそうな所を出す
  doctor  手元の道具が、固定した版（versions.lock.json）と同じかを確かめる（フォルダは書かない）
  all     check --strict から frames まで通す（基準に届かなければ止まる。--draft で止めずに進む）
"""
import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

def _new(proj, style, like):
    from . import styles, voice
    from .check import NAME
    st = styles.load(style)
    like = like or next(iter(st.examples), None)
    if like not in st.examples:
        print(f'NG  スタイル {st.name} の見本の型は {" / ".join(st.examples) or "（なし）"}', file=sys.stderr)
        return 1
    if not NAME.fullmatch(proj.name):
        print(f'NG  フォルダの名前「{proj.name}」は英数字と - _ だけにする（先頭は英数字、64字まで。動画のファイル名になる）', file=sys.stderr)
        return 1
    if proj.exists() and any(proj.iterdir()):
        print(f'NG  {proj} にはもう中身がある', file=sys.stderr)
        return 1
    proj.mkdir(parents=True, exist_ok=True)
    src = st.folder / 'examples' / st.examples[like]
    q = json.loads((src / 'video.json').read_text(encoding='utf-8'))
    q['slug'] = proj.name
    if st.name != styles.DEFAULT:
        q['style'] = st.name
    (proj / 'video.json').write_text(json.dumps(q, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    if (src / 'assets.json').exists():
        shutil.copy(src / 'assets.json', proj / 'assets.json')
    lock = src / voice.LOCK
    if lock.is_file() and voice.matches(json.loads(lock.read_text(encoding='utf-8')), q):
        shutil.copy(lock, proj / voice.LOCK)
    # 同梱して再配布できると宣言された見本素材だけを写す。
    for name in getattr(st.scenes, 'EXAMPLE_ASSETS', {}).get(like, ()):
        path = src / 'assets' / name
        if Path(name).name != name or path.is_symlink() or not path.is_file():
            raise ValueError(f'見本の素材が不正です（{name}）')
        (proj / 'assets').mkdir(exist_ok=True)
        shutil.copy(path, proj / 'assets' / name)
    print(f'OK  {proj / "video.json"}（{st.name} の見本 {st.examples[like]} の写し。中身を書き換える）')
    return 0


def _frames(build, slug):
    """場面ごとに、途中（6割の所）と終わりのコマを取り出し、1枚に並べる。"""
    mp4 = build / f'{slug}.mp4'
    timing = json.loads((build / 'timing.json').read_text(encoding='utf-8'))
    out = build / 'frames'
    out.mkdir(exist_ok=True)
    shots = []
    for s in timing['slides']:
        for name, t in (('mid', s['start'] + s['duration'] * 0.6), ('end', s['start'] + s['duration'] - 0.5)):
            f = out / f'{s["id"]}_{name}.png'
            subprocess.check_call(['ffmpeg', '-v', 'error', '-y', '-ss', f'{t:.2f}', '-i', str(mp4), '-frames:v', '1', str(f)])
            shots.append(f)
    ins = [a for f in shots for a in ('-i', str(f))]
    rows = -(-len(shots) // 2)
    subprocess.check_call(['ffmpeg', '-v', 'error', '-y', *ins, '-filter_complex',
                           ''.join(f'[{i}]scale=960:-1[v{i}];' for i in range(len(shots)))
                           + ''.join(f'[v{i}]' for i in range(len(shots))) + f'xstack=inputs={len(shots)}:layout='
                           + '|'.join(f'{(i % 2) * 960}_{(i // 2) * 540}' for i in range(len(shots))) if len(shots) > 1 else '[0]scale=960:-1',
                           str(out / 'sheet.png')])
    return out / 'sheet.png', rows


def main(argv=None):
    ap = argparse.ArgumentParser(prog='code_as_video', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('command', choices=['new', 'check', 'script', 'voice', 'build', 'render', 'frames', 'all', 'assets', 'styles', 'doctor'])
    ap.add_argument('project', nargs='?', help='video.json があるフォルダ')
    ap.add_argument('--style', default=None, help='new で使うスタイル（既定 rakugaki。python3 -m code_as_video styles で一覧）')
    ap.add_argument('--like', default=None, help='new で写す見本の型（rakugaki なら explainer / quote）')
    ap.add_argument('--strict', action='store_true', help='check で、合格の基準に届かなければ失敗にする')
    ap.add_argument('--draft', action='store_true', help='all で、基準に届かなくても先へ進む。build で、まだ無い画像を点線の枠にする')
    ap.add_argument('--update-lock', action='store_true', help='voice で、時刻の記録 voice.lock.json を録り直した値に書き換える')
    ap.add_argument('--tts', default='irodori', help='声の道具: irodori / kokoro / silent / command（既定 irodori）')
    ap.add_argument('--tts-opt', action='append', default=[], metavar='名前=値', help='声の道具に渡す設定（何度でも）')
    ap.add_argument('--font-dir', default=None, help='書体の TTF がある所（既定 .cache/fonts）')
    ap.add_argument('--no-lint', action='store_true', help='render の前の HyperFrames lint を省く')
    a = ap.parse_args(argv)

    if a.command == 'doctor':
        from . import doctor
        rows = doctor.report()
        for mark, text in rows:
            print(f'{mark:<3} {text}')
        return 1 if any(m == '違う' for m, _ in rows) else 0
    if a.command == 'styles':
        from . import styles
        for name in styles.available():
            st = styles.load(name)
            print(f'{name:<10} 見本: ' + ('、'.join(f'{k}（{v}）' for k, v in st.examples.items()) or 'なし')
                  + ('' if st.check and hasattr(st.check, 'quality') else '  ※合格の基準はまだない'))
        return 0
    if not a.project:
        ap.error('動画のフォルダを書く')
    from . import assemble, assets, check, review, render, tts, voice
    proj = Path(a.project)
    if a.command == 'new':
        return _new(proj, a.style, a.like)
    q = json.loads((proj / 'video.json').read_text(encoding='utf-8'))
    bad = check.shape(q)   # 名前と型とスタイルは、どの命令でも先に確かめる（ファイル名と HTML に入るため）
    if bad:
        print('\n'.join('NG  ' + e for e in bad), file=sys.stderr)
        return 1
    build = proj / 'build'
    steps = ['check', 'script', 'voice', 'build', 'render', 'frames'] if a.command == 'all' else [a.command]
    dense, big_ = check.gates(q)   # 合格の基準（基準のないスタイルでは None）
    strict = a.strict or (a.command == 'all' and not a.draft)

    def gate(seg, stop):
        """合格の基準を判定して表示する。stop が真なら、届かないとき 1 を返す。"""
        if not check.has_quality(q):
            print('注意 このスタイルには、合格の基準（密度・重なり）がまだない。コマを目で見て確かめる')
            return 0
        bad = check.quality(assets.resolve(q, proj), seg)   # 画像の縦横比も入れて組む
        rows = check.density(q, seg)
        for sid, m, d, per in rows:
            print(f'    {sid}: 要素 {m} 個 / {d} 秒{"" if seg else "（見積もり）"} = 10秒あたり {per}')
        for b in bad:
            print(('NG  ' if stop else '注意 ') + b, file=sys.stderr if stop else sys.stdout)
        if not bad:
            detail = f'、図は10秒あたり {dense} 以上、濃い場面 {big_} 個以上' if dense and rows else ''
            print(f'OK  合格の基準（時刻・配置{detail}）')
        return 1 if bad and stop else 0

    if a.command == 'assets':
        lines, errs, warns = assets.report(q, proj)
        print('\n'.join(lines))
        for w in warns:
            print('注意 ' + w)
        for e in errs:
            print('NG  ' + e, file=sys.stderr)
        return 1 if errs else 0

    for step in steps:
        if step == 'check' or a.command == 'build':   # 画像の一覧は、どのスタイルでも確かめる
            errs, warns = assets.problems(q, proj)
            miss = [w for w in warns if 'まだ無い' in w]
            for w in warns:
                print(('NG  ' if strict and w in miss else '注意 ') + w, file=sys.stderr if strict and w in miss else sys.stdout)
            for e in errs:
                print('NG  ' + e, file=sys.stderr)
            if errs or (strict and miss):
                return 1
        if step == 'check' or a.command in ('voice', 'build'):
            errs = check.check(q)
            if errs:
                print('\n'.join('NG  ' + e for e in errs), file=sys.stderr)
                return 1
            if step == 'check':
                print(f'OK  {proj / "video.json"}（{len(q["scenes"])} 場面）')
                if gate(voice.load_timing(proj, q), strict):
                    return 1
        if step == 'script':
            review.write(q, proj / 'script.md')
            print(f'OK  {proj / "script.md"}')
        if step == 'voice':
            opts = dict(o.split('=', 1) for o in a.tts_opt)
            try:
                prov = tts.get(a.tts, **opts)
            except ValueError as e:
                print(f'NG  {e}', file=sys.stderr)
                return 1
            try:
                seg = voice.record(q, build, prov)
            finally:
                getattr(prov, 'close', lambda: None)()
            print(f'OK  声 {seg["provider"]}: ' + ' '.join(f'{s["id"]}={s["slide_duration"]}s' for s in seg['slides']))
            lock = proj / voice.LOCK
            if a.tts != 'silent':
                if lock.exists() and not a.update_lock and voice.matches(json.loads(lock.read_text(encoding='utf-8')), q):
                    d = voice.drift(seg, json.loads(lock.read_text(encoding='utf-8')))
                    big = {k: v for k, v in d.items() if abs(v) > 0.3}
                    print(('注意 記録（voice.lock.json）と長さが違う場面: ' + ' '.join(f'{k}{v:+}秒' for k, v in big.items())
                           + '。台本か声を変えたなら --update-lock で記録を更新する') if big else 'OK  声の長さは記録（voice.lock.json）と同じ（差 0.3 秒以内）')
                else:
                    voice.write_lock(proj, seg)
                    print(f'OK  {lock}（声の時刻の記録。Git に入れる）')
            if a.command == 'all' and gate(seg, strict):   # 実測でもう一度判定する
                return 1
        if step == 'build':
            kw = {'font_dir': a.font_dir} if a.font_dir else {}
            try:
                total = assemble.assemble(q, build, draft=a.draft, **kw)
            except (ValueError, FileNotFoundError) as e:
                print(f'NG  {e}', file=sys.stderr)
                return 1
            print(f'OK  {build / "video" / "index.html"}（{total:.1f} 秒）')
        if step == 'render':
            out = render.render(build, build / f'{q["slug"]}.mp4', lint=not a.no_lint)
            print(f'OK  {out}')
        if step == 'frames':
            if not shutil.which('ffmpeg'):
                print('NG  ffmpeg がない', file=sys.stderr)
                return 1
            sheet, _ = _frames(build, q['slug'])
            print(f'OK  {sheet}（場面ごとの途中と終わり。目で見て、重なり・はみ出し・誤字を確かめる）')
    return 0
