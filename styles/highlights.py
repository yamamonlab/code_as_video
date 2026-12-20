"""図の中の線や札と、関係表の上に重ねる道しるべ。既存の出現アニメーションは残す。"""
from html import escape

from code_as_video.highlights import timed
from code_as_video.tables import Wide


def _clock(m):
    return (f'--hl-at:calc(var(--scene-start) + {m["start"]:.3f}s);'
            f'--hl-duration:{m["duration"]:.3f}s;')


def graph(sc, phrases, duration):
    """各スタイルの layout_graph は受け取った順で矢印を描く。"""
    marks = timed(sc, dict(phrases=phrases, slide_duration=duration))
    spans = {}
    for mark in marks:
        key = mark['node'] if 'node' in mark else mark['edge']
        spans.setdefault(key, []).append(mark)
    return spans


def _graph_clock(marks, animation):
    if len(marks) == 1:
        return _clock(marks[0])
    # 一つの経路を繰り返し強調する。区間外で別のアニメーションを上書きしない。
    delays = ','.join(f'calc(var(--scene-start) + {m["start"]:.3f}s)' for m in marks)
    durations = ','.join(f'{m["duration"]:.3f}s' for m in marks)
    names = ','.join([animation] * len(marks))
    return (f'animation-name:{names};animation-delay:{delays};animation-duration:{durations};'
            'animation-fill-mode:none;' + ('opacity:0;' if animation == 'hl-show' else ''))


def arrow(svg, marks, stroke, width, color):
    """線と先端を同じ色・太さで強調。経路や線の伸び方は元のまま。"""
    return (f'<g class="hl-arrow" data-edge="{marks[0]["edge"]}" stroke="{stroke}" stroke-width="{width}" '
            f'style="{_graph_clock(marks, "hl-stroke")}--hl-color:{color}">{svg}</g>')


def frame(marks, rect, color, radius, border):
    x, y, w, h = rect
    return (f'<div class="hl-node" data-node="{escape(marks[0]["node"])}" aria-hidden="true" '
            f'style="{_graph_clock(marks, "hl-show")}left:{x:.1f}px;top:{y:.1f}px;width:{w:.1f}px;height:{h:.1f}px;'
            f'border-radius:{radius}px;border:{border}px solid {color}"></div>')


def _target(sc, m):
    """返り値は段内の列番号・列数、下段か、集約列か。"""
    col, cols = m['col'], len(sc['columns'])
    group = sc['columns'][col]
    merged = group['first'] != group['last']
    cut = sc.get('break_at', cols)
    if col >= cut:
        return col - cut, cols - cut, True, merged
    return col, cut, False, merged


def _cell(sc, m):
    col, count, lower, merged = _target(sc, m)
    row = sc['rows'][m['row']]
    value = escape(row['cells'][m['col']]) or '→'
    dest = f'{m["number"]:02}'
    src = f'{row["number"]:02}'
    # 同じ値の連続列は開かない。選んだ終点の番号をマスの中にも添える。
    number = ''
    if merged:
        if row['cells'][m['col']]:
            number = f'<small>→ {dest}</small>'
        else:
            value = f'→ {dest}'
    head = dest if isinstance(sc, Wide) else ''
    code = f'<b>{value}</b>' if row['cells'][m['col']] else ''
    return (f'<div class="hl-trace{" lower" if lower else ""}" data-source="{src}" data-target="{dest}" '
            f'style="{_clock(m)}--mt-cols:{count};--r:{m["row"] + 2};--c:{col + 2}">'
            f'<i class="hl-row"></i><i class="hl-column"></i><b class="hl-head">{head}</b>'
            f'<div class="hl-cell">{value}{number}</div></div>'
            f'<div class="hl-caption" style="{_clock(m)}">'
            f'<span>{src} {escape(row["label"])}　→　{dest} {escape(m["label"])}</span>{code}</div>')


def table(sc, seg):
    parts = []
    for m in timed(sc, seg):
        if 'node' in m:
            for lower in range(2 if isinstance(sc, Wide) else 1):
                parts.append(f'<div class="hl-trace{" lower" if lower else ""}" '
                             f'data-row="{sc["rows"][m["cue"]]["number"]:02}" '
                             f'style="{_clock(m)}--r:{m["cue"] + 2}"><i class="hl-row"></i></div>')
        else:
            parts.append(_cell(sc, m))
    return ''.join(parts)
