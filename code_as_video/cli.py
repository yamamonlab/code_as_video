"""使い方:  python3 -m code_as_video <命令> <動画のフォルダ> [--tts irodori|kokoro|silent|command] [--tts-opt 名前=値 ...]

命令:
  new     見本を写して、新しい動画のフォルダを作る（--style でスタイル、--like で見本の型を選ぶ）
  共通台本は new --like で process / relations / feedback / network / junction / dense / weather / highlights / sequence を選んで作り、all などで --style を繰り返して同時に選べる。
  styles  使えるスタイルと、その見本の型をならべる
  check   video.json を確かめる。--strict を付けると、部品の重なり・はみ出し・時刻の誤りと、足りない素材も止める
  script  人が読む台本 script.md を書く
  suggest 略称・言い換えの候補を JSON で表示する（台本は変更しない）
  align   録音済みの声から sequence の単語時刻を取る（voice / all では --word-sync）
  voice   句ごとに声を録る（build/audio/, build/segments.json）。時刻の記録 voice.lock.json と比べる
  build   場面を組む（build/video/）
  look    書き出す前に、組んだ画面をブラウザで見る（build/look/）。字のはみ出し・重なり・止まっている時間も測る
  render  MP4 に書き出す（build/<slug>.mp4）
  frames  書き出した動画から、場面ごとの途中と終わりのコマを取り出す（build/frames/）
  assets  使う画像の一覧（assets.json）と、用意できているか、本物の画像を入れると伝わりやすそうな所を出す
  doctor  手元の道具が、固定した版（versions.lock.json）と同じかを確かめる（フォルダは書かない）
  all     check --strict から frames まで通す（誤りがあれば止まる。--draft で止めずに進む）
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path


def _new(proj, style, like):
    from . import ROOT, story, styles, voice
    from .check import NAME
    common = like in ('process', 'relations', 'feedback', 'network', 'junction', 'dense', 'weather', 'highlights', 'sequence') and style is None
    if common:
        src = ROOT / 'examples' / like
        files = ()
    else:
        st = styles.load(style)
        like = like or next(iter(st.examples), None)
        if like not in st.examples:
            print(f'NG  スタイル {st.name} の見本の型は {" / ".join(st.examples) or "（なし）"}', file=sys.stderr)
            return 1
        src = st.folder / 'examples' / st.examples[like]
        files = getattr(st.scenes, 'EXAMPLE_ASSETS', {}).get(like, ())
    if not NAME.fullmatch(proj.name):
        print(f'NG  フォルダの名前「{proj.name}」は英数字と - _ だけにする（先頭は英数字、64字まで。動画のファイル名になる）', file=sys.stderr)
        return 1
    if proj.exists() and any(proj.iterdir()):
        print(f'NG  {proj} にはもう中身がある', file=sys.stderr)
        return 1
    proj.mkdir(parents=True, exist_ok=True)
    q = json.loads((src / 'video.json').read_text(encoding='utf-8'))
    q['slug'] = proj.name
    if not common and st.name != styles.DEFAULT:
        q['style'] = st.name
    (proj / 'video.json').write_text(json.dumps(q, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    if (src / 'assets.json').exists():
        shutil.copy(src / 'assets.json', proj / 'assets.json')
    lock = src / voice.LOCK
    if lock.is_file() and voice.matches(json.loads(lock.read_text(encoding='utf-8')), story.parse(q) if common else q):
        shutil.copy(lock, proj / voice.LOCK)
    if (src / 'scenes').is_dir():   # 自由に描く場面と音
        shutil.copytree(src / 'scenes', proj / 'scenes', ignore=shutil.ignore_patterns('.*'))
    if (src / 'sound.py').is_file():
        shutil.copy(src / 'sound.py', proj / 'sound.py')
    # 同梱して再配布できると宣言された見本素材だけを写す。
    for name in files:
        path = src / 'assets' / name
        if Path(name).name != name or path.is_symlink() or not path.is_file():
            raise ValueError(f'見本の素材が不正です（{name}）')
        (proj / 'assets').mkdir(exist_ok=True)
        shutil.copy(path, proj / 'assets' / name)
    print(f'OK  {proj / "video.json"}（{src.name} の見本の写し。中身を書き換える）')
    return 0


def _frames(build, slug):
    """場面ごとに、途中（6割の所）と終わりのコマを取り出し、12場面ずつ並べる。"""
    from .check import NAME

    mp4 = build / f'{slug}.mp4'
    timing = json.loads((build / 'timing.json').read_text(encoding='utf-8'))
    out = build / 'frames'
    if out.is_symlink():
        raise ValueError('コマの出力先 frames にシンボリックリンクは使えない')
    out.mkdir(exist_ok=True)

    def target(name):
        path = out / name
        if path.is_symlink():
            raise ValueError(f'確認用のコマ {name} にシンボリックリンクは使えない')
        return path

    shots = []
    for s in timing['slides']:
        if not isinstance(s.get('id'), str) or not NAME.fullmatch(s['id']):
            raise ValueError('timing.json の場面の id が不正です')
        for name, t in (('mid', s['start'] + s['duration'] * 0.6), ('end', s['start'] + s['duration'] - 0.5)):
            f = target(f'{s["id"]}_{name}.png')
            subprocess.check_call(['ffmpeg', '-v', 'error', '-y', '-ss', f'{t:.2f}', '-i', str(mp4), '-frames:v', '1', str(f)])
            shots.append(f)
    # 数百場面になっても同時に開く画像数と出力の高さを一定以下に保つ。
    sheets = []
    for start in range(0, len(shots), 24):
        group = shots[start:start + 24]
        dest = target('sheet.png' if not sheets else f'sheet_{len(sheets) + 1}.png')
        ins = [a for f in group for a in ('-i', str(f))]
        scale = ''.join(f'[{i}]scale=960:540:force_original_aspect_ratio=decrease,pad=960:540:(ow-iw)/2:(oh-ih)/2[v{i}];' for i in range(len(group)))
        inputs = ''.join(f'[v{i}]' for i in range(len(group)))
        layout = '|'.join(f'{i % 2 * 960}_{i // 2 * 540}' for i in range(len(group)))
        stack = f'{scale}{inputs}xstack=inputs={len(group)}:layout={layout}'
        subprocess.check_call(['ffmpeg', '-v', 'error', '-y', *ins, '-filter_complex', stack, str(dest)])
        sheets.append(dest)
    # 短く作り直したときは、書き出し成功後に前回の番号付き一覧だけを片付ける。
    current = set(sheets)
    for path in out.glob('sheet_*.png'):
        if (path not in current and re.fullmatch(r'sheet_(?:[2-9]|[1-9][0-9]+)\.png', path.name)
                and not path.is_symlink() and path.is_file()):
            path.unlink()
    return sheets


def _gate(q, proj, seg, stop):
    from . import assets, check, free
    if not check.has_quality(q):
        if not all(map(free.is_free, q['scenes'])):
            print('注意 このスタイルには、配置の点検がまだない。コマを目で見て確かめる')
        return 0
    bad = check.quality(assets.resolve(q, proj), seg)   # 画像の縦横比も入れて組む
    rows = check.density(q, seg)
    for sid, m, d, per in rows:
        print(f'    {sid}: 要素 {m} 個 / {d} 秒{"" if seg else "（見積もり）"} = 10秒あたり {per}')
    for b in bad:
        print(('NG  ' if stop else '注意 ') + b, file=sys.stderr if stop else sys.stdout)
    if not bad:
        print('OK  点検に合格（時刻・配置）')
    for a in check.advice(q, seg):
        print('目安 ' + a)
    return 1 if bad and stop else 0


def _record(a, q, proj, build):
    from . import tts, voice
    try:
        opts = dict(o.split('=', 1) for o in a.tts_opt)
        prov = tts.get(a.tts, **opts)
    except ValueError as e:
        print(f'NG  {e}', file=sys.stderr)
        return None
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
    return seg


def main(argv=None):
    ap = argparse.ArgumentParser(prog='code_as_video', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('command', choices=['new', 'check', 'script', 'voice', 'build', 'look', 'render', 'frames', 'all', 'assets', 'styles', 'doctor', 'suggest', 'align'])
    ap.add_argument('project', nargs='?', help='video.json があるフォルダ')
    ap.add_argument('--style', action='append', default=[], help='new のスタイル、または共通台本の出力先（複数指定可）（既定 rakugaki。python3 -m code_as_video styles で一覧）')
    ap.add_argument('--like', default=None, help='new で写す見本の型（rakugaki なら explainer / quote）')
    ap.add_argument('--at', action='append', default=[], metavar='場面:秒', help='look で見る所（何度でも。例 --at s02:12.5）。書かなければ全体を見渡す')
    ap.add_argument('--strict', action='store_true', help='check で、配置の誤りや足りない素材があれば失敗にする')
    ap.add_argument('--draft', action='store_true', help='all で、配置の誤りがあっても先へ進む。build で、まだ無い画像を点線の枠にする')
    ap.add_argument('--update-lock', action='store_true', help='voice で、時刻の記録 voice.lock.json を録り直した値に書き換える')
    ap.add_argument('--tts', default='irodori', help='声の道具: irodori / kokoro / silent / command（既定 irodori）')
    ap.add_argument('--tts-opt', action='append', default=[], metavar='名前=値', help='声の道具に渡す設定（何度でも）')
    ap.add_argument('--font-dir', default=None, help='書体の TTF がある所（既定 .cache/fonts）')
    ap.add_argument('--no-lint', action='store_true', help='render の前の HyperFrames lint を省く')
    ap.add_argument('--word-sync', action='store_true', help='voice / all で録音後に単語同期。doctor では解析環境だけを検査する')
    a = ap.parse_args(argv)
    if a.word_sync and a.command not in ('voice', 'all', 'doctor'):
        ap.error('--word-sync は voice / all / doctor 専用。録音済みなら align を使う')

    if a.command == 'doctor':
        from . import doctor, word_sync
        rows = list(word_sync.report()) if a.word_sync else doctor.report()
        for mark, text in rows:
            print(f'{mark:<3} {text}')
        return 1 if any(m == '違う' or (a.word_sync and m != 'OK') for m, _ in rows) else 0
    if a.command == 'styles':
        from . import styles
        print('共通台本   new --like process / relations / feedback / network / junction / dense / weather / highlights / sequence（all で --style を複数指定可）')
        for name in styles.available():
            st = styles.load(name)
            print(f'{name:<10} 見本: ' + ('、'.join(f'{k}（{v}）' for k, v in st.examples.items()) or 'なし')
                  + ('' if st.check and hasattr(st.check, 'quality') else f'  ※{getattr(st.scenes, "NOTE", "配置の点検はまだない")}'))
        return 0
    if not a.project:
        ap.error('動画のフォルダを書く')
    from . import assemble, assets, check, free, look, review, render, story, styles, voice
    proj = Path(a.project)
    shared = proj / 'build'
    try:
        if a.command == 'new':
            if len(a.style) > 1:
                raise ValueError('new は1種類だけ指定する。共通台本は --like で process / relations / feedback / network / junction / dense / weather / highlights / sequence を選んで作り、all でスタイルを選ぶ')
            return _new(proj, a.style[0] if a.style else None, a.like)
        raw = assets.read_json(proj / 'video.json')
        assets.load(proj)   # 読めるかを先に確かめる
        if isinstance(raw, dict) and 'format' in raw:
            source = story.parse(raw)
            if a.command == 'suggest':
                from .aliases import suggest
                print(json.dumps(list(suggest(raw)), ensure_ascii=False, indent=2))
                return 0
            if len(source['scenes']) > len(raw['scenes']):
                print(f'関係図を自動分割（全体 {len(raw["scenes"])} → {len(source["scenes"])} 場面）')
                for sc in source['scenes']:
                    if 'references' in sc:
                        if 'columns' in sc:
                            role = f'読み上げ{len(sc["phrases"])}件' if sc['phrases'] else '図の続き（無音）'
                            cols = len(sc['columns'])
                            if 'break_at' in sc:
                                cut = sc['break_at']
                                cols = f'上段{cut}列・下段{cols-cut}'
                            print(f'    {sc["id"]}  関係表 {len(sc["rows"])}行 {cols}列、矢印{len(sc["edges"])}本、{role}')
                            continue
                        future = len(sc['nodes']) - sc['carry'] - len(sc['phrases'])
                        speech = f'読み上げ{len(sc["phrases"])}件' if sc['phrases'] else '図の続き（無音）'
                        print(f'    {sc["id"]}  {speech}、再掲{sc["carry"]}件、予告{future}件')
            names = a.style or [styles.DEFAULT]
            if len(names) != len(set(names)) or '' in names:
                raise ValueError('--style に空の名前や重複がある')
            variants = [(story.project(source, name), shared / name) for name in names]
        else:
            if a.command in ('suggest', 'align') or a.word_sync:
                raise ValueError('候補抽出・単語同期には共通台本を使う')
            source = raw
            if a.style and (not isinstance(raw, dict) or a.style != [raw.get('style', styles.DEFAULT)]):
                raise ValueError('この台本のスタイルは固定。複数のスタイルには共通台本を使う')
            variants = [(source, shared)]
    except ValueError as e:
        print(f'NG  {e}', file=sys.stderr)
        return 1

    strict = a.strict or (a.command == 'all' and not a.draft)
    for q, build in variants:
        if build != shared:
            print(f'[{q["style"]}]')
        errors = check.shape(q)
        if not errors and a.command in ('check', 'voice', 'build', 'all'):
            errors = check.check(q)
        if errors:
            print('\n'.join('NG  ' + e for e in errors), file=sys.stderr)
            return 1
        if a.command in ('check', 'build', 'all'):
            errs, warns = assets.problems(q, proj)
            miss = [w for w in warns if 'まだ無い' in w]
            for w in warns:
                print(('NG  ' if strict and w in miss else '注意 ') + w, file=sys.stderr if strict and w in miss else sys.stdout)
            errs += free.problems(q, proj)
            for e in errs:
                print('NG  ' + e, file=sys.stderr)
            if errs or (strict and miss):
                return 1
        if a.command in ('check', 'all'):
            print(f'OK  {proj / "video.json"}（{len(q["scenes"])} 場面）')
            if _gate(q, proj, voice.load_timing(proj, q), strict):
                return 1

    if a.command == 'assets':
        lines, errs, warns = assets.report(source, proj)
        print('\n'.join(lines))
        for w in warns:
            print('注意 ' + w)
        for e in errs:
            print('NG  ' + e, file=sys.stderr)
        return 1 if errs else 0

    analyze = None
    if a.word_sync:
        from . import word_sync
        try:
            if a.tts == 'silent':
                raise ValueError('無音では単語同期できない')
            analyze = word_sync.prepare(source)
        except (ValueError, OSError, RuntimeError) as e:
            print(f'NG  単語同期: {e}', file=sys.stderr)
            return 1
    if a.command in ('script', 'all'):
        review.write(source, proj / 'script.md')
        print(f'OK  {proj / "script.md"}')
    if a.command in ('voice', 'all'):
        seg = _record(a, source, proj, shared)
        if seg is None:
            return 1
    if a.command == 'align' or a.word_sync:
        from . import word_sync
        try:
            seg = word_sync.align(source, shared, analyze)
        except (ValueError, OSError, RuntimeError) as e:
            print(f'NG  単語同期: {e}', file=sys.stderr)
            return 1
        count = sum('words' in p for s in seg['slides'] for p in s['phrases'])
        print(f'OK  単語同期 {count}句（build/segments.json）')
    if a.command == 'all':
        for q, build in variants:
            if build != shared:
                print(f'[{q["style"]}]')
            if _gate(q, proj, seg, strict):
                return 1

    for q, build in variants:
        if a.command in ('build', 'all'):
            kw = {'font_dir': a.font_dir} if a.font_dir else {}
            try:
                total = assemble.assemble(q, build, draft=a.draft, recording_dir=shared,
                                          hold_gap='format' in source, **kw)
            except (ValueError, FileNotFoundError) as e:
                print(f'NG  {e}', file=sys.stderr)
                return 1
            print(f'OK  {build / "video" / "index.html"}（{total:.1f} 秒）')
        if a.command in ('look', 'all'):
            if not (build / 'video/index.html').is_file():
                print(f'NG  {build} の下に場面がない。先に build を実行する', file=sys.stderr)
                return 1
            try:
                broken = look.look(q, build, a.at)
            except look.NoBrowser as e:
                print(('NG  ' if a.command == 'look' else '注意 ') + str(e), file=sys.stderr)
                broken = a.command == 'look'
            except ValueError as e:
                print(f'NG  {e}', file=sys.stderr)
                return 1
            if broken and not a.draft:
                return 1
        if a.command in ('render', 'all'):
            if not (build / 'video/index.html').is_file():
                print(f'NG  {build} の下に場面がない。先に build を実行する', file=sys.stderr)
                return 1
            try:
                out = render.render(build, build / f'{q["slug"]}.mp4', lint=not a.no_lint)
            except (ValueError, FileNotFoundError) as e:
                print(f'NG  {e}', file=sys.stderr)
                return 1
            except subprocess.CalledProcessError as e:
                print(f'NG  書き出しの道具が止まった（終了コード {e.returncode}）。理由は、すぐ上の表示にある', file=sys.stderr)
                return 1
            print(f'OK  {out}')
        if a.command in ('frames', 'all'):
            if not (build / 'timing.json').is_file() or not (build / f'{q["slug"]}.mp4').is_file():
                print(f'NG  {build} に時刻と動画が必要。先に build と render を実行する', file=sys.stderr)
                return 1
            if not shutil.which('ffmpeg'):
                print('NG  ffmpeg がない', file=sys.stderr)
                return 1
            try:
                sheets = _frames(build, q['slug'])
            except ValueError as e:
                print(f'NG  {e}', file=sys.stderr)
                return 1
            for sheet in sheets:
                print(f'OK  {sheet}（場面ごとの途中と終わり。目で見て、重なり・はみ出し・誤字を確かめる）')
    return 0
