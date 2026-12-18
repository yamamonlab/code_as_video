"""手描きの形を作る道具（標準ライブラリだけ・決まった乱数で毎回同じ形）。

どの関数も SVG の要素の文字列を返す。1枚の図は svg() で1つの <svg> に包む。
文字は SVG に入れず、HTML の文字（24px 以上）を図の上に重ねる（読みやすさのため揺らさない）。

線の描き方：1本の線を、少しずらして2回引く（鉛筆で2度なぞった線）。曲がりは長さの 1% ほど。
"""
import math
import random

INK = '#1F1E1C'
INK3 = '#63605B'
MID = '#8C8984'
SOFT = '#D9D6CF'
SURFACE = '#FFFFFF'
SUNK = '#F2F0EB'
ACCENT = '#C23A22'
MARKER = '#FBE38E'
CH = {  # 章の色：面（tint）と、下線・番号の縁（deep）
    1: ('#FFF1BF', '#C99700'),
    2: ('#DCF2D6', '#3F9A4A'),
    3: ('#DCE9FC', '#3F78C9'),
    4: ('#EBE3FB', '#7D5BC4'),
    5: ('#FDE1E6', '#CF4F6B'),
    6: ('#FEE4CF', '#D9772B'),
}
SW = 3  # 線の太さ（スライドの実寸）


def _r(seed):
    return random.Random(seed)


def _stroke_line(x1, y1, x2, y2, R, bow=0.012, jit=1.6):
    """1本の線を、少し曲げて引く（3次ベジエ1本）。"""
    L = math.hypot(x2 - x1, y2 - y1) or 1
    nx, ny = -(y2 - y1) / L, (x2 - x1) / L
    b = L * bow
    j = lambda: R.uniform(-jit, jit)
    c1 = (x1 + (x2 - x1) * 0.3 + nx * R.uniform(-b, b), y1 + (y2 - y1) * 0.3 + ny * R.uniform(-b, b))
    c2 = (x1 + (x2 - x1) * 0.7 + nx * R.uniform(-b, b), y1 + (y2 - y1) * 0.7 + ny * R.uniform(-b, b))
    return (f'M{x1 + j():.1f} {y1 + j():.1f} C{c1[0]:.1f} {c1[1]:.1f} {c2[0]:.1f} {c2[1]:.1f} '
            f'{x2 + j():.1f} {y2 + j():.1f}')


def line(x1, y1, x2, y2, seed=1, stroke=INK, sw=SW, double=True, dash=None):
    """2度なぞった線。"""
    R = _r(seed)
    d = _stroke_line(x1, y1, x2, y2, R)
    if double:
        d += ' ' + _stroke_line(x1, y1, x2, y2, R, jit=2.2)
    da = f' stroke-dasharray="{dash}"' if dash else ''
    return f'<path d="{d}" fill="none" stroke="{stroke}" stroke-width="{sw}" stroke-linecap="round"{da}/>'


def _round_rect_pts(x, y, w, h, r, R, jit):
    """角の丸い四角の輪郭を点列で（手の揺れつき）。"""
    arcs = []
    corners = [(x + w - r, y + r, -90), (x + w - r, y + h - r, 0), (x + r, y + h - r, 90), (x + r, y + r, 180)]
    for cx, cy, a0 in corners:
        arc = []
        for k in range(4):
            a = math.radians(a0 + k * 30)
            arc.append((cx + math.cos(a) * r + R.uniform(-jit * 0.5, jit * 0.5), cy + math.sin(a) * r + R.uniform(-jit * 0.5, jit * 0.5)))
        arcs.append(arc)
    pts = []
    for i, arc in enumerate(arcs):
        pts += arc
        (ax, ay), (bx, by) = arc[-1], arcs[(i + 1) % 4][0]
        L = math.hypot(bx - ax, by - ay)
        n = max(2, int(L / 120))
        for k in range(1, n):  # 辺の途中にも点を置き、角で線がはみ出さないようにする
            t = k / n
            pts.append((ax + (bx - ax) * t + R.uniform(-jit, jit), ay + (by - ay) * t + R.uniform(-jit, jit)))
    return pts


def _poly_path(pts, close=True):
    d = f'M{pts[0][0]:.1f} {pts[0][1]:.1f}'
    n = len(pts)
    for i in range(1, n + (1 if close else 0)):
        p0, p1, p2, p3 = pts[(i - 2) % n], pts[(i - 1) % n], pts[i % n], pts[(i + 1) % n]
        c1 = (p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6)
        c2 = (p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6)
        d += f' C{c1[0]:.1f} {c1[1]:.1f} {c2[0]:.1f} {c2[1]:.1f} {p2[0]:.1f} {p2[1]:.1f}'
    return d + (' Z' if close else '')


def box(x, y, w, h, seed=1, fill=SURFACE, stroke=INK, sw=SW, r=18, dash=None):
    """手描きの箱：少しずれた面の上に、2度なぞった角丸の枠。"""
    R = _r(seed)
    out = []
    if fill and fill != 'none':
        fp = _round_rect_pts(x + R.uniform(-3, 3), y + R.uniform(-3, 3), w, h, r, R, 1.0)
        out.append(f'<path d="{_poly_path(fp)}" fill="{fill}" stroke="none"/>')
    da = f' stroke-dasharray="{dash}"' if dash else ''
    for k in range(1 if dash else 2):
        p = _round_rect_pts(x, y, w, h, r, R, 1.4 + k * 0.6)
        out.append(f'<path d="{_poly_path(p)}" fill="none" stroke="{stroke}" stroke-width="{sw}" stroke-linejoin="round"{da}/>')
    return ''.join(out)


def ellipse(cx, cy, rx, ry, seed=1, fill='none', stroke=INK, sw=SW, passes=2, open_gap=0.0):
    """手描きの丸。open_gap>0 で描き始めと終わりを少し重ねる（囲みの印）。"""
    R = _r(seed)
    out = []
    if fill != 'none':
        out.append(f'<ellipse cx="{cx + R.uniform(-2, 2):.1f}" cy="{cy + R.uniform(-2, 2):.1f}" rx="{rx}" ry="{ry}" fill="{fill}"/>')
    for k in range(passes):
        a0 = R.uniform(0, math.tau)
        n = 10
        span = math.tau * (1 + open_gap)
        pts = []
        for i in range(n + 1):
            a = a0 + span * i / n
            f = 1 + R.uniform(-0.03, 0.03)
            pts.append((cx + math.cos(a) * rx * f, cy + math.sin(a) * ry * f))
        out.append(f'<path d="{_poly_path(pts, close=open_gap == 0)}" fill="none" stroke="{stroke}" stroke-width="{sw}" stroke-linecap="round"/>')
    return ''.join(out)


def arrow(points, seed=1, stroke=INK, sw=SW, head=16, dash=None):
    """手描きの矢印。points は折れ線の点列。最後の点に開いた矢じり。"""
    R = _r(seed)
    out = []
    for i in range(len(points) - 1):
        (x1, y1), (x2, y2) = points[i], points[i + 1]
        out.append(line(x1, y1, x2, y2, seed=R.randint(1, 9999), stroke=stroke, sw=sw, double=False, dash=dash))
    (x1, y1), (x2, y2) = points[-2], points[-1]
    a = math.atan2(y2 - y1, x2 - x1)
    for s in (1, -1):
        b = a + math.pi - s * math.radians(28 + R.uniform(-4, 4))
        hx, hy = x2 + math.cos(b) * head, y2 + math.sin(b) * head
        out.append(line(x2, y2, hx, hy, seed=R.randint(1, 9999), stroke=stroke, sw=sw, double=False))
    return ''.join(out)


def curve_arrow(x1, y1, x2, y2, bend=0.25, seed=1, stroke=INK, sw=SW, head=16):
    """ゆるく曲がった矢印（人の群れからサーバーへ、など）。"""
    R = _r(seed)
    mx, my = (x1 + x2) / 2, (y1 + y2) / 2
    L = math.hypot(x2 - x1, y2 - y1)
    nx, ny = -(y2 - y1) / L, (x2 - x1) / L
    cx, cy = mx + nx * L * bend, my + ny * L * bend
    out = [f'<path d="M{x1:.1f} {y1:.1f} Q{cx:.1f} {cy:.1f} {x2:.1f} {y2:.1f}" fill="none" stroke="{stroke}" stroke-width="{sw}" stroke-linecap="round"/>']
    a = math.atan2(y2 - cy, x2 - cx)
    for s in (1, -1):
        b = a + math.pi - s * math.radians(28 + R.uniform(-4, 4))
        out.append(line(x2, y2, x2 + math.cos(b) * head, y2 + math.sin(b) * head, seed=R.randint(1, 9999), stroke=stroke, sw=sw, double=False))
    return ''.join(out)


# ---- 棒人間（名前のない人。顔は描かない） ----

POSES = ('stand', 'walk', 'hand', 'sit')


def stick(x, foot, h=120, pose='stand', seed=1, stroke=INK, sw=SW):
    """棒人間。x は体の中心、foot は足元の y、h は背の高さ。顔・表情は描かない。"""
    R = _r(seed)
    s = h / 120
    hr = 13 * s
    hy = foot - h + hr
    neck = hy + hr
    hip = foot - 48 * s
    sh = neck + 12 * s
    j = lambda v=1.2: R.uniform(-v, v) * s
    out = [ellipse(x, hy, hr, hr, seed=R.randint(1, 9999), stroke=stroke, sw=sw, passes=1)]
    L = lambda a, b, c, d: line(a, b, c, d, seed=R.randint(1, 9999), stroke=stroke, sw=sw, double=False)
    if pose == 'sit':
        hip = foot - 36 * s
        out.append(L(x, neck, x + j(), hip))
        out.append(L(x, hip, x + 30 * s, hip + j()))
        out.append(L(x + 30 * s, hip, x + 30 * s + j(), foot))
        out.append(L(x, sh, x + 26 * s, sh + 18 * s))
        out.append(L(x, sh, x - 16 * s, sh + 22 * s))
        return ''.join(out)
    out.append(L(x, neck, x + j(), hip))
    if pose == 'walk':
        out.append(L(x, hip, x - 20 * s, foot + j()))
        out.append(L(x, hip, x + 18 * s, foot + j()))
        out.append(L(x, sh, x - 20 * s, sh + 24 * s))
        out.append(L(x, sh, x + 22 * s, sh + 20 * s))
    else:
        out.append(L(x, hip, x - 16 * s + j(), foot))
        out.append(L(x, hip, x + 16 * s + j(), foot))
        if pose == 'hand':
            out.append(L(x, sh, x + 20 * s, sh - 34 * s))
        else:
            out.append(L(x, sh, x + 20 * s, sh + 28 * s))
        out.append(L(x, sh, x - 20 * s, sh + 28 * s))
    return ''.join(out)


def crowd(x, y, w, h, n, fig=90, seed=1, pose_mix=('stand', 'walk', 'stand', 'hand')):
    """棒人間の群れ。人数で量を見せる。x,y,w,h は群れを置く範囲（足元が h の中に収まる）。"""
    R = _r(seed)
    cols = max(1, int(round(math.sqrt(n * w / max(h, 1)))))
    rows = math.ceil(n / cols)
    dx = w / cols
    dy = (h - fig) / max(rows - 1, 1) if rows > 1 else 0
    out = []
    k = 0
    for r in range(rows):
        for c in range(cols):
            if k >= n:
                break
            cx = x + dx * (c + 0.5) + R.uniform(-dx * 0.18, dx * 0.18)
            foot = y + fig + dy * r + R.uniform(-6, 6)
            out.append(stick(cx, foot, fig, pose_mix[k % len(pose_mix)], seed=seed * 100 + k, sw=SW if fig >= 70 else 2.5))
            k += 1
    return ''.join(out)


# ---- 手描きの強調（1枚に1つまで） ----

def underline(x, y, w, color=INK, seed=1, sw=4):
    """見出しの下の手描きの線（章の色）。"""
    R = _r(seed)
    d = f'M{x:.1f} {y + R.uniform(-1, 1):.1f} C{x + w * 0.3:.1f} {y + R.uniform(-3, 3):.1f} {x + w * 0.7:.1f} {y + R.uniform(-3, 3):.1f} {x + w:.1f} {y + R.uniform(-2, 2):.1f}'
    return f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{sw}" stroke-linecap="round"/>'


def marker(x, y, w, h, seed=1, color=MARKER):
    """蛍光ペン：語の下半分にかかる、端の揺れた帯。"""
    R = _r(seed)
    pts = [(x + R.uniform(-4, 2), y + R.uniform(-2, 2)), (x + w + R.uniform(-2, 6), y + R.uniform(-3, 1)),
           (x + w + R.uniform(-2, 4), y + h + R.uniform(-2, 2)), (x + R.uniform(-2, 4), y + h + R.uniform(-1, 3))]
    d = 'M' + ' L'.join(f'{a:.1f} {b:.1f}' for a, b in pts) + ' Z'
    return f'<path d="{d}" fill="{color}"/>'


def circle_mark(x, y, w, h, seed=1, color=ACCENT, sw=4):
    """語をぐるりと囲む印（描き終わりが少し重なる）。"""
    return ellipse(x + w / 2, y + h / 2, w / 2 + 16, h / 2 + 12, seed=seed, stroke=color, sw=sw, passes=1, open_gap=0.12)


def strike(x, y, w, seed=1, color=ACCENT, sw=5):
    """取り消し線（古い考えを消す）。"""
    return line(x - 8, y + 3, x + w + 8, y - 3, seed=seed, stroke=color, sw=sw, double=False)


def scribble(x, y, w, h, seed=1, color=INK, sw=3):
    """ぐしゃぐしゃの線（混乱・手に負えない）。"""
    R = _r(seed)
    pts = [(x + R.uniform(0, w), y + R.uniform(0, h)) for _ in range(14)]
    return f'<path d="{_poly_path(pts, close=False)}" fill="none" stroke="{color}" stroke-width="{sw}" stroke-linecap="round" stroke-linejoin="round"/>'


def check(x, y, s=28, seed=1, color=INK, sw=4):
    """済みのチェック。"""
    return (line(x, y + s * 0.5, x + s * 0.38, y + s * 0.9, seed=seed, stroke=color, sw=sw, double=False)
            + line(x + s * 0.38, y + s * 0.9, x + s, y, seed=seed + 1, stroke=color, sw=sw, double=False))


# ---- 本物の素材の枠 ----

def real_slot(x, y, w, h, seed=1):
    """本物（ロゴ・写真・画面）を置く場所の見本：灰の破線の枠。デッキでは本物の画像に差し替える。"""
    return box(x, y, w, h, seed=seed, fill=SUNK, stroke=MID, sw=2.5, r=12, dash='10 8')


def avatar(cx, cy, r=56, seed=1, ring=INK):
    """名前のある人の丸枠。中は本物の人物の線画（Open Peeps など）に差し替える。見本は胸像の線だけ。"""
    s = r / 56
    out = [ellipse(cx, cy, r, r, seed=seed, fill=SURFACE, stroke=ring, sw=SW)]
    out.append(f'<circle cx="{cx}" cy="{cy - 12 * s:.1f}" r="{14 * s:.1f}" fill="none" stroke="{MID}" stroke-width="2.5"/>')
    out.append(f'<path d="M{cx - 28 * s:.1f} {cy + 34 * s:.1f} C{cx - 26 * s:.1f} {cy + 12 * s:.1f} {cx + 26 * s:.1f} {cy + 12 * s:.1f} {cx + 28 * s:.1f} {cy + 34 * s:.1f}" fill="none" stroke="{MID}" stroke-width="2.5"/>')
    return ''.join(out)


# ---- 箱の中に入れる小さな絵（線だけ。s は一辺の長さ） ----

def icon(kind, cx, cy, s=56, seed=1, stroke=INK, sw=3):
    """箱の中の小さな絵。server / db / doc / globe / clock / book。知らない名前は何も描かない。"""
    h = s / 2
    if kind == 'server':   # 2段の機械
        return (box(cx - h, cy - h, s, s * 0.42, seed=seed, fill='none', stroke=stroke, sw=sw, r=8)
                + box(cx - h, cy + s * 0.08, s, s * 0.42, seed=seed + 1, fill='none', stroke=stroke, sw=sw, r=8))
    if kind == 'db':       # 円筒
        ry = s * 0.16
        return (ellipse(cx, cy - h + ry, h, ry, seed=seed, stroke=stroke, sw=sw, passes=1)
                + line(cx - h, cy - h + ry, cx - h, cy + h - ry, seed=seed + 1, stroke=stroke, sw=sw, double=False)
                + line(cx + h, cy - h + ry, cx + h, cy + h - ry, seed=seed + 2, stroke=stroke, sw=sw, double=False)
                + f'<path d="M{cx - h:.1f} {cy + h - ry:.1f} C{cx - h:.1f} {cy + h + ry * 0.6:.1f} {cx + h:.1f} {cy + h + ry * 0.6:.1f} {cx + h:.1f} {cy + h - ry:.1f}" fill="none" stroke="{stroke}" stroke-width="{sw}" stroke-linecap="round"/>')
    if kind == 'doc':      # 紙と行
        out = box(cx - h * 0.8, cy - h, s * 0.8, s, seed=seed, fill='none', stroke=stroke, sw=sw, r=6)
        for i in range(3):
            y = cy - h * 0.45 + i * s * 0.24
            out += line(cx - h * 0.5, y, cx + h * 0.5, y, seed=seed + 2 + i, stroke=stroke, sw=sw * 0.8, double=False)
        return out
    if kind == 'globe':    # 丸と経線・赤道
        return (ellipse(cx, cy, h, h, seed=seed, stroke=stroke, sw=sw, passes=1)
                + ellipse(cx, cy, h * 0.45, h, seed=seed + 1, stroke=stroke, sw=sw * 0.8, passes=1)
                + line(cx - h, cy, cx + h, cy, seed=seed + 2, stroke=stroke, sw=sw * 0.8, double=False))
    if kind == 'clock':    # 丸と針
        return (ellipse(cx, cy, h, h, seed=seed, stroke=stroke, sw=sw, passes=1)
                + line(cx, cy, cx, cy - h * 0.6, seed=seed + 1, stroke=stroke, sw=sw, double=False)
                + line(cx, cy, cx + h * 0.45, cy + h * 0.2, seed=seed + 2, stroke=stroke, sw=sw, double=False))
    if kind == 'book':     # 開いた本
        return (box(cx - h, cy - h * 0.75, h, s * 0.75, seed=seed, fill='none', stroke=stroke, sw=sw, r=5)
                + box(cx, cy - h * 0.75, h, s * 0.75, seed=seed + 1, fill='none', stroke=stroke, sw=sw, r=5)
                + line(cx - h * 0.7, cy - h * 0.2, cx - h * 0.3, cy - h * 0.2, seed=seed + 2, stroke=stroke, sw=sw * 0.8, double=False)
                + line(cx + h * 0.3, cy - h * 0.2, cx + h * 0.7, cy - h * 0.2, seed=seed + 3, stroke=stroke, sw=sw * 0.8, double=False))
    return ''


ICONS = ('server', 'db', 'doc', 'globe', 'clock', 'book')


def svg(w, h, body, label=None, style=''):
    a = f'aria-label="{label}"' if label else 'aria-hidden="true"'
    st = f' style="{style}"' if style else ''
    return f'<svg {a} width="{w}" height="{h}" viewBox="0 0 {w} {h}"{st}>{body}</svg>'
