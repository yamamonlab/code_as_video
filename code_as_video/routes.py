"""循環と段をまたぐ関係を、箱と補足文を避ける折れ線にする。

u は段の進む方向、v は同じ段の並び。縦に進むスタイルでは最後に座標を入れ替える。
矩形は (u の最小値, v の最小値, u の最大値, v の最大値) の順。線と検査で同じ点列を使う。
"""
from itertools import combinations, product

from .relations import NoRoom


def segments(points):
    return zip(points, points[1:])


def crosses(a, b, c, d):
    """両線分の内点での交差。箱の出入り口の共有や平行な線は含めない。"""
    def side(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])

    return side(a, b, c) * side(a, b, d) < 0 and side(c, d, a) * side(c, d, b) < 0


def intersections(paths):
    """矢印番号の組ごとに、直線・折れ線を通して交わる箇所を数える。"""
    for i, j in combinations(paths, 2):
        for a, b in segments(paths[i]):
            for c, d in segments(paths[j]):
                if crosses(a, b, c, d):
                    yield i, j


def hits(points, rect, margin=0):
    """水平・垂直な線分と矩形の交差。"""
    left, top, right, bottom = rect
    return any(min(ax, bx) <= right + margin and max(ax, bx) >= left - margin
               and min(ay, by) <= bottom + margin and max(ay, by) >= top - margin
               for (ax, ay), (bx, by) in segments(points))


def _ports(box, side, gap, pitch, vertical):
    """外側の辺から出る。途中に別の箱がある場合は段の間の余白へ出る。"""
    u0, v0, u1, v1 = box
    mid = (u0 + u1) / 2
    for offset in (0, -.27, .27):
        yield [(mid + offset * (u1 - u0), (v0 if side < 0 else v1) + side * gap)]
    # 札の中央は直進する線が通る。手描きの箱では下の補足文を含めた中心が既にずれている。
    v = (v0 + v1) / 2 + (side * gap * 2.5 if vertical else 0)
    for sign, u in ((-1, u0), (1, u1)):
        port = (u + sign * gap, v)
        yield [port, (mid + sign * pitch / 2, v)]
        # 段の中央に別の線のラベルがあるときは、箱寄りに曲がる。
        space = pitch / 2 - abs(u - mid)
        if space > gap * 4:
            yield [port, (u + sign * gap * 4, v)]
        if space > gap * 3:
            yield [port, (u + sign * gap * 2.4, v)]


def _overlap(points, previous, gap):
    """直交は許し、ほぼ同じ位置の平行な線は避ける。"""
    for a, b in segments(points):
        axis = 0 if a[0] == b[0] else 1
        for c, d in previous:
            if c[axis] == d[axis] and abs(a[axis] - c[axis]) < gap:
                x, y = sorted((a[1-axis], b[1-axis]))
                lo, hi = sorted((c[1-axis], d[1-axis]))
                if min(y, hi) > max(x, lo):
                    return True
    return False


def _label_rect(mid, v, side, label, size, vertical, bounds, path, obstacles, previous):
    """外周の線の中央に置く。外側に余白がなければ内側を試す。"""
    gap = size * .36
    half_w, half_h = size * len(label) / 2, size * .68
    du, dv = (half_h, half_w) if vertical else (half_w, half_h)
    for sign in (side, -side):
        center = v + sign * (dv + gap * 1.4)
        left, top, right, bottom = mid - du, center - dv, mid + du, center + dv
        if top < bounds[0] or bottom > bounds[1]:
            continue
        if any(left <= x1 + gap and x0 <= right + gap and top <= y1 + gap and y0 <= bottom + gap
               for x0, y0, x1, y1 in obstacles):
            continue
        rect = (left, top, right, bottom)
        if not hits(path, rect, gap) and not any(hits(line, rect, gap) for line in previous):
            return rect
    return None


def _route(edges, kinds, boxes, pitch, bounds, size, vertical, reserved, straight):
    """各線に外周の空き場所を割り当てる。着地点は必ず原稿の to 側。"""
    if not kinds:
        return {}
    obstacles = list(boxes.values())
    first, last = min(b[0] for b in obstacles), max(b[2] for b in obstacles)
    if isinstance(reserved, dict):
        obstacles.extend(rect for i, rect in reserved.items() if i not in kinds)
    else:  # 従来のスタイルは経路と無関係な矩形だけを渡す。
        obstacles.extend(reserved)
    previous = [(a[::-1], b[::-1]) if vertical else (a, b)
                for i, (a, b) in straight.items() if i not in kinds]
    out = {}
    gap = size * .36

    def xy(u, v):
        return [v, u] if vertical else [u, v]

    def candidates(start, end, kind, label):
        lo, hi = sorted(((start[0] + start[2]) / 2, (end[0] + end[2]) / 2))
        span = [b for b in boxes.values() if lo <= (b[0] + b[2]) / 2 <= hi]
        preferred = -1 if kind == 'skip' else 1
        # 先に折れ曲がりが少なく、箱に近い経路を調べる。交差がゼロならそこで確定できる。
        ports = {}
        for side in (preferred, -preferred):
            for a, b in product(_ports(start, side, gap, pitch, vertical), _ports(end, side, gap, pitch, vertical)):
                ports.setdefault((len(a) + len(b), side), []).append((a, b))
        for length, lane, side in product((2, 3, 4), range(4), (preferred, -preferred)):
            outer = min(b[1] for b in span) if side < 0 else max(b[3] for b in span)
            v = outer + side * (2.4 + lane * 1.65) * size
            if not bounds[0] < v < bounds[1]:
                continue
            for a, b in ports.get((length, side), ()):
                u, w = a[-1][0], b[-1][0]
                # 先頭や最終段の外も箱のすぐ脇なら、直進する線を避けて裏から入れる。
                if min(u, w) < first - gap * 4.1 or max(u, w) > last + gap * 4.1 or abs(u - w) < size * 1.6:
                    continue
                path = a + [(u, v), (w, v)] + b[::-1]
                if any(hits(path, r, gap / 2) for r in obstacles) or _overlap(path, previous, gap * 1.6):
                    continue
                label_box = None
                if label:
                    label_box = _label_rect((u + w) / 2, v, side, label, size, vertical,
                                            bounds, path, obstacles, previous)
                    if label_box is None:
                        continue
                count = sum(crosses(p, q, r, s) for p, q in segments(path) for r, s in previous)
                score = (count, len(path), lane, side != preferred)
                yield score, path, label_box
                if not count:
                    return

    for i, kind in kinds.items():
        e = edges[i]
        start, end = boxes[e['from']], boxes[e['to']]
        best = min(candidates(start, end, kind, e.get('label')), key=lambda c: c[0], default=None)
        if best is None:
            raise NoRoom(f'矢印「{e["from"]} → {e["to"]}」を置く余白がない。場面を分ける')
        _, path, rect = best
        previous.extend(segments(path))
        label_pos = None
        if rect:
            obstacles.append(rect)
            label_pos = xy((rect[0] + rect[2]) / 2, (rect[1] + rect[3]) / 2)
        out[i] = ([xy(*p) for p in path], label_pos)
    return out


def route(edges, kinds, boxes, pitch, bounds, size, *, straight=None, reserved=(), vertical=False):
    """直線どうしが交わるときも外を回る候補を試し、交差が減る変更だけを残す。"""
    straight = straight or {}

    def attempt(order):
        paths = _route(edges, order, boxes, pitch, bounds, size, vertical, reserved, straight)
        lines = {**straight, **{i: points for i, (points, _) in paths.items()}}
        return paths, list(intersections(lines))

    reverse = dict(reversed(list(kinds.items())))
    try:
        paths, conflicts = attempt(kinds)
    except NoRoom:
        if len(kinds) < 2:
            raise
        kinds = reverse
        paths, conflicts = attempt(reverse)
    else:
        if conflicts and len(kinds) > 1:
            try:
                trial, remaining = attempt(reverse)
                if len(remaining) < len(conflicts):
                    paths, conflicts, kinds = trial, remaining, reverse
            except NoRoom:
                pass

    # 直進する線のうち、実際に交差したものだけを1本ずつ試す。
    for i in sorted({n for pair in conflicts for n in pair if n in straight}):
        if not any(i in pair for pair in conflicts):
            continue
        candidate = {**kinds, i: 'skip'}
        try:
            trial, remaining = attempt(candidate)
        except NoRoom:
            continue
        if len(remaining) < len(conflicts):
            paths, conflicts, kinds = trial, remaining, candidate
    return paths
