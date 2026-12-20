"""札ならべ図解（fuda）— 2つ目のスタイル。生成りの罫線紙の上で、白い札を並べ、状態を変えながら組み替える。

場面は「盤」1枚。盤の上の部品（items）は、出る時刻 at・消える時刻 out・状態の切り替え states を持つ。
時刻はどれも [句の番号, "その句の中の語", ずらす秒]。秒数を手で書く所はない。
部品：row（札の列）、box（黒い処理の箱）、panel（候補と点数）、fly（候補が文へ飛ぶ）、arcs（文脈の弧）、
      arrow、word（概念の語）、pill（問い）、big / lead（題）、mini（まとめの札）、num（数の札）。
"""
import json
from pathlib import Path

from code_as_video import relations, routes
from code_as_video.tables import Table, project as layout_table
from styles import highlights, table
from code_as_video.cues import seconds

HERE = Path(__file__).resolve().parent
TOKENS = json.loads((HERE / 'tokens.json').read_text(encoding='utf-8'))
TOKENS['table'] = table.dimensions()
CSS = HERE / 'fuda.css'
EXAMPLES = {'explainer': 'kana-kanji-henkan', 'assets': 'asset-demo'}   # new --like で写す見本
EXAMPLE_ASSETS = {
    'explainer': ('dict-icon.svg',),
    'assets': ('alpha-logo.svg', 'beta-logo.svg', 'gamma-logo.svg', 'researcher.svg', 'lab-photo.svg', 'paper-page.svg'),
}
C, K, M = TOKENS['color'], TOKENS['card'], TOKENS['motion']
W, H = TOKENS['canvas']['width'], TOKENS['canvas']['height']


def T(x):
    return f'calc(var(--scene-start) + {max(x, 0):.2f}s)'


def esc(s):
    return str(s).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('"', '&quot;').replace("'", '&#39;')


def tw(text, size):
    return sum(size if ord(c) > 0x2e7f else size * 0.62 for c in str(text))


class Board:
    def __init__(self, sid, ph, dur):
        self.sid, self.ph, self.dur = sid, ph, dur
        self.rects, self.html, self.svg = {}, [], []
        self.outs, self.extra = {}, {}      # fly が決める：札が消える時刻、候補に付く状態
        self.css = []

    def at(self, spec, default=None):
        return seconds(spec, self.ph, default)

    def put(self, x, y, w, h, inner, t=None, out=None, anim='fd-pop', extra='', slide=None):
        """外側（場所と消える時刻）と内側（出方）に分けて置く。slide は外側の動き（列のそろえ直し）。"""
        o = f' out" style="left:{x:.0f}px;top:{y:.0f}px;width:{w:.0f}px;height:{h:.0f}px;--o:{T(out)}' if out is not None else \
            f'" style="left:{x:.0f}px;top:{y:.0f}px;width:{w:.0f}px;height:{h:.0f}px'
        if slide:
            o = f'" style="left:{x:.0f}px;top:{y:.0f}px;width:{w:.0f}px;height:{h:.0f}px;{slide}'
        a = f'class="{anim}" style="width:100%;height:100%;position:relative;animation-delay:{T(t)};{extra}"' if t is not None else \
            f'style="width:100%;height:100%;position:relative;{extra}"'
        self.html.append(f'<div class="fd-x{o}"><div {a}>{inner}</div></div>')


def icon(src, size):
    return f'<img class="fd-ico" src="{esc(src)}" alt="" style="height:{size * .82:.0f}px">' if src else ''


def card_html(text, size, states=(), cls='', sub=None, img=None):
    def d0(d):   # 0 秒の状態は、場面の頭からその色（切り替えの瞬きを出さない）
        return 'calc(var(--scene-start) - 1s)' if not d else T(d)
    st = ''.join(f'<span class="st {esc(s)}" style="--d:{d0(d)}{f";--e:{T(e)}" if e is not None else ""}">{esc(text)}</span>' for s, d, e in states)
    sb = f'<span class="fd-sub">{esc(sub)}</span>' if sub is not None else ''
    if img:   # 画像つきの札：色の切り替えでも画像は残す
        st = st.replace(f'>{esc(text)}</span>', f'>{icon(img, size)}{esc(text)}</span>')
    return f'<div class="fd-card {cls}" style="font-size:{size}px">{icon(img, size)}{esc(text)}{st}</div>{sb}'


# ---- 配置（先に全部の場所を決める。fly や arcs が、ほかの部品の場所を使うため） ----

def layout(b, items):
    for it in items:
        ty = it['type']
        if ty == 'row':
            size = it.get('size', K['size'])
            h = round(size * K['height'] / K['size'])
            ws = [max(tw(c['text'], size) + 2 * K['pad_x'] * size / K['size'] + (size * .82 * c.get('img_w', 1) + size * .35 if c.get('img') else 0), h * .8) for c in it['cards']]
            x = it.get('cx', W / 2) - (sum(ws) + K['gap'] * (len(ws) - 1)) / 2
            for c, w in zip(it['cards'], ws):
                b.rects[f"{it['id']}.{c['id']}"] = (x, it['y'], w, h)
                x += w + K['gap']
        elif ty == 'panel':
            size, rh = it.get('size', 56), it.get('row_h', 112)
            for i, c in enumerate(it['cands']):
                h = round(size * 1.6)
                b.rects[f"{it['id']}.{c['id']}"] = (it['x'] + 44, it['y'] + 44 + i * rh, tw(c['text'], size) + 52 + (size * 1.02 * c.get('img_w', 1) if c.get('img') else 0), h)
            b.rects[it['id']] = (it['x'], it['y'], it['w'], it['h'])
        elif ty == 'image' and it.get('id'):
            b.rects[it['id']] = (it['x'], it['y'], it['w'], it.get('h', it['w']))
        elif ty == 'logo':
            b.rects[it['id']] = (it['x'], it['y'], it['w'], it['h'])
        elif 'id' in it and all(k in it for k in 'xywh'):
            b.rects[it['id']] = (it['x'], it['y'], it['w'], it['h'])
    for it in items:
        if it['type'] == 'fly':
            t = b.at(it['at'])
            b.outs[it['to']] = t + M['fly'] * .9
            b.extra.setdefault(it['from'], []).append(('pale', t + .1, None))


# ---- 部品 ----

def row(b, it):
    """札の列。札が増えたり抜けたりするたびに、出ている札だけで中央にそろえ直す（0.12 秒で滑る）。"""
    size = it.get('size', K['size'])
    row_out = b.at(it.get('out'))
    keys = [f"{it['id']}.{c['id']}" for c in it['cards']]
    ws = {k: b.rects[k][2] for k in keys}
    h = b.rects[keys[0]][3]
    span = {}
    for c, k in zip(it['cards'], keys):
        a = b.at(c.get('at', it.get('at')))
        o = b.outs.get(k, b.at(c.get('out'), row_out))
        span[k] = (a if a is not None else -1, o)
    events = sorted({t for k, (a, o) in span.items() for t in (a, None if k in b.outs else o) if t is not None and t >= 0})
    cx = it.get('cx', W / 2)
    def lay(t):   # 飛んできた札に入れ替わる札（b.outs）は、場所を空けたままにする
        live = [k for k in keys if span[k][0] <= t and (k in b.outs or span[k][1] is None or span[k][1] > t)]
        total = sum(ws[k] for k in live) + K['gap'] * max(len(live) - 1, 0)
        x, pos = cx - total / 2, {}
        for k in live:
            pos[k] = x; x += ws[k] + K['gap']
        return pos
    layouts = [(-1, lay(-1))] + [(t, lay(t)) for t in events]
    b.row_layouts = (layouts, ws, span, h)
    dur = max(b.dur, .1)
    for c, k in zip(it['cards'], keys):
        x0, y, w, hh = b.rects[k]
        xs = [(t, L.get(k)) for t, L in layouts]
        known = [x for _, x in xs if x is not None]
        first = known[0] if known else x0
        b.rects[k] = (layouts[-1][1].get(k, first), y, w, hh)   # 矢印や飛ぶ札が使う、最後の場所
        frames, last = [f'0%{{left:{first:.1f}px}}'], first
        for t, x in xs[1:]:
            if x is None or abs(x - last) < .5:
                continue
            frames.append(f'{max(t, 0) / dur * 100:.3f}%{{left:{last:.1f}px}}')
            frames.append(f'{min((t + .12) / dur * 100, 100):.3f}%{{left:{x:.1f}px}}')
            last = x
        name = f"rw_{b.sid}_{it['id']}_{c['id']}".replace('.', '_')
        b.css.append(f'@keyframes {name}{{{"".join(frames)}100%{{left:{last:.1f}px}}}}')
        states = [(st['state'], b.at(st['at'], 0), b.at(st.get('until'))) for st in it.get('states', []) if st['card'] == c['id']]
        a, o = span[k]
        b.put(first, y, w, hh, card_html(c['text'], size, states, sub=c.get('sub'), img=c.get('img')), a if a >= 0 else None, o,
              slide=f'animation-name:{name}{",fd-out" if o is not None else ""};animation-duration:{dur:.2f}s{",.25s" if o is not None else ""};'
                    f'animation-delay:var(--scene-start){","+T(o) if o is not None else ""};animation-timing-function:linear;animation-fill-mode:both{",forwards" if o is not None else ""}')


def box(b, it):
    inner = f'<div class="fd-box" style="font-size:{it.get("size", 64)}px">{esc(it["label"])}' + \
            (f'<small>{esc(it["small"])}</small>' if it.get('small') else '') + '</div>'
    b.put(it['x'], it['y'], it['w'], it['h'], inner, b.at(it.get('at')), b.at(it.get('out')))


def panel(b, it):
    t0, out = b.at(it.get('at')), b.at(it.get('out'))
    size = it.get('size', 56)
    b.put(it['x'], it['y'], it['w'], it['h'], '<div class="fd-panel"></div>', t0, out)
    widest = max(b.rects[f"{it['id']}.{c['id']}"][2] for c in it['cands'])
    bar_x = it.get('bar_x', max(330, 44 + widest + 40))   # 札が広いときは、バーを右へずらす
    bx = it['x'] + bar_x
    bw = it['w'] - bar_x - 210
    win = it.get('win')
    for c in it['cands']:
        key = f"{it['id']}.{c['id']}"
        x, y, w, h = b.rects[key]
        t = b.at(c.get('at'), (t0 + it.get('stagger', .08) * it['cands'].index(c)) if t0 is not None else None)
        states = list(b.extra.get(key, []))
        is_win = bool(win and win['cand'] == c['id'])
        if is_win:
            states.insert(0, ('accent', b.at(win['at']), None))
        b.put(x, y, w, h, card_html(c['text'], size, states, img=c.get('img')), t, out)
        if not it.get('bars', True):
            continue
        bt = b.at(it['bar_at']) if it.get('bar_at') else (t + .15 if t is not None else 0)
        L = max(bw * c['pct'] / 100, 14)
        by = y + h / 2 - 15
        o = f';animation-name:fd-grow,fd-out;animation-duration:.8s,.25s;animation-delay:{T(bt)},{T(out)};animation-fill-mode:both,forwards' if out is not None else f';animation-delay:{T(bt)}'
        b.html.append(f'<div class="fd-bar" style="left:{bx:.0f}px;top:{by:.0f}px;width:{L:.0f}px{o}"></div>')
        if is_win:
            ow = f';animation-name:fd-fade,fd-out;animation-duration:.2s,.25s;animation-delay:{T(b.at(win["at"]))},{T(out)};animation-fill-mode:both,forwards' if out is not None else f';animation-delay:{T(b.at(win["at"]))}'
            b.html.append(f'<div class="fd-bar win" style="left:{bx:.0f}px;top:{by:.0f}px;width:{L:.0f}px{ow}"></div>')
        num = f'<span class="fd-count" style="--to:{c["pct"]};animation-delay:{T(bt)}"></span>%'
        if is_win:   # 勝った候補の数は、同じ時刻に藍へ
            num += f'<span class="fd-in" style="position:absolute;left:0;top:0;background:#fff;color:{C["accent"]};animation-delay:{T(b.at(win["at"]))}">{c["pct"]}%</span>'
        b.put(bx + L + 22, by - 9, 200, 48, f'<div class="fd-num" style="font-size:46px;left:0;top:0">{num}</div>', bt, out, anim='fd-in')
    if it.get('note') and it.get('bars', True):
        b.put(it['x'] + it['w'] - tw(it['note'], 30) - 40, it['y'] + it['h'] - 58, 10, 10, f'<div class="fd-note" style="left:0;top:0">{esc(it["note"])}</div>', (b.at(it['bar_at']) if it.get('bar_at') else t0 + .3 if t0 is not None else None) if it.get('bars', True) else None, out, anim='fd-in')


def fly(b, it):
    fx, fy, fw, fh = b.rects[it['from']]
    x, y, w, h = b.rects[it['to']]
    t = b.at(it['at'])
    size = it.get('size', K['size'])
    dx, dy, s = (fx + fw / 2) - (x + w / 2), (fy + fh / 2) - (y + h / 2), fh / h
    b.put(x, y, w, h, card_html(it['text'], size, cls='accent'), t, b.at(it.get('out')), anim='fd-fly', extra=f'--dx:{dx:.0f}px;--dy:{dy:.0f}px;--s:{s:.2f};')
    b.rects[it['to'] + '*'] = (x, y, w, h)


def arcs(b, it):
    fx, fy, fw, fh = b.rects[it['from']]
    x1 = fx + fw / 2
    out = b.at(it.get('out'))
    for a in it['to']:
        tx, ty, tw_, th = b.rects[a['card']]
        x2 = tx + tw_ / 2
        r = abs(x2 - x1) / 2
        ry = min(r * .95, it.get('max_h', 190)) * a.get('lift', 1)
        y = fy - 10
        col = C['accent'] if a.get('accent') else '#8b9094'
        t = b.at(a['at'])
        o = f'animation-name:fd-draw,fd-out;animation-duration:{M["draw"]}s,.25s;animation-delay:{T(t)},{T(out)};animation-fill-mode:both,forwards' if out is not None else f'animation-delay:{T(t)}'
        b.svg.append(f'<path d="M {x1:.0f} {y:.0f} A {r:.0f} {ry:.0f} 0 0 {0 if x2 < x1 else 1} {x2:.0f} {y:.0f}" fill="none" stroke="{col}" stroke-width="{a.get("w", 3)}" '
                     f'stroke-linecap="round" pathLength="1" class="fd-draw" style="{o}"/>')


def _rounded_path(points):
    """短い区間では半径を抑え、最後の直線を矢じりの向きに残す。"""
    parts = [f'M {points[0][0]:.0f} {points[0][1]:.0f}']
    for prev, (x, y), nxt in zip(points, points[1:], points[2:]):
        def cut(p):
            dx, dy = p[0] - x, p[1] - y
            scale = min(.35, K['radius'] / (abs(dx) + abs(dy)))
            return f'{x + dx * scale:.0f} {y + dy * scale:.0f}'
        parts.append(f'L {cut(prev)} Q {x:.0f} {y:.0f} {cut(nxt)}')
    parts.append(f'L {points[-1][0]:.0f} {points[-1][1]:.0f}')
    return ' '.join(parts)


def arrow(b, it):
    (x1, y1), (x2, y2) = it['from'], it['to']
    bend = it.get('bend', 0)
    mx, my = (x1 + x2) / 2, (y1 + y2) / 2
    L = max(((x2 - x1) ** 2 + (y2 - y1) ** 2) ** .5, 1)
    nx, ny = -(y2 - y1) / L, (x2 - x1) / L
    cx, cy = mx + nx * bend, my + ny * bend
    if it.get('via'):
        path = _rounded_path([it['from'], *it['via'], it['to']])
        cx, cy = it['via'][-1]
    else:
        path = f'M {x1:.0f} {y1:.0f} Q {cx:.0f} {cy:.0f} {x2:.0f} {y2:.0f}'
    ux, uy = x2 - cx, y2 - cy
    u = max((ux ** 2 + uy ** 2) ** .5, 1)
    ux, uy = ux / u, uy / u
    hl = 26
    h1 = (x2 - ux * hl - uy * hl * .6, y2 - uy * hl + ux * hl * .6)
    h2 = (x2 - ux * hl + uy * hl * .6, y2 - uy * hl - ux * hl * .6)
    col = C['accent'] if it.get('accent') else C['ink']
    t, out = b.at(it['at']) or 0, b.at(it.get('out'))

    def st(d, dur):
        return (f'--pdur:{dur}s;animation-name:fd-draw,fd-out;animation-duration:{dur}s,.25s;animation-delay:{T(d)},{T(out)};animation-fill-mode:both,forwards'
                if out is not None else f'--pdur:{dur}s;animation-delay:{T(d)}')
    b.svg.append(f'<path d="{path}" fill="none" stroke="{col}" stroke-width="5" stroke-linecap="round" pathLength="1" class="fd-draw" style="{st(t, .45)}"/>'
                 f'<path d="M {h1[0]:.0f} {h1[1]:.0f} L {x2:.0f} {y2:.0f} L {h2[0]:.0f} {h2[1]:.0f}" fill="none" stroke="{col}" stroke-width="5" stroke-linecap="round" stroke-linejoin="round" pathLength="1" class="fd-draw" style="{st(t + .4, .15)}"/>')


def image(b, it):
    """本物の画像（ロゴ、人の写真、画面、紙面）を置く。asset に assets.json の名前を書く。
    shape: sticker（白いフチと影。切り抜きの PNG はその形に沿う）/ circle（丸く切る）/ plain / frame（白い台紙。拡大と囲みが使える）。
    w を決めれば、高さは画像の縦横比から決まる（h で決めてもよい）。tilt で傾ける。enter: pop / rise / in。caption で下に字。
    zoom: {"at": 時刻, "to": [横 0〜1, 縦 0〜1, 倍率], "dur": 秒} で、その点へ寄る（画面や紙面の一部を見せる）。
    marks: [{"at": 時刻, "box": [x, y, w, h]（画像の中の 0〜1）}] で、その所を囲む。"""
    shape, tilt = it.get('shape', 'sticker'), it.get('tilt', 0)
    if it.get('zoom') or it.get('marks'):
        shape = 'frame'
    w = it['w']
    h = it.get('h') or (w if shape == 'circle' else round(w / (it.get('_aspect') or 1)))
    if shape == 'frame':
        z = it.get('zoom') or {}
        zt = b.at(z.get('at')) if z else None
        fx, fy, zs = (z.get('to') or [0.5, 0.5, 1])
        zoom = (f'animation:fd-zoom {z.get("dur", 1.6):.2f}s cubic-bezier(.3,0,.2,1) forwards;animation-delay:{T(zt)};--zs:{zs};'
                if zt is not None else '')
        marks = ''.join(
            f'<div class="fd-mark" style="left:{m["box"][0] * 100:.1f}%;top:{m["box"][1] * 100:.1f}%;width:{m["box"][2] * 100:.1f}%;height:{m["box"][3] * 100:.1f}%;'
            f'animation-delay:{T(b.at(m["at"]))}"></div>' for m in it.get('marks', []))
        img = (f'<div class="fd-frame"><div class="fd-frame-in"><div style="position:absolute;inset:0;transform-origin:{fx * 100:.1f}% {fy * 100:.1f}%;{zoom}">'
               f'<img src="{esc(it.get("src", ""))}" alt="" style="display:block;width:100%;height:100%;object-fit:cover">{marks}</div></div></div>')
    else:
        fit = 'cover' if shape == 'circle' else 'contain'
        img = f'<img class="fd-img {shape}" src="{esc(it.get("src", ""))}" alt="" style="width:100%;height:100%;object-fit:{fit}">'
    cap = (f'<div class="fd-cap" style="font-size:{it.get("caption_size", 40)}px">{esc(it["caption"])}</div>' if it.get('caption') else '')
    inner = f'<div style="width:100%;height:100%;transform:rotate({tilt}deg)">{img}{cap}</div>'
    anim = {'pop': 'fd-pop', 'rise': 'fd-rise', 'in': 'fd-in'}[it.get('enter', 'pop')]
    b.put(it['x'], it['y'], w, h, inner, b.at(it.get('at')), b.at(it.get('out')), anim=anim)
    if it.get('id'):
        b.rects[it['id']] = (it['x'], it['y'], w, h)


def logo(b, it):
    """黒い箱の中の白い札に、画像（ロゴ）と名前。画像は動画のフォルダの assets/ に置き、リポジトリには入れない。"""
    img = f'<img src="{esc(it["src"])}" alt="" style="height:{it.get("img_h", 96)}px;width:auto;flex:none">' if it.get('src') else ''
    name = f'<span style="font-family:var(--gothic);font-size:{it.get("size", 60)}px;color:var(--ink);white-space:nowrap">{esc(it.get("label", ""))}</span>' if it.get('label') else ''
    inner = (f'<div class="fd-box"><div style="position:absolute;inset:{it.get("inset", 52)}px {it.get("inset", 52) - 8}px;border-radius:18px;background:#fff;'
             f'display:flex;align-items:center;justify-content:center;gap:22px">{img}{name}</div></div>')
    b.put(it['x'], it['y'], it['w'], it['h'], inner, b.at(it.get('at')), b.at(it.get('out')))


def word(b, it):
    size = it.get('size', 120)
    w = tw(it['text'], size)
    x = it['x'] - w if it.get('anchor', 'right') == 'right' else it['x'] - w / 2 if it.get('anchor') == 'center' else it['x']
    b.put(x, it['y'], w, size, f'<div class="fd-word" style="font-size:{size}px">{esc(it["text"])}</div>', b.at(it['at']), b.at(it.get('out')), anim='fd-rise', extra='--sk:-9deg;')


def pill(b, it):
    size = it.get('size', 52)
    w, h = tw(it['text'], size) + 80, size * 1.9
    t, out = b.at(it['at']), b.at(it.get('out'))
    b.put(it['x'], it['y'], w, h, f'<div class="fd-pill" style="font-size:{size}px">{esc(it["text"])}</div>', t, out)
    b.rects[it.get('id', 'pill')] = (it['x'], it['y'], w, h)
    if it.get('to'):
        tx, ty, tw_, th = b.rects[it['to']]
        o = f'animation-name:fd-draw,fd-out;animation-duration:.4s,.25s;animation-delay:{T(t + .25)},{T(out)};animation-fill-mode:both,forwards' if out is not None else f'animation-delay:{T(t + .25)}'
        b.svg.append(f'<path d="M {it["x"] + w / 2:.0f} {it["y"]:.0f} L {tx + tw_ / 2:.0f} {ty + th + 12:.0f}" fill="none" stroke="{C["accent"]}" stroke-width="4" stroke-linecap="round" pathLength="1" class="fd-draw" style="--pdur:.4s;{o}"/>')


def big(b, it):
    size = it.get('size', 240)
    txt = it['text']
    w = tw(txt, size)
    n = it.get('accent_first', 0)
    inner = f'<div class="fd-big" style="font-size:{size}px"><b>{esc(txt[:n])}</b>{esc(txt[n:])}</div>'
    b.put(it.get('cx', W / 2) - w / 2, it['y'], w, size, inner, b.at(it['at']), b.at(it.get('out')), anim='fd-rise')


def lead(b, it):
    size = it.get('size', 56)
    w = tw(it['text'], size)
    b.put(it.get('cx', W / 2) - w / 2, it['y'], w, size, f'<div class="fd-lead" style="font-size:{size}px">{esc(it["text"])}</div>', b.at(it['at']), b.at(it.get('out')), anim='fd-in')


def mini(b, it):
    inner = (f'<div class="fd-card" style="font-size:{it.get("size", 60)}px;justify-content:flex-start;padding-left:28px;gap:24px">'
             f'<span class="fd-step" style="width:84px;height:84px;font-size:48px;box-shadow:none;flex:none">{esc(it["num"])}</span>{esc(it["text"])}</div>')
    b.put(it['x'], it['y'], it['w'], it['h'], inner, b.at(it['at']), b.at(it.get('out')))


def num(b, it):
    size = it.get('size', 46)
    cls = 'fd-num accent' if it.get('accent') else 'fd-num'
    b.put(it['x'], it['y'], tw(it['text'], size), size, f'<div class="{cls}" style="font-size:{size}px;left:0;top:0">{esc(it["text"])}</div>', b.at(it['at']), b.at(it.get('out')), anim='fd-in')


ITEMS = {'image': image, 'logo': logo, 'row': row, 'box': box, 'panel': panel, 'fly': fly, 'arcs': arcs, 'arrow': arrow, 'word': word, 'pill': pill,
         'big': big, 'lead': lead, 'mini': mini, 'num': num}


def render_scene(q, sc, seg, idx):
    if isinstance(sc, Table):
        return table.render(sc, seg, TOKENS, colors={'white': C['white']})
    sid = sc['id']
    b = Board(sid, seg['phrases'], seg['slide_duration'])
    layout(b, sc['items'])
    if sc.get('step'):
        b.put(64, 54, 104, 104, f'<div class="fd-step">{esc(sc["step"])}</div>', b.at(sc.get('step_at'), 0.15))
    marks = highlights.graph(sc, b.ph, b.dur)
    edge = 0
    for it in sc['items']:
        ITEMS[it['type']](b, it)
        if it['type'] == 'arrow':
            if edge in marks:
                stroke = C['accent'] if it.get('accent') else C['ink']
                b.svg[-1] = highlights.arrow(b.svg[-1], marks[edge], stroke, 5, C['accent'])
            edge += 1
        elif it.get('id') in marks:
            key = it['id']
            rect = b.rects[key + '.title' if it['type'] == 'row' else key]
            b.html.append(highlights.frame(marks[key], rect, C['accent'], K['radius'], K['border'] * 2))
    css = f'<style>{"".join(b.css)}</style>\n' if b.css else ''
    return css + (f'<section class="slide g-{sc.get("ground", "paper")}" id="{sid}" data-composition-id="{sid}" data-no-timeline\n'
            f'         data-start="{{{{START}}}}" data-duration="{{{{DUR}}}}" data-scene-type="board"\n'
            f'         style="--scene-start:{{{{START}}}}s;--scene-dur:{{{{DUR}}}}s" aria-roledescription="slide">\n'
            f'  <div class="cam">\n  <svg class="fig" width="{W}" height="{H}" aria-hidden="true">{"".join(b.svg)}</svg>\n  '
            + '\n  '.join(b.html) + '\n  </div>\n</section>\n')


def layout_process(headline, steps):
    """操作の番号札と説明を左から読み、右の黒い箱で結果を示す。"""
    size, h = K['size'], K['height']
    items = [dict(type='big', text=headline, size=size, y=H * .08, at=0)]
    pitch = H * .74 / len(steps)
    for i, step in enumerate(steps):
        action, result = step['action'], step['result']
        cy = H * .2 + pitch * (i + .5)
        y = cy - h / 2
        first, second = [2 * i], [2 * i + 1]
        items.extend([
            dict(type='mini', text=action['label'], num=str(i + 1), x=W * .06, y=y,
                 w=W * .26, h=h, size=round(size * .68), at=first),
            dict(type='lead', text=action['detail'], cx=W * .46, y=cy - size / 4, size=size // 2, at=first),
            {'type': 'arrow', 'from': [W * .60, cy], 'to': [W * .66, cy], 'at': second, 'accent': 'yes'},
            dict(type='box', label=result['label'], small=result['detail'], x=W * .69,
                 y=y - h * .07, w=W * .25, h=h * 1.14, size=round(size * .7), at=second),
        ])
    return dict(ground='paper', items=items)


def layout_quote(headline, citation, phrases):
    """導入、引用、署名・出典を紺地に置く。"""
    size = K['size']
    byline = ('伝・' if citation.get('attribution') == 'traditional' else '') + citation['author']
    lines = [(i, p['text']) for i, p in enumerate(phrases) if p['role'] == 'quote']
    items = [dict(type='big', text=headline, size=round(size * .72), y=H * .12, at=0),
             dict(type='big', text=byline, size=round(size * .64), y=H * .74, at=0),
             dict(type='lead', text='出典：' + citation['source'], size=size // 2, y=H * .83, at=0)]
    for row, (cue, text) in enumerate(lines):
        y = H * .42 + (row - (len(lines) - 1) / 2) * size * 1.85
        items.append(dict(type='lead', text=text, size=size, y=y, at=[cue]))
    return dict(ground='ink', items=items)


def layout_graph(headline, nodes, edges, layers):
    """入力から出力へ、札を上から段ごとに並べる。"""
    size, height = K['size'], K['height']
    items = [dict(type='big', text=headline, size=round(size * .82), y=H * .064, at=0)]
    centers, rects = {}, {}
    kinds = relations.detours(layers, edges)
    # 外周を通る線にも見出し・画面端からの余白を確保する。
    inset = len(layers) < 5 and any('ordinal' in n for n in nodes.values())
    pitch = H * (.61 if inset else .66) / max(1, len(layers) - 1)
    for level, group in enumerate(layers):
        cy = H / 2 if len(layers) == 1 else H * (.24 if inset else .22) + level * pitch
        for i, key in enumerate(group):
            cx = W * (i + .5) / len(group)
            if kinds:
                cx = W / 2 + (cx - W / 2) * .84
            centers[key] = cx, cy
            node = nodes[key]
            at = 0 if node.get('context') else [node['cue']]
            # 予告は本編の黒い箱と区別し、場面番号を添えた青い札で示す。
            solid = len(group) == 1 and not node.get('preview')
            if solid:
                items.append(dict(type='box', id=key, x=cx - W * .135, y=cy - height * .45,
                                  w=W * .27, h=height * .9, size=round(size * .56),
                                  label=node['label'], small=node['detail'], at=at))
            else:
                items.append(dict(type='row', id=key, cx=cx, y=cy - height * .47, size=round(size * .58),
                                  cards=[dict(id='title', text=node['label'], at=at)]))
                if node.get('preview'):
                    items[-1]['states'] = [dict(card='title', state='accent', at=0)]
                items.append(dict(type='lead', text=node['detail'], cx=cx, y=cy + height * .22,
                                  size=round(size * .4), at=at))
            half = W * .135 if solid else max(tw(node['label'], round(size * .58)) / 2 + K['pad_x'],
                                              tw(node['detail'], round(size * .4)) / 2)
            rects[key] = (cy - height * .47, cx - half, cy + height * .47, cx + half)
    label_size = round(size * .45)
    straight, captions, reserved = {}, {}, {}
    for i, e in enumerate(edges):
        if i in kinds:
            continue
        ax, ay = centers[e['from']]
        bx, by = centers[e['to']]
        # 斜めの線は札の中心から少し外側に発着させ、合流点でも矢印を区別する。
        dx = (bx - ax) * .14
        straight[i] = [[ax + dx, ay + height * .53], [bx - dx, by - height * .53]]
        if 'label' not in e:
            continue
        cx, y = (ax + bx) / 2 + size * 1.08, (ay + by) / 2 - size * .22
        font = round(size * .4)
        captions[i] = dict(type='lead', text=e['label'], cx=cx, y=y, size=font, at=e['at'])
        half = tw(e['label'], font) / 2
        reserved[i] = (y, cx - half, y + font, cx + half)
    paths = routes.route(edges, kinds, rects, pitch, (W * .04, W * .96), label_size,
                         vertical=True, straight=straight, reserved=reserved)
    for i, e in enumerate(edges):
        if i in paths:
            points, label = paths[i]
            items.append({'type': 'arrow', 'from': points[0], 'via': points[1:-1], 'to': points[-1],
                          'at': e['at'], 'accent': '' if kinds.get(i) == 'back' else 'yes'})
            if label:
                items.append(dict(type='big', text=e['label'], cx=label[0], y=label[1] - label_size / 2,
                                  size=label_size, at=e['at']))
            continue
        start, end = straight[i]
        items.append({'type': 'arrow', 'from': start, 'to': end,
                      'at': e['at'], 'accent': 'yes'})
        if i in captions:
            items.append(captions[i])
    return dict(ground='paper', items=items)
