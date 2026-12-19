"""共通台本の図を読み上げ順の連続した場面に区切る。"""
from . import check, relations, styles

MAX_NODES = 64


def layout(sc, draw):
    """再掲は先頭から表示。矢印は後から登場した端点に合わせる。"""
    carry = sc.get('carry', 0)
    nodes = {}
    for i, n in enumerate(sc['nodes']):
        node = dict(label=n['label'], detail=n['detail'], cue=max(0, i - carry))
        if i < carry:
            node['context'] = True
        elif 'first' in sc:
            node.update(ordinal=sc['first'] + i - carry + 1, total=sc['total'])
        nodes[n['id']] = node
    edges = [dict(e, at=[max(nodes[e['from']]['cue'], nodes[e['to']]['cue'])]) for e in sc['edges']]
    return draw(sc['headline'], nodes, edges, sc['layers'])


def _check_fit(page):
    """組み込み両スタイルで実際の箱・補足・経路を検査。密度と実測時刻は従来の品質判定に任せる。"""
    slide = check.estimate_segments({'scenes': [page]})['slides'][0]
    for name in ('rakugaki', 'fuda'):
        style = styles.load(name)
        scene = dict(layout(page, style.scenes.layout_graph), id=page['id'], phrases=page['phrases'])
        issues = style.check.graph_issues(scene, slide)
        if issues:
            raise relations.NoRoom(f'{name}: {issues[0]}')


def _page(sc, indices, starts, first, end):
    # 両端がそろったときに1度だけ線を描く。過去の必要な端点は、元の順のまま前に置く。
    edges = [e for e, cue in starts if first <= cue < end]
    carry = {indices[e[key]] for e in edges for key in ('from', 'to') if indices[e[key]] < first}
    nodes = [sc['nodes'][i] for i in sorted(carry)] + sc['nodes'][first:end]
    return dict(sc, nodes=nodes, edges=edges, phrases=sc['phrases'][first:end],
                carry=len(carry), first=first, total=len(indices))


def _next_id(root, number, used):
    while True:
        suffix = f'_{number}'
        candidate = root[:64 - len(suffix)] + suffix
        if candidate.lower() not in used:
            used.add(candidate.lower())
            return candidate
        number += 1


def _plan(n, windows):
    """場面数、再掲数、画面上の項目数の偏りの順で小さくする。"""
    best = {0: ((0, 0, 0), [])}
    for (first, end), page in windows.items():
        if first not in best:
            continue
        (count, repeated, imbalance), prefix = best[first]
        cost = count + 1, repeated + page['carry'], imbalance + len(page['nodes']) ** 2
        if end not in best or cost < best[end][0]:
            best[end] = cost, [*prefix, (first, end)]
    return best[n][1] if n in best else []


def split(sc, used):
    """最適な区切りから実寸を調べ、置けない区間だけを候補から外してやり直す。"""
    indices = {node['id']: i for i, node in enumerate(sc['nodes'])}
    n = len(indices)
    try:
        whole = dict(sc, layers=relations.layers(list(indices), sc['edges'], sc['id']))
        _check_fit(whole)
        return [whole]
    except relations.NoRoom as exc:
        reason = str(exc)

    # 各区間の再掲と矢印は前の区切り方に依存しない。始点の昇順で最短経路を探す。
    starts = [(e, max(indices[e['from']], indices[e['to']])) for e in sc['edges']]
    windows = {}
    for first in range(n):
        for end in range(first + 1, min(n, first + 9) + 1):
            page = _page(sc, indices, starts, first, end)
            size = len(page['nodes'])
            if size > 9:
                break
            if size >= 2 and len(page['edges']) >= size - 1 and end - first < n:
                windows[first, end] = page

    while plan := _plan(n, windows):
        pages = []
        for number, key in enumerate(plan, 1):
            page = windows[key]
            heading = f'{sc["headline"]}　{number}/{len(plan)}'
            if page['headline'] != heading:
                page['headline'] = heading
                try:
                    page['layers'] = relations.layers([node['id'] for node in page['nodes']], page['edges'], sc['id'])
                    _check_fit(page)
                except relations.NoRoom:
                    del windows[key]
                    break
            pages.append(page)
        else:
            for number, page in enumerate(pages[1:], 2):
                page['id'] = _next_id(sc['id'], number, used)
            return pages
    raise ValueError(f'{reason}。自動分割でも収まらない。読み順や矢印を見直す'
                     '（1画面9項目、5段、各段3項目まで。矢印の余白も必要）')
