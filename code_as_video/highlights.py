"""台本の項目・有向辺を、分割後に一度だけ見せる。秒数は録音後に決める。"""
import re
from collections import defaultdict
from copy import deepcopy

from . import sequence
from .cues import continuation_arrow
from .tables import Table


class Graph(dict):
    """強調のある未分割図など。描画用の指示は外部入力のキーと区別する。"""


def validate(sc, ids, path):
    if 'highlights' not in sc or sc['highlights'] in ('auto', 'sequence'):
        return
    path += '.highlights'
    items = sc['highlights']
    pairs = {(e['from'], e['to']) for e in sc['edges']}
    if not isinstance(items, list) or not 1 <= len(items) <= len(pairs) + len(ids):
        raise ValueError(f'{path}: auto、sequence または重複のない項目・矢印の並びにする')
    seen = set()
    for i, item in enumerate(items):
        where = f'{path}[{i}]'
        if not isinstance(item, dict) or not all(isinstance(v, str) for v in item.values()):
            raise ValueError(f'{where}: 項目のIDを文字列で指定する')
        if item.keys() == {'node'} and item['node'] in ids:
            key = item['node']
        elif item.keys() == {'from', 'to'} and (item['from'], item['to']) in pairs:
            key = item['from'], item['to']
        else:
            raise ValueError(f'{where}: 存在する項目の node または矢印の from と to だけを書く')
        if key in seen:
            raise ValueError(f'{where}: 強調が重複している')
        seen.add(key)


def _named_cells(sc):
    """分割前に、始点の説明に名前が出る相手を調べる。候補が一意のときだけ採用。"""
    nodes = sc['nodes']
    pairs = {(e['from'], e['to']) for e in sc['edges']}
    by_label = defaultdict(list)
    for n in nodes:
        by_label[n['label']].append(n['id'])
    # 「項目10」の一部を「項目1」として数えない。始点を除くのは名前を切り出した後。
    labels = sorted(by_label, key=len, reverse=True)
    pattern = re.compile('|'.join(map(re.escape, labels)))
    for source in nodes:
        names = set(pattern.findall(source['text'])) - {source['label']}
        if len(names) != 1:
            continue
        candidates = by_label[names.pop()]
        if len(candidates) == 1 and (source['id'], candidates[0]) in pairs:
            yield source['id'], candidates[0]


def assign(pages, requested, sc):
    """分割で繰り返す項目は読む場面へ。矢印はその線（表ならマス）のある場面へ。"""
    auto = requested == 'auto'
    if requested == 'sequence' or (auto and any('aliases' in n for n in sc['nodes'])):
        return sequence.assign(pages, sc)
    order = {}
    if not auto:
        for i, item in enumerate(requested):
            key = item['node'] if 'node' in item else (item['from'], item['to'])
            order[key] = i
    selected = set(_named_cells(sc)) if auto and isinstance(pages[0], Table) else order
    for page in pages:
        table = isinstance(page, Table)
        start = page.get('carry', 0)
        ids = [n['id'] for n in page['nodes']]
        spoken = ids[start:start + len(page['phrases'])]
        cues = {key: i for i, key in enumerate(spoken)}
        marks = [dict(node=key, cue=i) for key, i in cues.items() if auto or key in order]
        if table:
            rows = {k: i for i, k in enumerate(page['rows'])}
            cols = {k: i for i, col in enumerate(page['columns']) for k in col}
            labels = {n['id']: n['label'] for n in page['nodes']}
        links = []
        for i, edge in enumerate(page['edges']):
            a, b = edge['from'], edge['to']
            if (table or not auto) and (a, b) not in selected:
                continue
            mark = {'from': a, 'to': b}
            if table:
                mark.update(row=rows[a], col=cols[b], cue=cues.get(a),
                            number=page['references'][b]['number'], label=labels[b])
            else:
                cue = max(cues.get(a, 0), cues.get(b, 0)) if spoken else None
                mark.update(edge=i, cue=cue)
                if not spoken:
                    mark['ready'] = continuation_arrow(len(page['edges']) - 1) + .55
            links.append(mark)
        if links and not auto:
            links.sort(key=lambda m: order[m['from'], m['to']])
        if marks or links:
            page['highlights'] = marks + links
    return pages


def attach(page, scene):
    if 'highlights' in page:
        if type(scene) is dict:
            scene = Graph(scene)
        # 続きや関係表の型（無音の長さを含む）はそのまま保つ。
        scene.highlights = deepcopy(page['highlights'])
    return scene


def _window(scene, slide, cue):
    ph = slide['phrases']
    if cue is None:
        # 続きでは最後の行または矢印が出揃ってから。
        if isinstance(scene, Table):
            start = scene['rows'][-1]['at'] + .32
        else:
            start = scene.highlights[0]['ready']
        return start, slide['slide_duration']
    end = ph[cue + 1]['offset'] if cue + 1 < len(ph) else slide['slide_duration']
    return ph[cue]['offset'], end


def timed(scene, slide):
    """同じ句の複数のマスだけ順番に切り替える。強調のために場面を延ばさない。"""
    groups = defaultdict(list)
    for mark in getattr(scene, 'highlights', ()):
        groups[mark['cue']].append(mark)
    for cue, group in groups.items():
        begin, end = _window(scene, slide, cue)
        if 'pos' in group[0]:
            yield from sequence.intervals(scene, slide, group, begin, end)
            continue
        cells = [m for m in group if 'col' in m]
        step = (end - begin) / max(1, len(cells))
        if cells and step < .6 - 1e-6:
            raise ValueError(f'{scene["id"]}.highlights: 1件を0.6秒以上見せるため、'
                             '同じ場面・句の指定を減らすか、説明を長くする')
        for m in group:
            # マスを強調するときは同時に行も示す。重ねて行を濃くしない。
            if 'col' not in m and not cells:
                yield dict(m, start=begin, duration=end - begin)
        for i, m in enumerate(cells):
            yield dict(m, start=begin + i * step, duration=step)


def issues(q, seg):
    slides = {s['id']: s for s in seg['slides']}
    errors = []
    for scene in q['scenes']:
        if hasattr(scene, 'highlights') and scene['id'] in slides:
            try:
                list(timed(scene, slides[scene['id']]))
            except ValueError as exc:
                errors.append(str(exc))
    return errors
