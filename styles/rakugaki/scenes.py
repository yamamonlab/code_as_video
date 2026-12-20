"""video.json と segments.json（句ごとの実測）から、場面の HTML を作る。

作り方は「手描き風の図を、ナレーションの語に合わせて1つずつ出していく」。
  - 場面の型は graph（箱・人・札・数字・矢印を1つずつ足していく図）と quote（人物の言葉の引用）
  - どの要素も at: [句の番号, "その句の中の語", ずらす秒] で出る時刻を決める
  - 矢印は始点から終点へ引く。箱は薄い状態からふくらんで現れ、中の字を1字ずつ打つ
  - カメラは、要素が増えるたびに少しずつ引いて、いま出ている図の全体を収める
秒数を手で書く所はない。色・大きさは tokens.json（このフォルダ）から読む。
部品（NODES）と状態（state）の足し方は docs/extending.md。
"""
import json
import re
from pathlib import Path

from code_as_video import relations, routes
from code_as_video.tables import Table, project as layout_table
from styles import highlights, table
from code_as_video.cues import seconds

from . import sketch as S

HERE = Path(__file__).resolve().parent
TOKENS = json.loads((HERE / 'tokens.json').read_text(encoding='utf-8'))
TOKENS['table'] = table.dimensions()
CSS = HERE / 'rakugaki.css'
EXAMPLES = {'explainer': 'dns-no-shikumi', 'quote': 'yozan-nasebanaru'}   # new --like で写す見本

INK = TOKENS['color']['ink']
S.INK = INK
SW = TOKENS['stroke']['width']
# Excalidraw の色（面, 線）。部品の役で色を決め、1本の中で変えない
PAL = {k: tuple(v) for k, v in TOKENS['color']['roles'].items()}
SCENE_COLOR = TOKENS['color']['scene_order']
CW, CH, OX, OY = TOKENS['grid']['col'], TOKENS['grid']['row'], TOKENS['grid']['x'], TOKENS['grid']['y']      # 図のマス目（列の幅・行の高さ・原点）
VW, VH = 1920, 940                        # カメラが図を収める範囲（下は字幕）
PAD = TOKENS['camera']['pad']
MAX_SCALE, MIN_SCALE = TOKENS['camera']['max_scale'], TOKENS['camera']['min_scale']
LABEL = TOKENS['type']['label']


def T(x):
    return f'calc(var(--scene-start) + {max(x, 0):.2f}s)'


def esc(s):
    return s.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('"', '&quot;').replace("'", '&#39;')


def tw(text, size):
    """字の幅の見積もり（全角は1字＝size、英数字は約0.6）。"""
    return sum(size if ord(c) > 0x2e7f else size * 0.6 for c in text)


_TAG = re.compile(r'<(path|circle|ellipse)\b([^>]*?)(/?)>')


def drawn(body, t0, dur=0.4):
    """sketch.py の線を、t0 から dur 秒で引かれる線にする。面と破線は浮かび上がる。"""
    tags = list(_TAG.finditer(body))
    strokes = [m for m in tags if 'fill="none"' in m.group(2) and 'stroke-dasharray' not in m.group(2)]
    n = max(len(strokes), 1)
    pdur = max(0.14, min(0.4, dur * 1.5 / n))
    step = max(0.0, (dur - pdur) / max(n - 1, 1))
    out, last, k = [], 0, 0
    for m in tags:
        out.append(body[last:m.start()])
        tag, attrs, close = m.groups()
        if m in strokes:
            out.append(f'<{tag}{attrs} pathLength="1" class="s" style="animation-delay:{T(t0 + k * step)};--pdur:{pdur:.2f}s"{close}>')
            k += 1
        else:
            out.append(f'<{tag}{attrs} class="f" style="animation-delay:{T(t0)}"{close}>')
        last = m.end()
    out.append(body[last:])
    return f'<g class="rk-draw">{"".join(out)}</g>'


def popped(body, t0):
    return f'<g class="rk-pop" style="animation-delay:{T(t0)}">{body}</g>'


class Stage:
    """1場面の図。要素を足すたびに、出る時刻と占める範囲を覚えておき、最後にカメラの動きを作る。"""

    def __init__(self, sid, ph, dur):
        self.sid, self.ph, self.dur = sid, ph, dur
        self.boxes, self.labels, self.lines, self.under = {}, [], [], {}
        self.svg, self.html, self.items, self.focus = [], [], [], []

    def at(self, spec, default=0.2):
        return seconds(spec, self.ph, default)

    def seen(self, t, x, y, w, h):
        self.items.append((t, x, y, x + w, y + h))

    def typed(self, text, x, y, size, t, cps=30, dur=None, cls='', color=None, width=None, align='left', lh=1.35):
        n = max(len(text), 1)
        step = (dur / n) if dur else 1 / cps
        spans = ''.join(f'<i style="animation-delay:{T(t + i * step)}">{esc(c)}</i>' for i, c in enumerate(text))
        st = f'left:{x:.0f}px;top:{y:.0f}px;font-size:{size}px;line-height:{size * lh:.0f}px;'
        if width:
            st += f'width:{width:.0f}px;text-align:{align};white-space:normal;'
        if color:
            st += f'color:{color};'
        self.html.append(f'<p class="rk-t {cls}" style="{st}">{spans}</p>')
        return t + n * step

    def veil(self, t, x, y, w, h):
        self.html.append(f'<div class="rk-veil" style="left:{x - 14:.0f}px;top:{y - 14:.0f}px;width:{w + 28:.0f}px;height:{h + 28:.0f}px;animation-delay:{T(t)}"></div>')

    def camera(self):
        """いま出ている図の全体が収まるように、要素が増えるたびに少しずつ引く。"""
        times = sorted({round(t, 2) for t, *_ in self.items})
        states, last = [], None
        for t in times:
            bb = [b for b in self.items if b[0] <= t + 0.45]
            for ft, fx0, fy0, fx1, fy1, until in self.focus:
                if ft <= t + 0.45 < until:
                    bb = [(ft, fx0, fy0, fx1, fy1)]
            x0, y0 = min(b[1] for b in bb) - PAD, min(b[2] for b in bb) - PAD
            x1, y1 = max(b[3] for b in bb) + PAD, max(b[4] for b in bb) + PAD
            s = max(MIN_SCALE, min(MAX_SCALE, VW / (x1 - x0), VH / (y1 - y0)))
            st = (round(VW / 2 - s * (x0 + x1) / 2, 1), round(VH / 2 + 10 - s * (y0 + y1) / 2, 1), round(s, 4))
            if last is None or abs(st[2] - last[2]) > 0.012 or abs(st[0] - last[0]) > 14 or abs(st[1] - last[1]) > 14:
                states.append((t, st))
                last = st
        tr = lambda st: f'transform:translate({st[0]}px,{st[1]}px) scale({st[2]})'
        pc = lambda t: f'{min(max(t / self.dur * 100, 0), 100):.3f}%'
        kf = [f'0% {{{tr(states[0][1])}}}']
        end_prev, prev = 0.0, states[0][1]
        for t, st in states[1:]:
            a = max(t - 0.4, end_prev + 0.02)
            b = a + 0.75
            kf.append(f'{pc(a)} {{{tr(prev)};animation-timing-function:cubic-bezier(.4,0,.2,1)}}')
            kf.append(f'{pc(b)} {{{tr(st)}}}')
            end_prev, prev = b, st
        kf.append(f'100% {{{tr(prev)}}}')
        return f'@keyframes cam-{self.sid} {{ ' + ' '.join(kf) + ' }'


# ---- 図の部品 ----

def heading(st, idx, text, color):
    """章の見出し：番号の丸、見出しを1字ずつ、そのあと章の色の下線を引く。"""
    fill, deep = PAL[color]
    x, y = 110, 96
    st.svg.append(popped(S.ellipse(x + 40, y + 40, 40, 40, seed=3 + idx, fill=fill, stroke=deep, sw=SW), 0.1))
    st.typed(str(idx + 1), x, y + 6, 52, 0.15, width=80, align='center')
    end = st.typed(text, x + 108, y + 2, 58, 0.25)
    w = tw(text, 58)
    st.svg.append(drawn(S.underline(x + 108, y + 88, w, color=deep, seed=5 + idx, sw=6), end + 0.05, 0.35))
    st.seen(0.1, x, y, 108 + w, 100)


def cell(pos):
    return OX + pos[0] * CW, OY + pos[1] * CH


# 箱の下の補足文を避ける高さ。描画と関係図の経路計算は同じ寸法を使う。
BOX_SUB_HEIGHT = 62


def _box_size(n, icon_width=0):
    width = tw(n['label'], n.get('size', LABEL)) + 90 + icon_width
    # 幅を指定した番号欄は短くできる。どの箱も文字と余白に必要な幅は保つ。
    return max(n.get('w', 0), 0 if n.get('compact') else 250, width), n.get('h', 124)


def node_box(st, n, t):
    fill, deep = PAL[n.get('fill', 'white')]
    size = n.get('size', LABEL)
    ic = 92 if n.get('icon') or n.get('img') else 0   # 箱の左に小さな絵（か本物のロゴ）を入れるときの幅
    w, h = _box_size(n, ic)
    cx, cy = cell(n['pos'])
    x, y = cx - w / 2, cy - h / 2
    if n.get('slot_at') is not None:   # 空き枠を先に置く
        ts = st.at(n['slot_at'])
        st.svg.append(f'<g class="rk-in" style="animation-delay:{T(ts)}">' + S.box(x, y, w, h, seed=n['seed'] + 50, fill='none', stroke='#adb5bd', sw=3, r=22, dash='14 12') + '</g>')
        st.seen(ts, x, y, w, h)
    st.svg.append(popped(S.box(x, y, w, h, seed=n['seed'], fill=fill, stroke=deep, sw=SW, r=22), t))
    if n.get('img'):   # 本物のロゴなど（assets.json の名前）
        st.svg.append(f'<image class="rk-in" href="{esc(n["img"])}" x="{x + 30:.0f}" y="{cy - 30:.0f}" width="60" height="60" '
                      f'preserveAspectRatio="xMidYMid meet" style="animation-delay:{T(t + 0.1)}"/>')
    elif ic:
        st.svg.append(drawn(S.icon(n['icon'], x + 30 + 29, cy, s=58, seed=n['seed'] + 7, stroke=deep if deep != INK else INK, sw=3), t + 0.1, 0.35))
    st.typed(n['label'], x + ic, cy - size * 0.68, size, t + 0.15, width=w - ic - 24, align='center')
    if n.get('sub'):
        st.typed(n['sub'], x - 60, y + h + 14, 34, t + 0.5, width=w + 120, align='center', cls='mute')
        sw_ = tw(n['sub'], 34)
        st.under[n['id']] = BOX_SUB_HEIGHT
        st.labels.append((f"{n['id']} の下の字", (cx - sw_ / 2, y + h + 14, sw_, 46)))
    st.seen(t, x, y, w, h + (60 if n.get('sub') else 0))
    return (x, y, w, h)


def node_image(st, n, t):
    """本物の画像（ロゴ、人の写真、画面、紙面）を図に貼る。shape: card（手描きの枠の白い札）/ circle（丸い枠）/ cutout（切り抜きをそのまま）。
    w を決めれば、高さは画像の縦横比から決まる（h で決めてもよい）。tilt で傾ける。label で下に字。"""
    cx, cy = cell(n['pos'])
    shape = n.get('shape', 'card')
    w = n.get('w', 260)
    h = n.get('h') or (w if shape == 'circle' else round(w / (n.get('_aspect') or 1)))
    x, y = cx - w / 2, cy - h / 2
    pad = 18 if shape == 'card' else 0
    tilt = float(n.get('tilt', 0))   # 点検で数と確かめてある。字にするのはここだけ
    if shape == 'card':
        st.svg.append(popped(f'<g transform="rotate({tilt:g} {cx:.0f} {cy:.0f})">' + S.box(x - pad, y - pad, w + 2 * pad, h + 2 * pad, seed=n['seed'], fill='#ffffff', stroke=INK, sw=SW, r=14) + '</g>', t))
    elif shape == 'circle':
        st.svg.append(popped(S.ellipse(cx, cy, w / 2 + 4, h / 2 + 4, seed=n['seed'], stroke=INK, sw=SW), t))
    # 画像も図と同じ SVG の中に置く（HTML の img を重ねると、カメラが動く間に線の残像が出ることがある）
    par = 'xMidYMid slice' if shape == 'circle' else 'xMidYMid meet'
    clip_ = ''
    if shape == 'circle':
        cid = esc(f'clip-{st.sid}-{n["id"]}')
        st.svg.append(f'<clipPath id="{cid}"><circle cx="{cx:.0f}" cy="{cy:.0f}" r="{w / 2:.0f}"/></clipPath>')
        clip_ = f' clip-path="url(#{cid})"'
    shadow = 'filter:drop-shadow(0 6px 10px rgba(0,0,0,.18));' if shape == 'cutout' else ''
    rot = f' transform="rotate({tilt:g} {cx:.0f} {cy:.0f})"' if tilt else ''
    st.svg.append(f'<g{rot}><image class="rk-in" href="{esc(n.get("src", ""))}" x="{x:.0f}" y="{y:.0f}" width="{w:.0f}" height="{h:.0f}" '
                  f'preserveAspectRatio="{par}"{clip_} style="{shadow}animation-delay:{T(t + 0.08)}"/></g>')
    full = (x - pad, y - pad, w + 2 * pad, h + 2 * pad)
    if n.get('label'):
        size = n.get('size', 40)
        st.typed(n['label'], cx - max(w, tw(n['label'], size)) / 2 - 20, full[1] + full[3] + 12, size, t + 0.3, width=max(w, tw(n['label'], size)) + 40, align='center')
        lw = tw(n['label'], size)
        st.labels.append((f"{n['id']} の下の字", (cx - lw / 2, full[1] + full[3] + 12, lw, size * 1.35)))
        st.under[n['id']] = size * 1.35 + 16
    st.seen(t, full[0], full[1], full[2], full[3] + (n.get('size', 40) * 1.35 + 12 if n.get('label') else 0))
    return full


def node_stick(st, n, t):
    cx, cy = cell(n['pos'])
    h = n.get('h', 230)
    foot = cy + h / 2 - 20
    st.svg.append(popped(S.stick(cx, foot, h=h, pose=n.get('pose', 'stand'), seed=n['seed'], stroke=INK, sw=SW), t))
    if n.get('label'):
        st.typed(n['label'], cx - 200, foot + 14, 46, t + 0.15, width=400, align='center')
    st.seen(t, cx - 80, foot - h, 160, h + (70 if n.get('label') else 0))
    return (cx - 70, foot - h, 140, h)


def node_pile(st, n, t):
    """札が積み重なる（0.3秒ごとに1枚）。"""
    fill, deep = PAL[n.get('fill', 'red')]
    items = n['items']
    cx, cy = cell(n['pos'])
    w = max(tw(i, 46) for i in items) + 70
    hh, gap = 92, 16
    total = len(items) * hh + (len(items) - 1) * gap
    for i, it in enumerate(items):
        ti = t + i * n.get('every', 0.32)
        x = cx - w / 2 + (18 if i % 2 else -14)
        y = cy + total / 2 - (i + 1) * hh - i * gap
        st.svg.append(popped(S.box(x, y, w, hh, seed=n['seed'] + i, fill=fill, stroke=deep, sw=SW, r=18), ti))
        st.typed(it, x, y + hh / 2 - 46 * 0.68, 46, ti + 0.12, width=w, align='center')
    st.seen(t, cx - w / 2 - 14, cy - total / 2, w + 32, total)
    if n.get('label'):
        st.typed(n['label'], cx - 200, cy + total / 2 + 12, 38, t + 0.2, width=400, align='center', cls='mute')
    return (cx - w / 2 - 14, cy - total / 2, w + 32, total)


def node_counter(st, n, t):
    """数字が回って増える。"""
    cx, cy = cell(n['pos'])
    deep = PAL[n.get('fill', 'blue')][1]
    unit = n.get('unit', '')
    w = len(str(n['to'])) * 72 + tw(unit, 48) + 20
    st.html.append(f'<p class="rk-t rk-in" style="left:{cx - w / 2:.0f}px;top:{cy - 84:.0f}px;font-size:128px;line-height:150px;color:{deep};animation-delay:{T(t)}">'
                   f'<span class="rk-count" style="--to:{int(n["to"])};--dur:{n.get("dur", 0.9)}s;animation-delay:{T(t)}"></span>'
                   f'<span style="font-size:48px;color:{INK}">{esc(unit)}</span></p>')
    if n.get('label'):
        st.typed(n['label'], cx - 220, cy + 70, 38, t + 0.3, width=440, align='center', cls='mute')
    st.seen(t, cx - w / 2, cy - 84, w, 150 + (60 if n.get('label') else 0))
    return (cx - w / 2, cy - 80, w, 150)


def node_text(st, n, t):
    cx, cy = cell(n['pos'])
    size = n.get('size', 64)
    w = tw(n['label'], size)
    color = PAL[n['fill']][1] if n.get('fill') else None
    st.typed(n['label'], cx - w / 2, cy - size * 0.68, size, t, color=color)
    st.seen(t, cx - w / 2, cy - size * 0.7, w, size * 1.4)
    return (cx - w / 2, cy - size * 0.7, w, size * 1.4)


def node_cite(st, n, t):
    """本物の引用：手描きの角丸の枠に、活字（明朝）で入れる。出典の札を右上に。"""
    cx, cy = cell(n['pos'])
    w = n.get('w', 900)
    per = int((w - 90) / 44)
    lines = -(-len(n['label']) // per)
    h = lines * 68 + 70
    x, y = cx - w / 2, cy - h / 2
    st.svg.append(popped(S.box(x, y, w, h, seed=n['seed'], fill='#ffffff', stroke=INK, sw=3, r=18), t))
    st.typed(n['label'], x + 45, y + 34, 44, t + 0.15, cps=40, cls='doc', width=w - 90, lh=1.55)
    if n.get('source'):
        sw_ = tw(n['source'], 28) + 44
        st.svg.append(popped(S.box(x + w - sw_ - 20, y - 30, sw_, 52, seed=n['seed'] + 1, fill=PAL['gray'][0], stroke=INK, sw=2.5, r=12), t + 0.3))
        st.typed(n['source'], x + w - sw_ - 20, y - 24, 28, t + 0.4, cps=50, width=sw_, align='center', lh=1.4)
    st.seen(t, x, y - 30, w, h + 30)
    return (x, y, w, h)


def node_chip(st, n, t):
    """小さな札（問い合わせ、返事、合言葉など、流れていく物）。"""
    fill, deep = PAL[n.get('fill', 'green')]
    size = n.get('size', 40)
    w, h = tw(n['label'], size) + 44, size + 30
    cx, cy = cell(n['pos'])
    x, y = cx - w / 2, cy - h / 2
    st.svg.append(popped(S.box(x, y, w, h, seed=n['seed'], fill=fill, stroke=deep, sw=2.5, r=12), t))
    st.typed(n['label'], x, cy - size * 0.68, size, t + 0.08, cps=45, width=w, align='center')
    st.seen(t, x, y, w, h)
    return (x, y, w, h)


def node_crowd(st, n, t):
    """棒人間の群れ。1人ずつ増える（人数で量を見せる）。"""
    cx, cy = cell(n['pos'])
    cnt, cols = n['n'], n.get('cols', 4)
    fig, dx, dy = n.get('h', 120), n.get('dx', 84), n.get('dy', 150)
    rows = -(-cnt // cols)
    w, h = cols * dx, rows * dy
    x0, y0 = cx - w / 2, cy - h / 2
    every = n.get('every', 0.22)
    for i in range(cnt):
        px = x0 + (i % cols + 0.5) * dx + (9 if (i // cols) % 2 else -9)
        foot = y0 + (i // cols) * dy + fig
        pose = ('stand', 'walk', 'stand', 'hand')[i % 4]
        st.svg.append(popped(S.stick(px, foot, h=fig, pose=pose, seed=n['seed'] + i, stroke=INK, sw=3), t + i * every))
    if n.get('label'):
        st.typed(n['label'], cx - 220, y0 + h + 4, 38, t + 0.2, width=440, align='center', cls='mute')
        lw = tw(n['label'], 38)
        st.labels.append((f"{n['id']} の字", (cx - lw / 2, y0 + h + 4, lw, 52)))
    st.seen(t, x0, y0, w, h + (56 if n.get('label') else 0))
    return (x0, y0, w, h)


def node_bar(st, n, t):
    """量のバー。to（%）まで伸び、横の数字も数え上がる。"""
    fill, deep = PAL[n.get('fill', 'yellow')]
    cx, cy = cell(n['pos'])
    w, h = n.get('w', 380), 46
    x, y = cx - w / 2, cy - h / 2
    to, dur = max(0, min(100, int(n['to']))), n.get('dur', 1.6)
    if n.get('label'):
        lw = tw(n['label'], 38)
        st.typed(n['label'], x - lw - 22, cy - 38 * 0.68, 38, t, cls='mute')
        st.labels.append((f"{n['id']} の字", (x - lw - 22, cy - 26, lw, 52)))
    st.labels.append((f"{n['id']} の数字", (x + w + 18, cy - 30, 110, 60)))
    st.svg.append(f'<rect class="rk-grow" x="{x + 5:.0f}" y="{y + 5:.0f}" width="{(w - 10) * to / 100:.0f}" height="{h - 10}" rx="8" fill="{fill}" style="--dur:{dur}s;animation-delay:{T(t + 0.1)}"/>')
    st.svg.append(popped(S.box(x, y, w, h, seed=n['seed'], fill='none', stroke=INK, sw=3, r=12), t))
    st.html.append(f'<p class="rk-t rk-in" style="left:{x + w + 18:.0f}px;top:{cy - 34:.0f}px;font-size:44px;line-height:60px;color:{deep};animation-delay:{T(t)}">'
                   f'<span class="rk-count" style="--to:{to};--dur:{dur}s;animation-delay:{T(t + 0.1)}"></span>{esc(n.get("unit", "%"))}</p>')
    st.seen(t, x - (tw(n['label'], 38) + 22 if n.get('label') else 0), y, w + 130 + (tw(n['label'], 38) + 22 if n.get('label') else 0), h)
    return (x, y, w, h)


def node_note(st, n, t, boxes=None):
    """手書きの注。to に部品の名前を書くと、そこへ曲がった矢印が伸びてから字が出る。"""
    deep = PAL[n.get('fill', 'red')][1]
    size = n.get('size', 44)
    w = tw(n['label'], size)
    cx, cy = cell(n['pos'])
    x, y = cx - w / 2, cy - size * 0.7
    t1 = t
    if n.get('to') and boxes and n['to'] in boxes:
        (x1, y1), (x2, y2) = clip((x, y, w, size * 1.4), boxes[n['to']], gap=12)
        st.svg.append(drawn(S.curve_arrow(x1, y1, x2, y2, bend=n.get('bend', 0.2), seed=n['seed'] + 3, stroke=deep, sw=3, head=16), t, 0.3))
        t1 = t + 0.25
    st.typed(n['label'], x, cy - size * 0.68, size, t1, cps=36, color=deep)
    st.seen(t, x, y, w, size * 1.4)
    return (x, y, w, size * 1.4)


NODES = {'image': node_image, 'chip': node_chip, 'crowd': node_crowd, 'bar': node_bar, 'note': node_note, 'box': node_box, 'stick': node_stick, 'pile': node_pile, 'counter': node_counter, 'text': node_text, 'cite': node_cite}


def clip(a, b, gap=16):
    """2つの箱の中心を結ぶ線を、箱の縁で切る。"""
    ax, ay = a[0] + a[2] / 2, a[1] + a[3] / 2
    bx, by = b[0] + b[2] / 2, b[1] + b[3] / 2
    dx, dy = bx - ax, by - ay

    def edge(r, sx, sy):
        cx, cy = r[0] + r[2] / 2, r[1] + r[3] / 2
        k = min((r[2] / 2 + gap) / abs(sx) if sx else 9e9, (r[3] / 2 + gap) / abs(sy) if sy else 9e9)
        return cx + sx * k, cy + sy * k
    return edge(a, dx, dy), edge(b, -dx, -dy)


def _endpoints(a, b, under_a, under_b):
    (x1, y1), (x2, y2) = clip(a, b)
    # 箱の下に小さい字があり、線が箱の下から出入りするときは、その字の下で線を止める
    if under_a and y1 > a[1] + a[3]:
        a = (a[0], a[1], a[2], a[3] + under_a)
    if under_b and y2 > b[1] + b[3]:
        b = (b[0], b[1], b[2], b[3] + under_b)
    return clip(a, b)


def _edge_label(e, start, end):
    (x1, y1), (x2, y2) = start, end
    size = TOKENS['type']['edge_label']
    w = tw(e['label'], size)
    # ラベルは線の脇に置く（線と重ならないよう、線に直角の向きへずらす。曲げた線はふくらんだ側）
    ln = max(((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5, 1)
    nx, ny = -(y2 - y1) / ln, (x2 - x1) / ln
    bend = e.get('bend', 0)
    if bend < 0 or (not bend and (ny > 0 or (ny == 0 and nx < 0))):
        nx, ny = -nx, -ny
    off = ln * abs(bend) * 0.5 + size + w / 2 * abs(nx)
    lx, ly = (x1 + x2) / 2 + nx * off, (y1 + y2) / 2 + ny * off
    height = size * 1.35
    return lx - w / 2, ly - height / 2, w, height


def _arrow(points, k, color, dash=False):
    return S.arrow(points, seed=400 + k, stroke=color, sw=SW, head=22, dash='12 10' if dash else None)


def _routed_edge(st, e, boxes, k, t):
    points = e['points']
    color = PAL[e['color']][1] if e.get('color') else INK
    st.svg.append(drawn(_arrow(points, k, color, e.get('dash')), t, .55))
    for (ax, ay), (bx, by) in routes.segments(points):
        st.lines.append((e['from'], e['to'], ax, ay, bx, by, 0))
        st.seen(t, min(ax, bx), min(ay, by), abs(bx - ax), abs(by - ay))
    if e.get('label'):
        cx, cy = e['label_pos']
        size = TOKENS['type']['edge_label']
        w, h = tw(e['label'], size), size * 1.35
        rect = (cx - w / 2, cy - h / 2, w, h)
        st.typed(e['label'], rect[0], rect[1], size, t + .4, color=color)
        st.labels.append((f"{e['from']}→{e['to']} の字", rect))
        st.seen(t + .4, *rect)
    if e.get('flow'):
        _flow(st, boxes[e['to']], points, t)


def edge(st, e, boxes, k):
    t = st.at(e.get('at'))
    if 'points' in e:
        return _routed_edge(st, e, boxes, k, t)
    a, b = boxes[e['from']], boxes[e['to']]
    (x1, y1), (x2, y2) = _endpoints(a, b, st.under.get(e['from']), st.under.get(e['to']))
    color = PAL[e['color']][1] if e.get('color') else INK
    if e.get('bend'):   # 曲げた矢印（行きと戻りを分けるとき）
        st.svg.append(drawn(S.curve_arrow(x1, y1, x2, y2, bend=e['bend'], seed=400 + k, stroke=color, sw=SW, head=22), t, 0.4))
    else:
        st.svg.append(drawn(_arrow([(x1, y1), (x2, y2)], k, color, e.get('dash')), t, 0.4))
    st.seen(t, min(x1, x2), min(y1, y2), abs(x2 - x1), abs(y2 - y1))
    st.lines.append((e['from'], e['to'], x1, y1, x2, y2, e.get('bend') or 0))
    if e.get('label'):   # 伸びきるとラベルが付く
        rect = _edge_label(e, (x1, y1), (x2, y2))
        st.typed(e['label'], rect[0], rect[1], TOKENS['type']['edge_label'], t + .4, cls='mute')
        st.labels.append((f"{e['from']}→{e['to']} の字", rect))
        st.seen(t + .4, *rect)
    if e.get('flow'):
        _flow(st, boxes[e['to']], [(x1, y1), (x2, y2)], t)


def _flow(st, target, points, t):
    path = 'M' + ' L'.join(f'{x:.0f} {y:.0f}' for x, y in points)
    for j in range(2):
        st.html.append(f'<div class="rk-flow" style="offset-path:path(\'{path}\');animation-delay:{T(t + 0.45 + j * 0.55)}"></div>')
    tx, ty, twd, th = target
    st.svg.append(f'<rect class="rk-glow" x="{tx:.0f}" y="{ty:.0f}" width="{twd:.0f}" height="{th:.0f}" rx="22" fill="#339af0" style="animation-delay:{T(t + 0.45 + 1.0)}"/>')


def state(st, s, boxes, nodes, k):
    """色や印で状態を変える。"""
    t = st.at(s.get('at'))
    x, y, w, h = boxes[s['node']]
    n = nodes[s['node']]
    to = s['to']
    if to in PAL:   # 箱の色が変わる（赤なら×も付く）
        fill, deep = PAL[to]
        if n['kind'] == 'stick':
            cx, cy = cell(n['pos'])
            hh = n.get('h', 230)
            st.svg.append(f'<g class="rk-in" style="animation-delay:{T(t)}">' + S.stick(cx, cy + hh / 2 - 20, h=hh, pose=n.get('pose', 'stand'), seed=n['seed'], stroke=deep, sw=SW + 1) + '</g>')
        else:
            st.svg.append(f'<g class="rk-in" style="animation-delay:{T(t)}">' + S.box(x, y, w, h, seed=n['seed'], fill=fill, stroke=deep, sw=SW + 1, r=22) + '</g>')
        if to == 'red' and s.get('cross', True):
            c = S.line(x + w - 34, y - 22, x + w + 22, y + 34, seed=500 + k, stroke=deep, sw=7, double=False) + S.line(x + w + 22, y - 22, x + w - 34, y + 34, seed=510 + k, stroke=deep, sw=7, double=False)
            st.svg.append(drawn(c, t + 0.1, 0.3))
    elif to == 'dim':
        st.veil(t, x, y, w, h + 60)
    elif to == 'strike':
        st.html.append(f'<svg class="fig" style="z-index:3" width="10" height="10">' + drawn(S.strike(x + 30, y + h / 2, w - 60, seed=520 + k, color=PAL['red'][1], sw=7), t, 0.3) + '</svg>')
    elif to == 'circle':
        st.html.append(f'<svg class="fig" style="z-index:3" width="10" height="10">' + drawn(S.ellipse(x + w / 2, y + h / 2, w / 2 + 30, h / 2 + 26, seed=530 + k, stroke=PAL['red'][1], sw=6, passes=1, open_gap=0.1), t, 0.5) + '</svg>')
        st.seen(t, x - 30, y - 26, w + 60, h + 52)
    elif to == 'check':
        st.html.append(f'<svg class="fig" style="z-index:3" width="10" height="10">' + drawn(S.check(x + w - 20, y - 34, s=56, seed=540 + k, color=PAL['green'][1], sw=8), t, 0.3) + '</svg>')
        st.seen(t, x + w - 20, y - 34, 60, 60)


def scene_graph(q, sc, st, idx):
    nodes = {n['id']: dict(n, seed=100 + 17 * i) for i, n in enumerate(sc['nodes'])}
    boxes = {}
    for nid, n in nodes.items():
        boxes[nid] = node_note(st, n, st.at(n.get('at')), boxes) if n['kind'] == 'note' else NODES[n['kind']](st, n, st.at(n.get('at')))
    marks = highlights.graph(sc, st.ph, st.dur)
    for key, rect in boxes.items():
        if key in marks:
            st.html.append(highlights.frame(marks[key], rect, PAL['red'][1], TOKENS['stroke']['radius'], SW * 2))
    for k, e in enumerate(sc.get('edges', [])):
        index = len(st.svg)
        edge(st, e, boxes, k)
        if k in marks:
            stroke = PAL[e['color']][1] if e.get('color') else INK
            st.svg[index] = highlights.arrow(st.svg[index], marks[k], stroke, SW, PAL['red'][1])
    for k, s in enumerate(sc.get('states', [])):
        state(st, s, boxes, nodes, k)
    st.boxes = boxes   # 重なりの点検（layout_issues）が使う


def quote_data(q, sc):
    """従来の人物・引用は動画全体、共通台本の出典は場面単位。"""
    if 'citation' not in sc:
        return q.get('person') or {}, q.get('quote') or {}
    citation = sc['citation']
    lines = [p['text'] for p in sc['phrases'] if p.get('role') == 'quote']
    return {'name': citation['author']}, dict(citation, lines=lines)


def scene_quote(q, sc, st, idx):
    """名言：丸枠の人、名前、名言を声と同じ長さで書く。要の語にマーカーと楕円、手書きで意味を添える。"""
    person, quote = quote_data(q, sc)
    ph = st.ph
    qph = [p for p in ph if p.get('role') == 'quote']
    t0 = st.at(sc.get('person_at', [0, None]))
    # 人：丸枠（本物の肖像を置く場所）と名前
    ax, ay, r = 330, 470, 120
    if 'citation' in sc:
        st.svg.append(drawn(S.icon('doc', ax, ay, s=r * 1.5, seed=61, stroke=PAL['blue'][1], sw=SW), t0, .5))
    elif person.get('portrait'):
        st.html.append(f'<img class="rk-in" src="assets/{esc(person["portrait"]["file"])}" alt="" style="position:absolute;left:{ax - r}px;top:{ay - r}px;width:{2 * r}px;height:{2 * r}px;border-radius:50%;object-fit:cover;animation-delay:{T(t0)}">')
        st.svg.append(popped(S.ellipse(ax, ay, r, r, seed=61, stroke=INK, sw=SW), t0))
    else:
        st.svg.append(popped(S.avatar(ax, ay, r=r, seed=61, ring=INK), t0))
    name_size = min(TOKENS['type']['edge_label'], int(448 / tw(person['name'], 1))) if 'citation' in sc else 50
    name_width = 460 if 'citation' in sc else 400
    name_end = st.typed(person['name'], ax - name_width / 2, ay + r + 18, name_size, t0 + 0.2, width=name_width, align='center')
    st.typed(person.get('years', ''), ax - 200, ay + r + 86, 34, name_end, width=400, align='center', cls='mute')
    st.seen(t0, ax - 200, ay - r, 400, 2 * r + 130)
    if quote.get('attribution') == 'traditional':
        st.svg.append(drawn(S.ellipse(ax + r + 10, ay - r + 20, 34, 34, seed=62, fill='#fff', stroke=PAL['red'][1], sw=4), name_end + 0.2, 0.3))
        st.typed('伝', ax + r - 12, ay - r - 8, 44, name_end + 0.35, color=PAL['red'][1])
    # 名言の札：枠が出て、活字が声と同じ長さで現れる
    lines = quote['lines']
    size = 64
    w = max(tw(l, size) for l in lines) + 130
    if 'citation' in sc:
        w = max(w, tw('出典：' + quote['source'], 30) + 80)
    h = len(lines) * 112 + 90
    x, y = 620, ay - h / 2 - 10
    tq = qph[0]['offset'] - 0.45
    st.svg.append(drawn(S.arrow([(ax + r + 30, ay), (x - 26, ay)], seed=63, sw=SW, head=22), tq - 0.35, 0.4))
    st.svg.append(popped(S.box(x, y, w, h, seed=64, fill='#ffffff', stroke=INK, sw=SW, r=26), tq))
    st.seen(tq, x, y - 40, w, h + 40)
    c = quote.get('circle')
    for i, line in enumerate(lines):
        p = qph[min(i, len(qph) - 1)]
        ly = y + 50 + i * 112
        if c and c['line'] == i:   # 要の語に黄色いマーカー（字の下に敷く）
            k = line.find(c['text'])
            mx, mw = x + 65 + tw(line[:k], size), tw(c['text'], size)
            tm = qph[-1]['offset'] + qph[-1]['duration'] + 0.15
            st.svg.append(f'<g class="rk-in" style="animation-delay:{T(tm)}">' + S.marker(mx - 6, ly + 14, mw + 12, size * 1.1, seed=65, color=PAL['yellow'][0]) + '</g>')
            st.html.append(f'<svg class="fig" style="z-index:3" width="10" height="10">' + drawn(S.ellipse(mx + mw / 2, ly + size * 0.72, mw / 2 + 26, size * 0.82, seed=66, stroke=PAL['blue'][1], sw=6, passes=1, open_gap=0.1), tm + 0.3, 0.45) + '</svg>')
            # 手書きの注：矢印が伸びてから字を打つ
            nx, ny = mx + mw / 2, y + h + 120
            st.svg.append(drawn(S.curve_arrow(nx - 10, ny - 20, mx + mw / 2, ly + size * 1.6 + 8, bend=0.18, seed=67, stroke=PAL['blue'][1], sw=SW, head=18), tm + 0.75, 0.35))
            nw = tw(c['note'], 52)
            st.typed(c['note'], nx - nw / 2, ny - 8, 52, tm + 1.05, color=PAL['blue'][1])
            st.seen(tm + 0.6, nx - nw / 2, ny - 20, nw, 90)
        st.typed(line, x + 65, ly, size, p['offset'], dur=p['duration'], cls='doc', lh=1.5)
    # 出典の札（右上）
    src = '出典：' + quote['source']
    sw_ = tw(src, 30) + 50
    st.svg.append(popped(S.box(x + w - sw_ + 30, y - 44, sw_, 58, seed=68, fill=PAL['gray'][0], stroke=INK, sw=2.5, r=14), tq + 0.3))
    st.typed(src, x + w - sw_ + 30, y - 38, 30, tq + 0.4, cps=45, width=sw_, align='center', lh=1.5)
    st.seen(tq + 0.3, x + w - sw_ + 30, y - 44, sw_, 58)


SCENES = {'graph': scene_graph, 'quote': scene_quote}   # 場面の型を足すときはここに登録する


def subs(st):
    out = ['<div class="rk-subbar" aria-hidden="true"></div>']
    ph = st.ph
    for i, p in enumerate(ph):
        if p.get('role') == 'quote':
            continue
        end = ph[i + 1]['offset'] - 0.3 if i + 1 < len(ph) else p['offset'] + p['duration'] + 0.5
        out.append(f'<p class="rk-sub" style="--d:{T(p["offset"] - 0.05)};--e:{T(end)}">{esc(p["text"])}</p>')
    return out


def render_scene(q, sc, seg, idx):
    if isinstance(sc, Table):
        caption = ''.join(subs(Stage(sc['id'], seg['phrases'], seg['slide_duration'])))
        colors = {}
        for key, role in zip(('sun', 'blue', 'mint', 'lilac', 'orange'), ('yellow', 'blue', 'green', 'purple', 'orange')):
            colors[key], colors[key + '-line'] = PAL[role]
        return table.render(sc, seg, TOKENS, colors, caption)
    sid = sc['id']
    st = Stage(sid, seg['phrases'], seg['slide_duration'])
    color = sc.get('color', SCENE_COLOR[idx % 5])
    heading(st, idx, sc['headline'], color)
    SCENES[sc['type']](q, sc, st, idx)
    style = ('<style>\n'
             f'/* カメラ：要素が増えるたびに少しずつ引く（時刻は句の実測から） */\n{st.camera()}\n'
             f'#{sid} .cam {{ animation-name: cam-{sid}; }}\n</style>\n')
    return style + (f'<section class="slide" id="{sid}" data-composition-id="{sid}" data-no-timeline\n'
                    f'         data-start="{{{{START}}}}" data-duration="{{{{DUR}}}}" data-scene-type="{sc["type"]}"\n'
                    f'         style="--scene-start:{{{{START}}}}s;--scene-dur:{{{{DUR}}}}s" aria-roledescription="slide">\n'
                    f'  <div class="cam">\n  <svg class="fig" width="10" height="10" aria-hidden="true">{"".join(st.svg)}</svg>\n  '
                    + '\n  '.join(st.html) + '\n  </div>\n  ' + '\n  '.join(subs(st)) + '\n</section>\n')




def quote_matches(lines, phrases):
    # 句読点、引用符と空白の違いは読み上げ用の区切りとして扱う。
    def normalize(text):
        return re.sub(r'[\s、。,.！？!?「」『』]', '', text)
    return [normalize(s) for s in lines] == [normalize(p['text']) for p in phrases if p.get('role') == 'quote']


def layout_issues(q, sc, seg, idx=0):
    """組んだ場面の、部品どうしの重なりと、カメラに収まらない広がりを文で返す。"""
    if isinstance(sc, Table):
        return table.issues(sc, seg, TOKENS)
    st = Stage(sc['id'], seg['phrases'], seg['slide_duration'])
    if sc.get('type') == 'quote':
        lines = quote_data(q, sc)[1]['lines']
        if not quote_matches(lines, st.ph):
            return [f'{st.sid}: 引用の文と読み上げる句を行ごとにそろえる']
        scene_quote(q, sc, st, idx)
        width = max(x1 for _, _, _, x1, _ in st.items) - min(x0 for _, x0, *_ in st.items)
        height = max(y1 for *_, y1 in st.items) - min(y0 for _, _, y0, *_ in st.items)
        scale = min(VW / (width + 2 * PAD), VH / (height + 2 * PAD), MAX_SCALE)
        if scale < MIN_SCALE or scale * TOKENS['type']['quote'] < 28:
            return [f'{st.sid}: 引用が画面に収まらない。行の長さを短くする']
        return []
    heading(st, idx, sc['headline'], sc.get('color', SCENE_COLOR[idx % 5]))
    head = st.items[-1]
    scene_graph(q, sc, st, idx)
    out = []

    def hit(a, b, m=6):   # m: これより浅い重なりは見逃す
        return a[0] + m < b[0] + b[2] and b[0] + m < a[0] + a[2] and a[1] + m < b[1] + b[3] and b[1] + m < a[1] + a[3]
    named = list(st.boxes.items()) + st.labels + [('見出し', (head[1], head[2], head[3] - head[1], head[4] - head[2]))]
    for i, (na, a) in enumerate(named):
        for nb, b in named[i + 1:]:
            if hit(a, b):
                out.append(f'{sc["id"]}: 「{na}」と「{nb}」が重なっている')
    for f, t, ax, ay, bx, by, bend in st.lines:   # 矢印（曲げたものも）が、つないでいない部品の上を通っていないか
        ln = max(((bx - ax) ** 2 + (by - ay) ** 2) ** 0.5, 1)
        qx, qy = (ax + bx) / 2 - (by - ay) / ln * ln * bend, (ay + by) / 2 + (bx - ax) / ln * ln * bend   # 曲線の制御点
        own = (f'{f}→{t} の字', f'{f} の字', f'{t} の字', f'{f} の数字', f'{t} の数字', f'{f} の下の字', f'{t} の下の字')
        for nb, b in list(st.boxes.items()) + [l for l in st.labels if l[0] not in own]:
            if nb in (f, t):
                continue
            for k in range(1, 20):
                u = k / 20
                px = (1 - u) ** 2 * ax + 2 * u * (1 - u) * qx + u * u * bx
                py = (1 - u) ** 2 * ay + 2 * u * (1 - u) * qy + u * u * by
                if b[0] + 6 < px < b[0] + b[2] - 6 and b[1] + 6 < py < b[1] + b[3] - 6:
                    out.append(f'{sc["id"]}: 矢印「{f}→{t}」が「{nb}」の上を通っている')
                    break
    x0, y0 = min(b[1] for b in st.items), min(b[2] for b in st.items)
    x1, y1 = max(b[3] for b in st.items), max(b[4] for b in st.items)
    need = min(VW / (x1 - x0 + 2 * PAD), VH / (y1 - y0 + 2 * PAD))
    if need < MIN_SCALE:
        out.append(f'{sc["id"]}: 図が広すぎて画面に収まらない（必要な縮小 {need:.2f}、下限 {MIN_SCALE}）。pos を詰める')
    elif need * LABEL < 28:
        out.append(f'{sc["id"]}: 図が広く、箱の字が {need * LABEL:.0f}px になる（28px 以上にする）。pos を詰めるか、場面を分ける')
    return out


def layout_process(headline, steps):
    """上段に操作の流れ、各操作の下にその結果を描く。"""
    nodes, edges, states = [], [], []
    for i, step in enumerate(steps):
        col = i * 1.18
        first = 2 * i
        action, result = f'action{i}', f'result{i}'
        nodes.append(dict(id=f'number{i}', kind='chip', pos=[col, -.38], label=f'{i+1:02}', fill='yellow', at=[first]))
        for key, node, row, fill, cue in [('action', action, .16, 'blue', first), ('result', result, 1.43, 'green', first + 1)]:
            part = step[key]
            nodes.append(dict(id=node, kind='box', label=part['label'], sub=part['detail'],
                              pos=[col, row], fill=fill, w=CW * .8, slot_at=[cue, None, -.3], at=[cue]))
        if i:
            edges.append({'from': f'action{i-1}', 'to': action, 'flow': True, 'at': [first]})
        edges.append({'from': action, 'to': result, 'flow': True, 'at': [first + 1]})
        states.append(dict(node=result, to='check', at=[first + 1, '$', -.2]))
    return dict(type='graph', headline=headline, nodes=nodes, edges=edges, states=states)


def layout_quote(headline, citation, phrases):
    return dict(type='quote', headline=headline, citation=citation)


# 2段に各3項目を並べた分割図にも、下の余白に読み順を添える。
ORDER_MAX_NODES = 6
ORDER_WINDOW = 12


def _reading_order(nodes, boxes, rects, paths, edges):
    """小さな分割図では読み順を下段に示す。既読・この場面・この先を区別する。"""
    current = {item['ordinal']: item['cue'] for item in nodes.values() if 'ordinal' in item}
    focus = next((n for n in nodes.values() if n.get('focus')), None)
    if not current or (not focus and len(nodes) > ORDER_MAX_NODES):
        return []
    total = next(item['total'] for item in nodes.values() if 'ordinal' in item)
    count = min(total, ORDER_WINDOW)
    start = max(1, min(min(current) - 2, total - count + 1))
    floor = max(r[3] for r in rects.values())
    for points, label in paths.values():
        floor = max(floor, *(y for x, y in points))
        if label:
            floor = max(floor, label[1] + TOKENS['type']['edge_label'])
    y = floor + LABEL * 3
    if y + LABEL > VH / MIN_SCALE - PAD:
        return []
    width = LABEL * 4
    center = (min(r[0] for r in rects.values()) + max(r[2] for r in rects.values())) / 2
    left = center - count * width / 2
    # 密集図では、下の番号からも今見ている線の始点と終点を追えるようにする。
    roles = {}
    if focus:
        for edge in edges:
            for end, role, color in [('from', '始点', 'blue'), ('to', '終点', 'green')]:
                item = nodes[edge[end]]
                if not item.get('focus'):
                    roles[item['number']] = role, color, edge['at']
    states = []
    for i in range(start, start + count):
        key = f'order{i}'
        while key in nodes:
            key += '_'
        x = left + (i - start + .5) * width
        box = dict(id=key, kind='box', label=f'{i:02}', pos=[(x - OX) / CW, (y - OY) / CH],
                   compact=True, w=width - LABEL * .8, h=LABEL * 1.6, fill='gray' if i < min(current) else 'white', at=0)
        if i in roles:
            role, color, at = roles[i]
            box.update(sub=role)
            states.append(dict(node=key, to=color, at=at))
        if i in current:
            if focus:
                box.update(sub='中心')
            if focus and focus.get('context'):
                box.update(fill='yellow')
            else:
                box.update(slot_at=0, at=[current[i]], fill='yellow')
                states.append(dict(node=key, to='check', at=[current[i], '$', -.1]))
        boxes.append(box)
    return states


def layout_graph(headline, nodes, edges, layers):
    """関係の段を横に広げ、分岐の上下に余白を取る。"""
    boxes, rects, faces = [], {}, {}
    kinds = relations.detours(layers, edges)
    pitch = 1.08 if kinds else 1.24
    dense = any(n.get('focus') for n in nodes.values())
    total = next((n['total'] for n in nodes.values() if 'ordinal' in n), 0)
    # 左右の列にまたがる線を上下に逃がせるよう、上にも折れ線1本分の場所を残す。
    full = total and len(layers) == 2 and min(map(len, layers)) >= 2
    base = 1.3 if kinds or full else .96
    offset = 0
    if total and (dense or len(nodes) <= ORDER_MAX_NODES):
        # 図が短いときは下段の番号欄の中央にそろえ、分岐する線の間隔を広げる。
        track = min(total, ORDER_WINDOW) * LABEL * 4 / CW
        pitch = 1.75 if dense else max(pitch, min(1.75, (track - 1) / (len(layers) - 1)))
        offset = max(0, (track - (len(layers) - 1) * pitch - .72) / 2)
    for col, group in enumerate(layers):
        fill = SCENE_COLOR[(col - 1) * 2 % len(SCENE_COLOR)]
        if col == 0:
            fill = 'blue'
        elif col == len(layers) - 1:
            fill = 'green'
        for row, key in enumerate(group):
            n = nodes[key]
            pos = [offset + col * pitch, base + (row - (len(group) - 1) / 2) * 1.12]
            boxes.append(dict(kind='box', id=key, label=n['label'], sub=n['detail'], pos=pos,
                              size=TOKENS['type']['label'], w=CW * .72, fill=fill,
                              slot_at=[n['cue'], None, -.3], at=[n['cue']]))
            if n.get('context'):
                boxes[-1].pop('slot_at')
                boxes[-1].update(at=0, fill='purple' if n.get('preview') else 'gray')
            if n.get('focus'):
                boxes[-1]['fill'] = 'yellow'
            cx, cy = cell(pos)
            w, h = _box_size(boxes[-1])
            faces[key] = (cx - w / 2, cy - h / 2, w, h)
            rects[key] = (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2 + BOX_SUB_HEIGHT)
    links = [dict(e, flow=True) for e in edges]
    straight, reserved = {}, {}
    for i, e in enumerate(edges):
        if i in kinds:
            continue
        straight[i] = _endpoints(faces[e['from']], faces[e['to']], BOX_SUB_HEIGHT, BOX_SUB_HEIGHT)
        if 'label' in e:
            x, y, w, h = _edge_label(e, *straight[i])
            reserved[i] = (x, y, x + w, y + h)
    paths = routes.route(edges, kinds, rects, pitch * CW, (OY - CH * .62, VH / MIN_SCALE - PAD),
                         TOKENS['type']['edge_label'], straight=straight, reserved=reserved)
    for i, (points, label) in paths.items():
        links[i].update(points=points, color='orange' if kinds.get(i) == 'back' else 'blue')
        if label:
            links[i]['label_pos'] = label
    result = dict(type='graph', headline=headline, nodes=boxes, edges=links)
    states = _reading_order(nodes, boxes, rects, paths, edges)
    if states:
        result['states'] = states
    return result
