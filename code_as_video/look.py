"""書き出す前に、組んだ画面をブラウザで見る。

数や一覧で絵を縛る代わりに、実際に出た画面を測って見せる。止めるのは、書き出しが壊れるもの（スクリプトの誤り、
外からの読み込み、同じ時刻なのに変わる絵）だけ。字のはみ出しや重なりは「見る所」として時刻とコマを出し、直すかは作る人が決める。
"""
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

STEP = .5          # 見渡すときの刻み（秒）
KEEP = 1.0         # これより短い重なりやはみ出し（通りすぎる途中など）は言わない
STILL = 4.0        # これより長く絵が変わらなければ知らせる
SMALL = 24         # 画面の短い辺が 1080 のときの、小さすぎる字（px）
SLOW = 60          # 1コマがこれより長くかかれば（秒）、描く関数が終わっていないとみる
LIMIT = 300        # 画面を見る命令を待つ上限（秒）。コマの数だけ延ばす
HERE = Path(__file__).resolve().parent


class NoBrowser(RuntimeError):
    pass


def browser():
    """HYPERFRAMES_BROWSER_PATH、HyperFrames や Puppeteer が取ってきたもの、手元の Chrome の順に探す。"""
    own = os.environ.get('HYPERFRAMES_BROWSER_PATH')
    if own:
        if not Path(own).is_file():
            raise NoBrowser(f'HYPERFRAMES_BROWSER_PATH の {own} が無い')
        return own
    for base in ('.cache/hyperframes', '.cache/puppeteer'):
        found = [p for p in (Path.home() / base).glob('**/chrome-headless-shell*') if p.is_file() and os.access(p, os.X_OK)]
        if found:
            return str(max(found, key=lambda p: p.stat().st_mtime))
    for name in ('google-chrome', 'google-chrome-stable', 'chromium', 'chromium-browser', 'chrome'):
        if shutil.which(name):
            return shutil.which(name)
    for app in ('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', '/Applications/Chromium.app/Contents/MacOS/Chromium'):
        if Path(app).is_file():
            return app
    raise NoBrowser('Chrome か Chromium が見つからない。環境変数 HYPERFRAMES_BROWSER_PATH に場所を書く')


# ---- 測った字と箱から、見る所を出す -------------------------------------------------------

def _edges(e, angle):
    """傾きを戻した座標での (左, 上, 右, 下)。"""
    c, s = math.cos(-angle), math.sin(-angle)
    x, y = e['x'] * c - e['y'] * s, e['x'] * s + e['y'] * c
    return x - e['w'] / 2, y - e['h'] / 2, x + e['w'] / 2, y + e['h'] / 2


def _shared(a, b):
    w, h = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
    return max(0, w) * max(0, h)


def _area(r):
    return max(1e-6, (r[2] - r[0]) * (r[3] - r[1]))


def measure(frame, width, height):
    """コマ1つの [(種類, 字, 文)]。"""
    out, k = [], min(width, height) / 1080
    texts = [dict(t, box=_edges(t, 0)) for t in frame['texts']]
    texts = [t for t in texts if _shared(t['box'], (0, 0, width, height)) > .02 * _area(t['box'])]
    for i, t in enumerate(texts):
        word = t['text'][:24]
        seen = _shared(t['box'], (0, 0, width, height)) / _area(t['box'])
        if seen < .97:
            out.append(('cut', word, f'「{word}」が画面の端で切れている'))
        if t['size'] < SMALL * k:
            out.append(('small', word, f'「{word}」の字が小さい（{int(t["size"])}px）'))
        # 字の入れ物: HTML は、地や枠のあるいちばん近い親。Canvas は、中心を含む、先に描かれた箱のうち、いちばん小さいもの
        own = _edges(t, t['angle'])
        holds = [_edges(b, t['angle']) for b in frame['boxes'] if b['order'] < t['order'] and b.get('canvas') == t.get('canvas')
                 if (abs(b['angle'] - t['angle']) < .02 and b['h'] >= .9 * t['size'] and b['w'] >= .5 * t['w'] if t.get('canvas') else b['order'] == t.get('holder'))]
        cx, cy = (own[0] + own[2]) / 2, (own[1] + own[3]) / 2
        holds = [b for b in holds if not t.get('canvas') or b[0] <= cx <= b[2] and b[1] <= cy <= b[3]]
        if holds:
            b = min(holds, key=_area)
            over = max(b[0] - own[0], own[2] - b[2], b[1] - own[1], own[3] - b[3])
            if over > 3 * k:
                out.append(('over', word, f'「{word}」が入れ物から {over:.0f}px はみ出している'))
        for b in frame['boxes']:   # あとから描かれた箱に、一部だけ隠れている（全部隠れるのは、場面の切り替えなど）
            if t.get('canvas') and b.get('canvas') and b['order'] > t['order']:
                part = _shared(t['box'], _edges(b, 0)) / _area(t['box'])
                if .12 < part < .95:
                    out.append(('hidden', word, f'「{word}」の一部が、上の物に隠れている'))
                    break
        for u in texts[i + 1:]:
            both, least = _shared(t['box'], u['box']), min(_area(t['box']), _area(u['box']))
            same = both > .8 * least and (t['text'] in u['text'] or u['text'] in t['text'])   # 同じ字を、色を変えて上に重ねたもの
            if t['text'] != u['text'] and not same and both > .15 * least:
                other = u['text'][:24]
                out.append(('overlap', f'{word}/{other}', f'「{word}」と「{other}」が重なっている'))
    return out


def findings(shots, frames, width, height, step=STEP):
    """続いた時間が長いものだけを、[(場面, 始まり, 終わり, 種類, 文, コマの番号)] にまとめる。shots は場面ごとに時刻の順。"""
    runs, out = {}, []

    def close(key):
        first, last, text, where = runs.pop(key)
        if shots[last]['t'] - shots[first]['t'] >= KEEP:
            out.append((shots[first]['scene'], shots[first]['t'], shots[last]['t'], key[0], text, where))

    for i, (shot, frame) in enumerate(zip(shots, frames)):
        if i and shot['scene'] != shots[i - 1]['scene']:
            for key in list(runs):
                close(key)
        now = {(kind, word): text for kind, word, text in measure(frame, width, height)}
        for key in [k for k in runs if k not in now]:
            close(key)
        for key, text in now.items():
            first = runs[key][0] if key in runs else i
            runs[key] = (first, i, text, (first + i + 1) // 2)
    for key in list(runs):
        close(key)
    first = 0
    for i in range(1, len(shots) + 1):
        if i == len(shots) or shots[i]['scene'] != shots[first]['scene'] or frames[i]['hash'] != frames[first]['hash']:
            if shots[i - 1]['t'] - shots[first]['t'] >= STILL:
                out.append((shots[first]['scene'], shots[first]['t'], shots[i - 1]['t'], 'still', '絵が動かない', first))
            first = i
    # 小さい字は1つずつ言うと長いので、場面ごとに1行にする
    small = {}
    for f in [f for f in out if f[3] == 'small']:
        out.remove(f)
        small.setdefault(f[0], []).append(f)
    for sid, fs in small.items():
        fs.sort(key=lambda f: f[1])
        size = [int(re.search(r'（(\d+)px', f[4])[1]) for f in fs]
        words = [f[4].split('の字が')[0] for f in fs]
        out.append((sid, fs[0][1], max(f[2] for f in fs), 'small',
                    f'字が小さい（{min(size)}{"" if min(size) == max(size) else f"〜{max(size)}"}px）: ' + ''.join(words[:3]) + (f' ほか{len(words) - 3}つ' if len(words) > 3 else ''), fs[-1][5]))
    order = {s['scene']: n for n, s in reversed(list(enumerate(shots)))}
    return sorted(out, key=lambda f: (order[f[0]], f[1]))


# ---- 命令 ---------------------------------------------------------------------------------

def _run(job):
    node = shutil.which('node')
    if not node:
        raise NoBrowser('node がない（22 以上）')
    with tempfile.TemporaryDirectory(prefix='cav-look-', ignore_cleanup_errors=True) as profile:
        p = subprocess.Popen([node, str(HERE / 'look.mjs')], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             text=True, encoding='utf-8')
        try:
            out, err = p.communicate(json.dumps(dict(job, profile=profile, slow=SLOW)), timeout=LIMIT + 5 * len(job['shots']))
        except subprocess.TimeoutExpired as e:
            raise NoBrowser(f'画面を見る命令が {e.timeout:.0f} 秒たっても終わらない') from None
        finally:
            if p.poll() is None:   # 途中でやめるときは、look.mjs がブラウザも終わらせる
                p.terminate()
                try:
                    p.communicate(timeout=15)
                except subprocess.TimeoutExpired:
                    p.kill()
                    p.communicate()
    if p.returncode or not out:
        raise NoBrowser('画面を開けない: ' + (err.strip()[-600:] or f'終了コード {p.returncode}'))
    return json.loads(out)


def _points(at, slides):
    out = []
    for spec in at:
        sid, _, sec = spec.rpartition(':')
        if sid not in slides or not re.fullmatch(r'\d+(\.\d+)?', sec) or float(sec) > slides[sid]['duration']:
            raise ValueError(f'--at {spec} は「場面の id:その場面の頭からの秒」にする（場面は {" / ".join(slides)}）')
        out.append({'scene': sid, 't': float(sec)})
    return out


def look(q, build, at=()):
    """build/look/ に画面を置き、見る所を表示する。書き出しが壊れるものがあれば True。"""
    from . import free
    build = Path(build)
    timing = json.loads((build / 'timing.json').read_text(encoding='utf-8'))
    html = (build / 'video' / 'index.html').read_text(encoding='utf-8')
    width, height = (int(re.search(rf'data-{k}="(\d+)"', html).group(1)) for k in ('width', 'height'))
    slides = {s['id']: s for s in timing['slides']}
    out = build / 'look'
    points = _points(at, slides)
    if not at:
        shutil.rmtree(out, ignore_errors=True)
    (out / 'frames').mkdir(parents=True, exist_ok=True)
    shots = points or [{'scene': sid, 't': round(i * STEP, 2)} for sid, s in slides.items() for i in range(math.ceil(s['duration'] / STEP))]
    for s in shots:
        s['time'] = slides[s['scene']]['start'] + s['t']
        s['file'] = f'{s["scene"]}_{s["t"]:g}.png' if at else f'frames/{s["scene"]}_{s["t"]:05.1f}.jpg'
        s['scale'] = 1 if at else min(1, 960 / width)
    drawn = {sc['id'] for sc in q['scenes'] if free.is_free(sc)}
    recheck, sheets = [], []
    if not at:
        for sid in drawn:
            mine = [i for i, s in enumerate(shots) if s['scene'] == sid]
            recheck += [mine[len(mine) * k // 4] for k in (1, 2, 3)]
        cells = []
        for sid, s in slides.items():   # 1場面につき、3秒ごとに1枚ほど
            mine = [i for i, x in enumerate(shots) if x['scene'] == sid]
            n = max(2, min(16, round(s['duration'] / 3)))
            cells += [{'shot': i, 'label': f'{sid}  {shots[i]["t"]:g}s'} for i in dict.fromkeys(mine[min(len(mine) - 1, round((j + .5) * len(mine) / n))] for j in range(n))]
        cols = 4 if width >= height else 6
        sheets = [{'file': f'sheet{"" if not k else f"_{k // 24 + 1}"}.png', 'cells': cells[k:k + 24], 'cols': cols, 'width': 480 if width >= height else 300}
                  for k in range(0, len(cells), 24)]
    ends = [s['start'] for s in timing['slides'][1:]] + [timing['total'] + 1]
    got = _run({'browser': browser(), 'dir': str(build / 'video'), 'out': str(out), 'width': width, 'height': height,
                'scenes': [{'id': s['id'], 'start': s['start'], 'shown': e - s['start']} for s, e in zip(timing['slides'], ends)],
                'shots': shots, 'recheck': sorted(set(recheck)), 'sheets': sheets})
    bad = [f'画面のスクリプトの誤り: {e}' for e in got['errors']]
    bad += [f'外から読み込もうとした（止めた）: {u}' for u in got['outside']]
    bad += [f'{sid}: 描き直すと絵が変わる。時刻 t だけから描く（実際の時計や Math.random、前のコマの結果に頼らない）'
            for sid in dict.fromkeys(shots[i]['scene'] for i in sorted(got['changed']))]
    for b in bad:
        print('NG  ' + b, file=sys.stderr)
    if got.get('stopped'):
        return True
    if at:
        for s, f in zip(shots, got['frames']):
            print(f'OK  {out / s["file"]}')
            for _, _, text in measure(f, width, height):
                print(f'見る所 {s["scene"]} {s["t"]:g}秒: {text}')
        return bool(bad)
    seen = findings(shots, got['frames'], width, height)
    for sid, a, b, _, text, i in seen:
        print(f'見る所 {sid} {a:g}〜{b:g}秒: {text}（{out / shots[i]["file"]}）')
    (out / 'report.json').write_text(json.dumps([dict(zip(('scene', 'from', 'to', 'kind', 'text', 'frame'), (*f[:5], shots[f[5]]['file']))) for f in seen],
                                                ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    for s in sheets:
        print(f'OK  {out / s["file"]}（場面の流れ。目で見て、話が伝わるかを確かめる）')
    return bool(bad)
