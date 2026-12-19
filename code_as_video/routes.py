"""循環と段をまたぐ関係を、箱と補足文を避ける折れ線にする。

u は段の進む方向、v は同じ段の並び。縦に進むスタイルでは最後に座標を入れ替える。
矩形は (u の最小値, v の最小値, u の最大値, v の最大値) の順。線と検査で同じ点列を使う。
"""
from itertools import product


def segments(points):
    return zip(points, points[1:])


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
        if pitch / 2 - abs(u - mid) > 3 * gap:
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


def route(edges, kinds, boxes, pitch, bounds, size, *, vertical=False, reserved=()):
    """各線に外周の空き場所を割り当てる。着地点は必ず原稿の to 側。"""
    if not kinds:
        return {}
    obstacles = list(boxes.values())
    first, last = min(b[0] for b in obstacles), max(b[2] for b in obstacles)
    obstacles.extend(reserved)
    previous = []
    out = {}
    gap = size * .36

    def xy(u, v):
        return [v, u] if vertical else [u, v]

    def candidates(start, end, kind, label):
        lo, hi = sorted(((start[0] + start[2]) / 2, (end[0] + end[2]) / 2))
        span = [b for b in boxes.values() if lo <= (b[0] + b[2]) / 2 <= hi]
        preferred = -1 if kind == 'skip' else 1
        for side in (preferred, -preferred):
            outer = min(b[1] for b in span) if side < 0 else max(b[3] for b in span)
            for lane in range(4):
                v = outer + side * (2.4 + lane * 1.65) * size
                if not bounds[0] < v < bounds[1]:
                    continue
                ports = product(_ports(start, side, gap, pitch, vertical), _ports(end, side, gap, pitch, vertical))
                for a, b in ports:
                    u, w = a[-1][0], b[-1][0]
                    # 段の間に出る経路が、先頭の見出しや最終段の外へ抜けないようにする。
                    if min(u, w) < first or max(u, w) > last or abs(u - w) < size * 1.6:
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
                    score = (len(path), lane, side != preferred)
                    yield score, path, label_box
                    if score == (4, 0, False):
                        return

    for i, kind in kinds.items():
        e = edges[i]
        start, end = boxes[e['from']], boxes[e['to']]
        best = min(candidates(start, end, kind, e.get('label')), key=lambda c: c[0], default=None)
        if best is None:
            raise ValueError(f'矢印「{e["from"]} → {e["to"]}」を置く余白がない。場面を分ける')
        _, path, rect = best
        previous.extend(segments(path))
        label_pos = None
        if rect:
            obstacles.append(rect)
            label_pos = xy((rect[0] + rect[2]) / 2, (rect[1] + rect[3]) / 2)
        out[i] = ([xy(*p) for p in path], label_pos)
    return out
