"""自由に描く場面（"type": "free"）。

台本（句）と声の時刻は、ほかの場面と同じ。絵だけを videos/<slug>/scenes/<場面の id>.html に、
HTML / CSS / SVG / Canvas / WebGL のどれででも書く。部品も、置き方も、動きも決めない。

    {"id": "s02", "type": "free", "shows": "配達員が町をたずねて回り、朝から夜になる",
     "phrases": [{"text": "…"}], "cues": {"root": [2, "ルート"]}, "images": {"logo": {"asset": "example-ai"}}}

土台が絵に渡すもの:
  CSS   --scene-start（動画の頭から）、--scene-dur、--p0 --p1 …（句の頭。場面の頭から）、--cue-<名前>
  JS    cav.scene(({root, W, H, duration, phrases, at, cues, images, rnd, ease}) => t => { t 秒の絵を描く })
  字の置き換え  {{ID}}（場面の id）、{{image:<名前>}}（画像の道筋）

ここで止めるのは、書き出しが壊れるもの（ファイルが無い、外から読む、場面の外へはみ出す HTML）と、
出所の書いていない素材だけ。絵の良し悪しは look で実際の画面を見て決める。
"""
import json
import os
import re
import shutil
from pathlib import Path, PurePosixPath

from .cues import seconds

KEYS = {'id', 'type', 'headline', 'shows', 'phrases', 'file', 'cues', 'images'}
FILE = re.compile(r'scenes/[A-Za-z0-9][A-Za-z0-9_-]{0,63}\.html')
NAME = re.compile(r'[A-Za-z][A-Za-z0-9_-]{0,63}')
USED = re.compile(r'(?<![A-Za-z0-9_./-])(?:\.{0,2}/|[A-Za-z0-9_-]+/\.\./)*(assets/[A-Za-z0-9._/-]+)')   # ../assets/x.png や /assets/x.png も
UP = re.compile(r'(?<![A-Za-z0-9_./-])(?:\.\./)+(?=assets/)')
TEXTS = ('.html', '.js', '.mjs', '.css', '.svg', '.json', '.glsl', '.vert', '.frag', '.txt', '.md', '.csv')   # scenes/ に置けるもの。素材は assets/ に置き、出所を書く
# 読み込みとして効く所だけを見る（出典として書いた URL の字や、SVG の xmlns は止めない）
OUTSIDE = re.compile(r'''(?:\b(?:src|href|poster|data)\s*=\s*["']?|url\(\s*["']?|\bfrom\s*["']|\bimport\s*\(?\s*["']|@import\s+["']|'''
                     r'''\b(?:fetch|importScripts|Worker|WebSocket|EventSource)\s*\(\s*["'`])\s*((?:https?:|wss?:)?//[^\s"'`)>]+)''', re.I)
SCRIPT = re.compile(r'<!--.*?-->|<script(?P<attr>(?:\s[^>]*)?)>(?P<code>.*?)</script\s*>', re.I | re.S)
WHOLE = re.compile(r'<!doctype|</?(?:html|head|body|section)\b', re.I)


def is_free(sc):
    return isinstance(sc, dict) and sc.get('type') == 'free'


def styled(q, seg=None):
    """スタイルが描く場面だけの (台本, 時刻)。自由な場面は、スタイルの点検に渡さない。"""
    if not any(map(is_free, q['scenes'])):
        return q, seg
    keep = [sc for sc in q['scenes'] if not is_free(sc)]
    ids = {sc['id'] for sc in keep}
    return dict(q, scenes=keep), seg and dict(seg, slides=[s for s in seg['slides'] if s['id'] in ids])


def path_of(sc):
    return sc.get('file') or f'scenes/{sc["id"]}.html'


def shape(q):
    """台本に書く所の形。絵のファイルは problems が見る。"""
    from .check import _at, _cue
    errs = []
    for sc in filter(is_free, q['scenes']):
        sid = sc['id']
        for k in sorted(sc.keys() - KEYS):
            errs.append(f'{sid}: 未知の項目 {k}（free で使えるのは {" / ".join(sorted(KEYS))}）')
        if not isinstance(sc.get('shows'), str) or not sc['shows'].strip():
            errs.append(f'{sid}: shows に、画面で何が起きるかを書く（台本を読む人が、録音の前に絵を思い浮かべるため）')
        if 'headline' in sc and not isinstance(sc['headline'], str):
            errs.append(f'{sid}: headline は字にする')
        if not isinstance(path_of(sc), str) or not FILE.fullmatch(path_of(sc)):
            errs.append(f'{sid}: file は scenes/<英数字の名前>.html にする')
        cues, images = sc.get('cues', {}), sc.get('images', {})
        if not isinstance(cues, dict):
            errs.append(f'{sid}: cues は {{ "名前": [句の番号, "語", ずらす秒] }} にする')
            cues = {}
        for name, spec in cues.items():
            if not NAME.fullmatch(name) or spec is None or not _cue(spec):
                errs.append(f'{sid}.cues.{name}: 英数字の名前に、[句の番号, "語", ずらす秒] か秒の数を書く')
            else:
                _at(errs, f'{sid}.cues.{name}', spec, sc['phrases'])
        if not (isinstance(images, dict) and all(NAME.fullmatch(k) and isinstance(v, dict) and any(isinstance(v.get(x), str) and v[x] for x in ('asset', 'src'))
                                                 for k, v in images.items())):
            errs.append(f'{sid}: images は {{ "名前": {{ "asset": "assets.json の名前" }} }} にする')
    return errs


SKIP = shutil.ignore_patterns('.*', 'Thumbs.db', 'desktop.ini')


def _files(folder):
    """人が置いたファイル。OS が作るもの（隠しファイルなど）は除く。"""
    found = []
    for at, folders, names in os.walk(folder, followlinks=True):   # リンク先のフォルダも、組むときに写る
        here = Path(at).resolve()
        folders[:] = [x for x in folders if not x.startswith('.') and (here / x).resolve() not in (here, *here.parents)]   # 自分を指すリンクは回らない
        found += [Path(at) / x for x in names if not SKIP(at, [x]) and (here / x).is_file()]
    return sorted(found)


def sources(q, proj):
    """自由な場面と音が使う、人が書いたファイル（scenes/ の下と sound.py）。"""
    proj, out = Path(proj), []
    if any(map(is_free, q['scenes'])):
        out += [p for p in _files(proj / 'scenes') if p.suffix in TEXTS]
    if (proj / 'sound.py').is_file():
        out.append(proj / 'sound.py')
    return out


def _read(p):
    return p.read_text(encoding='utf-8', errors='replace')   # UTF-8 でない字は problems が知らせる


def text_of(q, proj):
    """画面に出る字をもれなく含む文（書体を使う字だけに絞るため）。"""
    return ''.join(_read(p) for p in sources(q, proj) if p.suffix != '.py')


def used_assets(q, proj, manifest):
    """場面のファイルと sound.py が使う素材の (一覧の名前の集合, 一覧に無い道筋の並び)。

    プログラムで組み立てた道筋（`assets/${n}.png` など）は、字を見ても分からない。もれなく記録するために、
    自由な場面のある動画では、assets/ に置いたものを全部、一覧と比べる。
    """
    names, unknown = set(), []
    by_file = {a['file'].rstrip('/'): n for n, a in manifest.items() if isinstance(a, dict) and isinstance(a.get('file'), str)}

    def owner(f):   # 一覧には、フォルダごとに1行で書いてもよい
        return next((by_file[x] for x in (f, *map(str, PurePosixPath(f).parents)) if x in by_file), None)

    for p in sources(q, proj):
        text = _read(p)
        for f in USED.findall(text):
            if owner(f):
                names.add(owner(f))
            elif (Path(proj) / f).is_file() or Path(f).suffix:
                unknown.append((p.relative_to(proj).as_posix(), f))
        if p.name == 'sound.py':
            names |= {n for n in manifest if re.search(rf'''["']{re.escape(n)}["']''', text)}
    if any(map(is_free, q['scenes'])):
        said = {f for _, f in unknown}
        placed = [p.relative_to(proj).as_posix() for p in _files(Path(proj) / 'assets')]
        unknown += [('置いてある素材', f) for f in placed if not owner(f) and f not in said]
    return names, sorted(set(unknown))


def problems(q, proj):
    """絵のファイルについて、直さないと書き出しが壊れる所。"""
    proj, errs = Path(proj), []
    for sc in filter(is_free, q['scenes']):
        p = proj / path_of(sc)
        if not p.is_file():
            errs.append(f'{sc["id"]}: 絵のファイル {path_of(sc)} がまだ無い（書き方は docs/free-scenes.md）')
        elif WHOLE.search(_read(p)):
            errs.append(f'{sc["id"]}: {path_of(sc)} は場面の中身だけを書く（html / head / body / section は土台が付ける）')
        else:
            for name in re.findall(r'\{\{image:([^}]*)\}\}', _read(p)):
                if name not in sc.get('images', {}):
                    errs.append(f'{sc["id"]}: {{{{image:{name}}}}} が、台本の images に無い')
    if any(map(is_free, q['scenes'])):
        for p in _files(proj / 'scenes'):
            if p.suffix not in TEXTS:
                errs.append(f'{p.relative_to(proj).as_posix()}: scenes/ に置くのは絵のコードだけ（{" ".join(TEXTS)}）。画像や音などの素材は assets/ に置き、出所を assets.json に書く')
    for p in sources(q, proj):
        try:
            text = p.read_text(encoding='utf-8')
        except UnicodeDecodeError:
            errs.append(f'{p.relative_to(proj).as_posix()}: 文字コードを UTF-8 にする')
            continue
        if p.suffix != '.py':
            for url in OUTSIDE.findall(text):
                errs.append(f'{p.relative_to(proj).as_posix()}: 外から読み込んでいる（{url[:80]}）。書き出すたびに絵が変わらないよう、'
                            'ファイルを assets/ に置き、出所を assets.json に書く')
    return errs


def _scripts_out(body, sc, video):
    """その場に書いたスクリプトを、1つずつファイル（video/cav/）に分ける。

    HyperFrames は、ページの中のスクリプトを全部1つにつないで body の最後へ移す。そのままだと、どの場面のものか分からなくなり、
    別の場面と変数の名前がぶつかり、1つの誤りで全部が止まる。src で読むスクリプトは、書いた所にそのまま残る。
    module は移されないが、最上位で読み込みを待てる。最後まで動いたことを cav.passed で知らせ、書き出しを待たせる。
    (中身, module の名前の並び) を返す。
    """
    count, modules = 0, []

    def out(m):
        nonlocal count
        if m['attr'] is None:   # 注釈の中のスクリプトは動かない
            return m.group()
        src = re.search(r'''\bsrc\s*=\s*(?:"([^"]*)"|'([^']*)'|([^"'\s>]+))''', m['attr'], re.I)
        kind = re.search(r'\btype\s*=\s*["\']?([^"\'\s>]+)', m['attr'], re.I)
        kind = kind[1].lower() if kind else ''
        if kind == 'module':
            modules.append(f'{sc["id"]}-module-{len(modules) + 1}')
            passed = f'cav.passed({json.dumps(modules[-1])});'
            if src:   # 同じファイルは1度しか動かないので、読み直しても終わりを待つだけになる
                return f'{m.group()}<script type="module">await import(new URL({json.dumps(src[1] or src[2] or src[3])}, document.baseURI));{passed}</script>'
            return f'<script{m["attr"]}>{m["code"]}\n;{passed}</script>'
        if src or not m['code'].strip() or kind not in ('', 'text/javascript', 'application/javascript'):
            return m.group()
        count += 1
        name = f'cav/{sc["id"]}-{count}.js'
        (video / 'cav').mkdir(parents=True, exist_ok=True)
        # 誤りの行番号が、書いたファイルと同じになるように、前の行の数だけ空ける
        lines = '\n' * body.count('\n', 0, m.start('code'))
        (video / name).write_text(f'{lines}(() => {{{m["code"]}\n}})();\n//# sourceURL={path_of(sc)}\n', encoding='utf-8')
        return f'<script src="./{name}"></script>'

    return SCRIPT.sub(out, body), modules


def render(sc, seg, proj, canvas, video):
    """場面1つの <section>。スクリプトは video/cav/ に置く。"""
    sid = sc['id']
    ph = [{'text': p['text'], 'role': p.get('role', 'narration'), 'start': p['offset'], 'end': round(p['offset'] + p['duration'], 3)}
          for p in seg['phrases']]
    cues = {k: round(seconds(v, seg['phrases']), 3) for k, v in sc.get('cues', {}).items()}
    images = {k: {'src': v['src'], 'aspect': v.get('_aspect')} for k, v in sc.get('images', {}).items() if v.get('src')}
    body = (Path(proj) / path_of(sc)).read_text(encoding='utf-8').replace('{{ID}}', sid)
    body = re.sub(r'\{\{image:([^}]*)\}\}', lambda m: images[m.group(1)]['src'], body)
    body, modules = _scripts_out(UP.sub('/', body), sc, Path(video))
    data = json.dumps({'id': sid, 'W': canvas['width'], 'H': canvas['height'], 'fps': canvas['fps'], 'duration': seg['slide_duration'],
                       'phrases': ph, 'cues': cues, 'images': images, 'modules': modules}, ensure_ascii=False).replace('<', '\\u003c')
    var = ''.join(f'--p{i}:{p["start"]}s;' for i, p in enumerate(ph)) + ''.join(f'--cue-{k}:{v}s;' for k, v in cues.items())
    return (f'<section class="slide cav-free" id="{sid}" data-composition-id="{sid}" data-no-timeline\n'
            f'         data-start="{{{{START}}}}" data-duration="{{{{DUR}}}}" data-scene-type="free"\n'
            f'         style="--scene-start:{{{{START}}}}s;--scene-dur:{{{{DUR}}}}s;{var}">\n'
            f'<script type="application/json" class="cav-data">{data}</script>\n{body}\n</section>\n')


def css(canvas):
    return (f'\n/* 自由に描く場面の土台 */\nhtml, body, #stage {{ width: {canvas["width"]}px; height: {canvas["height"]}px; }}\n.cav-free {{ position: absolute; inset: 0; width: {canvas["width"]}px; height: {canvas["height"]}px; overflow: hidden; }}\n'
            '.cav-free > canvas { position: absolute; inset: 0; }\n')
