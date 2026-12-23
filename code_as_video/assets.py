"""動画に取り込む画像（ロゴ、人物の写真、資料の画面、製品の写真など）を扱う。どのスタイルでも共通。

図で描けるもの（しくみ、量、流れ）は描く。実在するもの（会社、製品、人、論文、画面）は、本物の画像を入れると
「何の話か」が一目で伝わり、動画が厚くなる。その画像を、動画ごとの一覧 assets.json に名前を付けて書き、
台本からは名前で呼ぶ。

    videos/<slug>/assets.json   … 一覧（Git に入れる。何を、どこから、どの条件で使うか）
    videos/<slug>/assets/       … 画像そのもの（Git に入れない）

assets.json の形:

    {"example-ai": {"file": "assets/example-ai.png", "kind": "logo", "what": "Example AI 社のロゴ（横組み、黒）",
                "source": "https://example.com/brand", "credit": "Example AI", "license": "商標。形と色を変えずに使う"}}

台本の側では、部品に "asset": "example-ai" と書く（札の中の小さな画像は "img": "example-ai"）。
画像の道具（Pillow など）は使わず、ファイルの頭から大きさと透明の有無だけを読む。
"""
import copy
import json
import re
import struct
from pathlib import Path

from . import free

KINDS = {
    'logo': '会社・製品・サービスのロゴ',
    'person': '人物の写真や切り抜き',
    'screen': 'アプリやサイトの画面',
    'document': '論文・記事・資料の紙面',
    'photo': '物や場所の写真',
    'icon': '自作の小さな絵',
    'sound': '音楽や効果音',
    'font': '書体',
    'code': '絵を描くライブラリ',
    'data': '図のもとになるデータ',
    'video': '動画の素材',
}
PICTURES = {'logo', 'person', 'screen', 'document', 'photo', 'icon'}   # 台本から画像として呼べるもの
NEEDS_SOURCE = set(KINDS) - {'icon'}   # 自作の icon 以外は、出所と条件を書く
REF_KEYS = ('asset', 'img', 'src')
EXT = ('.png', '.jpg', '.jpeg', '.svg', '.webp')
NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}')   # 一覧の名前
SAFE = re.compile(r'assets/(?:[A-Za-z0-9][A-Za-z0-9._-]{0,127}/){0,4}[A-Za-z0-9][A-Za-z0-9._-]{0,127}')   # HTML に入る道筋


def read_json(path):
    """人が書いた JSON を読む。読めなければ、どのファイルのどこかを言う。"""
    path = Path(path)
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except UnicodeDecodeError:
        raise ValueError(f'{path.name}: 文字コードを UTF-8 にする') from None
    except json.JSONDecodeError as e:
        raise ValueError(f'{path.name}: JSON として読めない（{e}）') from None


def load(proj):
    p = Path(proj) / 'assets.json'
    return read_json(p) if p.exists() else {}


# ---- ファイルの大きさと透明 ---------------------------------------------------------------

def info(path):
    """(幅, 高さ, 透明があるか) を返す。読めなければ None。SVG は viewBox か width/height から。"""
    path = Path(path)
    try:
        head = path.read_bytes()[:256 * 1024]
    except OSError:
        return None
    if head[:8] == b'\x89PNG\r\n\x1a\n':
        w, h = struct.unpack('>II', head[16:24])
        alpha = head[25] in (4, 6) or b'tRNS' in head
        return w, h, alpha
    if head[:2] == b'\xff\xd8':
        i = 2
        while i + 9 < len(head):
            if head[i] != 0xFF:
                i += 1
                continue
            m = head[i + 1]
            if m in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                h, w = struct.unpack('>HH', head[i + 5:i + 9])
                return w, h, False
            i += 2 + struct.unpack('>H', head[i + 2:i + 4])[0]
        return None
    if head[:4] == b'RIFF' and head[8:12] == b'WEBP':
        if head[12:16] == b'VP8X':
            w = 1 + int.from_bytes(head[24:27], 'little')
            h = 1 + int.from_bytes(head[27:30], 'little')
            return w, h, bool(head[20] & 0x10)
        if head[12:16] == b'VP8L':
            b = int.from_bytes(head[21:25], 'little')
            return (b & 0x3FFF) + 1, ((b >> 14) & 0x3FFF) + 1, True
        if head[12:16] == b'VP8 ':
            w, h = struct.unpack('<HH', head[26:30])
            return w & 0x3FFF, h & 0x3FFF, False
        return None
    text = head.decode('utf-8', 'ignore')
    if '<svg' in text:
        vb = re.search(r'viewBox="\s*[-\d.]+[\s,]+[-\d.]+[\s,]+([\d.]+)[\s,]+([\d.]+)', text)
        if vb:
            return float(vb.group(1)), float(vb.group(2)), None   # ベクター（透明かどうかは問わない）
        w, h = re.search(r'<svg[^>]*\swidth="([\d.]+)', text), re.search(r'<svg[^>]*\sheight="([\d.]+)', text)
        if w and h:
            return float(w.group(1)), float(h.group(1)), None
        return None
    return None


# ---- 台本の中の参照 -----------------------------------------------------------------------

def is_path(v):
    return '/' in v or v.lower().endswith(EXT)


def refs(quote):
    """台本が使う画像の [(場面の id, 値)]。値は一覧の名前か、動画のフォルダからの道筋。"""
    out = []

    def walk(v, sid):
        if isinstance(v, dict):
            for k, x in v.items():
                if k in REF_KEYS and isinstance(x, str) and x:
                    out.append((sid, x))
                else:
                    walk(x, sid)
        elif isinstance(v, list):
            for x in v:
                walk(x, sid)
    walk({k: v for k, v in quote.items() if k != 'scenes'}, '(全体)')
    for sc in quote.get('scenes', []):
        walk(sc, sc.get('id', '?'))
    return out


def file_of(v, manifest):
    """名前か道筋から、動画のフォルダの中の道筋。"""
    if v in manifest:
        return manifest[v]['file']
    return v


def problems(quote, proj, manifest=None):
    """(誤り, 注意) を返す。誤りは、一覧に無い名前と、出所の書いていない実在のものの画像。注意は、まだ置いていない画像など。"""
    manifest = load(proj) if manifest is None else manifest
    errs, warns = [], []
    if not isinstance(manifest, dict):
        return ['assets.json の一番上は { "名前": { … } } にする'], []
    for name, a in manifest.items():
        if not NAME.fullmatch(name):
            errs.append(f'assets.json の「{name}」: 名前は英数字と - _ だけ（先頭は英数字、64字まで）')
        if not isinstance(a, dict) or not isinstance(a.get('file'), str) or not a['file']:
            errs.append(f'assets.json の {name}: file が要る')
            continue
        for k in ('kind', 'what', 'source', 'credit', 'license'):
            if k in a and not isinstance(a[k], str):
                errs.append(f'assets.json の {name}: {k} は字にする')
        if a.get('kind') not in KINDS:
            errs.append(f'assets.json の {name}: kind は {" / ".join(KINDS)} のどれか')
        if a.get('kind') in NEEDS_SOURCE and not (a.get('source') and a.get('license')):
            errs.append(f'assets.json の {name}: 自作でない素材には source（どこから）と license（使ってよい条件）が要る')
        if not a['file'].startswith('assets/'):
            errs.append(f'assets.json の {name}: 素材は assets/ の下に置く（Git に入れないため）')
        elif not SAFE.fullmatch(a['file'].rstrip('/')) or '..' in a['file'].split('/'):
            errs.append(f'assets.json の {name}: file は assets/ の下の、英数字と . - _ だけの名前にする')
    used, unknown = free.used_assets(quote, proj, {n: a for n, a in manifest.items() if isinstance(a, dict) and isinstance(a.get('file'), str)})
    for where, f in unknown:
        errs.append(f'{where}: {f} が assets.json に無い（自作でも、kind と何かを書く）')
    for name in sorted(used):
        if not (Path(proj) / manifest[name]['file']).exists():
            errs.append(f'assets.json の {name}: {manifest[name]["file"]} がまだ無い（場面のファイルか sound.py が使う）')
    for sid, v in refs(quote):
        if v not in manifest and not is_path(v):
            # 名前に見えない値（日本語や https: など）も黙って通さない。書き出しの時に外から読みにいくため
            errs.append(f'{sid}: 画像の名前「{v}」が assets.json に無い')
            continue
        if v not in manifest and (not SAFE.fullmatch(v) or '..' in v.split('/')):
            errs.append(f'{sid}: 画像の道筋「{v}」は assets/ の下の、英数字と . - _ だけの名前にする')
            continue
        used.add(v)
        f = Path(proj) / file_of(v, manifest)
        if not f.is_file():
            what = manifest.get(v, {}).get('what', '')
            warns.append(f'{sid}: 画像「{v}」（{file_of(v, manifest)}）がまだ無い' + (f'。用意するもの: {what}' if what else ''))
        elif manifest.get(v, {}).get('kind', 'icon') not in PICTURES:
            errs.append(f'{sid}: 「{v}」は画像ではない（kind が {manifest[v]["kind"]}）')
        elif info(f) is None:
            errs.append(f'{sid}: 「{v}」は読めない画像（PNG / JPG / SVG / WebP にする）')
    for name in manifest:
        if name not in used:
            warns.append(f'assets.json の {name} は、使っている所が見つからない（出典の一覧には入れる。使わないなら消す）' if any(map(free.is_free, quote['scenes']))
                         else f'assets.json の {name} は、どの場面でも使っていない')
    return errs, warns


def missing(quote, proj, manifest=None):
    """台本が使う画像のうち、ファイルが無いものの名前（か道筋）。"""
    manifest = load(proj) if manifest is None else manifest
    return sorted({v for _, v in refs(quote) if (v in manifest or is_path(v)) and not (Path(proj) / file_of(v, manifest)).is_file()})


# ---- 組むときの置き換え -------------------------------------------------------------------

def placeholder(name, what=''):
    """まだ無い画像の代わりに置く、点線の枠（下書きのときだけ）。"""
    label = (what or name).replace('&', '&amp;').replace('<', '&lt;')[:28]
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 300">'
            '<rect x="6" y="6" width="388" height="288" rx="18" fill="#eceae3" stroke="#9a978e" stroke-width="6" stroke-dasharray="22 14"/>'
            '<path d="M150 190 l40-50 30 34 22-22 40 38z" fill="#c9c6bd"/><circle cx="252" cy="112" r="16" fill="#c9c6bd"/>'
            f'<text x="200" y="250" font-size="26" text-anchor="middle" fill="#6d6a62" font-family="sans-serif">{label}</text></svg>')


def resolve(quote, proj, manifest=None, draft=False, out_dir=None):
    """台本の写しを返す。名前を道筋に置き換え、画像の縦横比を _aspect に入れる。
    draft なら、無い画像を点線の枠（out_dir/assets/_missing/<名前>.svg）に置き換える。"""
    manifest = load(proj) if manifest is None else manifest
    q = copy.deepcopy(quote)
    made = {}

    def target(v):
        f = file_of(v, manifest)
        if (Path(proj) / f).is_file() or not draft or out_dir is None:
            return f, Path(proj) / f
        safe = re.sub(r'[^A-Za-z0-9_-]', '_', v)
        rel = f'assets/_missing/{safe}.svg'
        if v not in made:
            p = Path(out_dir) / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(placeholder(v, manifest.get(v, {}).get('what', '')), encoding='utf-8')
            made[v] = p
        return rel, made[v]

    def walk(v):
        if isinstance(v, dict):
            done = False
            for k in REF_KEYS:
                x = v.get(k)
                if k == 'src' and done:   # asset から入れた src は、もう道筋
                    continue
                if isinstance(x, str) and x and (x in manifest or is_path(x)):
                    done = done or k == 'asset'
                    rel, path = target(x)
                    v['src' if k == 'asset' else k] = rel
                    if k == 'asset':
                        del v['asset']
                    i = info(path)
                    if i and i[1]:
                        v.setdefault('_aspect', round(i[0] / i[1], 4))
                        v.setdefault('_alpha', i[2])
                    if k == 'asset' and x in manifest:
                        v.setdefault('_kind', manifest[x].get('kind'))
            for x in list(v.values()):
                walk(x)
        elif isinstance(v, list):
            for x in v:
                walk(x)
    walk(q)
    if isinstance(q.get('person', {}).get('portrait'), dict):
        p = q['person']['portrait']   # 引用の場面の肖像は、assets/ からの名前（file）で書く
        if p.get('src'):
            p['file'] = p['src'][len('assets/'):] if p['src'].startswith('assets/') else p['src']
    return q


# ---- 一覧と候補 ---------------------------------------------------------------------------

SHOWN = ('label', 'text', 'caption', 'name', 'headline', 'sub')
LATIN = re.compile(r'[A-Za-z][A-Za-z0-9.+\-]{1,}(?:\s[A-Z][A-Za-z0-9.+\-]+)*')


def candidates(quote, manifest=None):
    """本物の画像を入れると伝わりやすそうな所の [(場面, 語)]。画面に出る英字の固有名（会社・製品の名前に多い）で、
    同じ部品に画像が付いていないもの。機械の当たりは粗いので、決めるのは台本を書く人。"""
    manifest = manifest or {}
    known = {k.lower() for k in manifest} | {str(a.get('credit', '')).lower() for a in manifest.values() if isinstance(a, dict)}
    out = []

    def walk(v, sid):
        if isinstance(v, dict):
            has = any(v.get(k) for k in REF_KEYS)
            for k in SHOWN:
                if isinstance(v.get(k), str) and not has:
                    for w in LATIN.findall(v[k]):
                        if w.lower() not in known and not (w.isupper() and len(w) <= 4):   # DNS、HTTP などの略語は除く
                            out.append((sid, w))
            for x in v.values():
                walk(x, sid)
        elif isinstance(v, list):
            for x in v:
                walk(x, sid)
    for sc in quote.get('scenes', []):
        walk(sc, sc.get('id', '?'))
    if quote.get('person') and not quote['person'].get('portrait'):
        out.append(('(全体)', f'{quote["person"].get("name", "人物")} の肖像'))
    seen, uniq = set(), []
    for sid, w in out:
        if (sid, w) not in seen:
            seen.add((sid, w))
            uniq.append((sid, w))
    return uniq


def table(quote, proj, manifest=None):
    """script.md と assets 命令が出す、使う画像の表（Markdown の行）。"""
    manifest = load(proj) if manifest is None else manifest
    where = {}
    for sid, v in refs(quote):
        where.setdefault(v, []).append(sid)
    if not where:
        return []
    rows = ['| 名前 | 種類 | 何の画像か | 使う場面 | 出所 | 条件 | 用意 |', '|---|---|---|---|---|---|---|']
    for v, sids in where.items():
        a = manifest.get(v, {})
        f = Path(proj) / file_of(v, manifest)
        i = info(f) if f.is_file() else None
        ready = f'あり（{i[0]:.0f}×{i[1]:.0f}{"、透明あり" if i[2] else "、ベクター" if i[2] is None else ""}）' if i else ('読めない' if f.is_file() else 'まだ無い')
        rows.append(f'| {v} | {KINDS.get(a.get("kind"), "-")} | {a.get("what", "-")} | {"、".join(dict.fromkeys(sids))} | '
                    f'{a.get("source", "-")} | {a.get("license", "-")} | {ready} |')
    return rows


def credits(quote, proj, manifest=None):
    """概要欄などに貼る、画像の出典の一覧（Markdown）。"""
    manifest = load(proj) if manifest is None else manifest
    used = dict.fromkeys(v for _, v in refs(quote) if v in manifest)
    used |= dict.fromkeys(sorted(manifest if any(map(free.is_free, quote['scenes'])) else free.used_assets(quote, proj, manifest)[0]))
    lines = [f'# 素材の出典 — {quote.get("title", "")}', '']
    for v in used:
        a = manifest[v]
        if a.get('kind') in NEEDS_SOURCE:
            lines.append(f'- {a.get("what", v)}: {a.get("credit", "")} {a.get("source", "")}'.rstrip() + (f'（{a["license"]}）' if a.get('license') else ''))
    if len(lines) == 2:
        lines.append('- 他から持ってきた素材は使っていない')
    return '\n'.join(lines) + '\n'


def report(quote, proj, manifest=None):
    """assets 命令の表示（文の並び）と、誤りがあるか。"""
    manifest = load(proj) if manifest is None else manifest
    errs, warns = problems(quote, proj, manifest)
    out = table(quote, proj, manifest) or ['使う画像はまだ無い。']
    cand = candidates(quote, manifest)
    if cand:
        out += ['', '本物の画像を入れると伝わりやすそうな所（会社・製品・人・論文・画面。決めるのは書く人）:']
        out += [f'  {sid}: {w}' for sid, w in cand]
    return out, errs, warns
