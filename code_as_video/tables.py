"""過密な有向グラフを始点の行と終点の列で読む。入力の辺は束ねず、表示の列だけをまとめる。"""
from itertools import groupby

from . import connections
from .cues import Continuation

SIDE = 8


class Table(dict):
    """共通台本からのみ生成する。座標・列・セルは入力 JSON では指定させない。"""


class More(Table, Continuation):
    """同じ始点のまま終点だけを切り替える。最大8行を見比べる時間を取る。"""
    duration = 6.4


def _blocks(values):
    # 9項目なら4＋5。最後に1項目だけが残らないように分ける。
    n = len(values)
    count = (n + SIDE - 1) // SIDE
    return [values[i * n // count:(i + 1) * n // count] for i in range(count)]


def _columns(blocks, rows, labels):
    """同じ説明ページ内の連番で、全行で有無・ラベルが一致する終点は同じ列にできる。"""
    def pattern(dest):
        return tuple(labels.get((src, dest)) for src in rows)

    cols = []
    for band in blocks:
        for vector, run in groupby(band, key=pattern):
            if any(v is not None for v in vector):
                cols.append(list(run))
    # 枚数を増やさずに個別の終点名を出せるところは、範囲を開いて見せる。
    while len(cols) % SIDE:
        i = max(range(len(cols)), key=lambda k: len(cols[k]))
        col = cols[i]
        if len(col) == 1:
            break
        half = len(col) // 2
        cols[i:i+1] = [col[:half], col[half:]]
    return cols


def split(sc, indices):
    ids = list(indices)
    blocks = _blocks(ids)
    # None は接続なし、空文字はラベルなしの矢印。両者を混ぜない。
    labels = {(e['from'], e['to']): e.get('label', '') for e in sc['edges']}
    tones = sorted(set(labels.values()))
    pages = []
    for rows in blocks:
        headings = _columns(blocks, rows, labels)
        # 終点のみの項目にも説明の行を設ける。
        groups = _blocks(headings) or [[]]
        first = indices[rows[0]]
        for part, cols in enumerate(groups):
            targets = {key for col in cols for key in col}
            keys = [key for key in ids if key in rows or key in targets]
            edges = [e for e in sc['edges'] if e['from'] in rows and e['to'] in targets]
            pos = first + (len(rows) if part else 0)
            cls = More if part else Table
            pages.append(cls(sc, tones=tones, rows=rows, columns=cols, edges=edges, total=len(ids),
                             nodes=[sc['nodes'][indices[k]] for k in keys], first=pos,
                             carry=sum(indices[k] < pos for k in keys),
                             phrases=[] if part else sc['phrases'][first:first + len(rows)]))
    refs = connections.references(pages, indices)
    for i, page in enumerate(pages, 1):
        page.update(page=i, pages=len(pages),
                    references={node['id']: refs[node['id']] for node in page['nodes']})
    return pages


def project(page):
    """各行を1つの句に対応させる。後続の表では句を作らず、同じ始点を残す。"""
    refs = page['references']
    nodes = {n['id']: n for n in page['nodes']}
    labels = {(e['from'], e['to']): e.get('label', '') for e in page['edges']}
    cols, rows = [], []
    for keys in page['columns']:
        a, b = refs[keys[0]], refs[keys[-1]]
        cols.append(dict(first=a['number'], last=b['number'], home=a['home'],
                         label=nodes[keys[0]]['label'] if len(keys) == 1 else ''))
    for i, key in enumerate(page['rows']):
        cells = [labels.get((key, col[0])) for col in page['columns']]
        rows.append(dict(number=refs[key]['number'], label=nodes[key]['label'], detail=nodes[key]['detail'],
                         cells=cells, at=[i] if page['phrases'] else round(.12 * i + .1, 2)))
    return type(page)(type='table', headline=page['headline'], page=page['page'], pages=page['pages'],
                      total=page['total'], tones=page['tones'], rows=rows, columns=cols, count=len(labels),
                      home=refs[page['rows'][0]]['home'])
