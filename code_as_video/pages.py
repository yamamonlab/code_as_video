"""共通台本の図を読み上げ順の連続した場面に区切る。"""
from . import check, connections, dense, highlights, relations, styles
from .cues import Continuation, continuation_arrow

MAX_NODES = 64


def layout(sc, draw):
    """再掲と予告は冒頭に置く。矢印はこの場面で読む端点の登場に合わせる。"""
    carry = sc.get('carry', 0)
    nodes = {}
    for i, n in enumerate(sc['nodes']):
        ref = sc.get('references', {}).get(n['id'])
        node = dict(label=connections.label(n, ref), detail=n['detail'], cue=i - carry)
        if not 0 <= node['cue'] < len(sc['phrases']):
            caption = f'{connections.role(ref, sc["page"])}・{ref["home"]}枚目'
            node.update(context=True, preview=i >= carry, cue=0, detail=caption)
        elif 'first' in sc:
            node.update(ordinal=sc['first'] + i - carry + 1, total=sc['total'])
        if 'focus' in sc:
            node['number'] = ref['number']
            if n['id'] == sc['focus']:
                node.update(focus=True, ordinal=ref['number'], total=sc['total'])
        nodes[n['id']] = node
    # 後で読む箱も、同じ場面の前の句で名前が出たらその時点から見せる。
    for mark in sc.get('highlights', ()):
        if 'pos' in mark and 'node' in mark and mark['cue'] is not None:
            node = nodes[mark['node']]
            node['cue'] = min(node['cue'], mark['cue'])
    if isinstance(sc, Continuation):
        edges = [dict(e, at=continuation_arrow(i)) for i, e in enumerate(sc['edges'])]
    else:
        edges = [dict(e, at=[max(nodes[e['from']]['cue'], nodes[e['to']]['cue'])]) for e in sc['edges']]
    return draw(sc['headline'], nodes, edges, sc['layers'])


def _check_fit(page):
    """組み込み両スタイルで実際の箱・補足・経路を検査。密度と実測時刻は従来の品質判定に任せる。"""
    # 隣り合う2段が完全二部グラフ K3,3 になると、迂回しても必ず交差する。
    # 配置を決める前に、この区間を分割候補から外す。
    layers = page['layers']
    if len(page['edges']) >= 9:
        pairs = {(e['from'], e['to']) for e in page['edges']}
        for left, right in zip(layers, layers[1:]):
            if len(left) == len(right) == 3 and all((a, b) in pairs or (b, a) in pairs for a in left for b in right):
                raise relations.NoRoom(f'{page["id"]}: 隣の段との総当たりで交差が残る')
    slide = check.estimate_segments({'scenes': [page]})['slides'][0]
    for name in ('rakugaki', 'fuda'):
        style = styles.load(name)
        scene = dict(layout(page, style.scenes.layout_graph), id=page['id'], phrases=page['phrases'])
        issues = style.check.graph_issues(scene, slide)
        if issues:
            raise relations.NoRoom(f'{name}: {issues[0]}')


def _page(sc, indices, starts, first, end):
    # 担当する矢印の両端をそろえる。再掲・今回の読み上げ・予告を原稿順に並べる。
    edges = [e for e, cue in starts if first <= cue < end]
    endpoints = {indices[e[key]] for e in edges for key in ('from', 'to')}
    carry = sum(i < first for i in endpoints)
    nodes = [sc['nodes'][i] for i in sorted(endpoints.union(range(first, end)))]
    return dict(sc, nodes=nodes, edges=edges, phrases=sc['phrases'][first:end],
                carry=carry, first=first, total=len(indices))


def _next_id(root, number, used):
    while True:
        suffix = f'_{number}'
        candidate = root[:64 - len(suffix)] + suffix
        if candidate.lower() not in used:
            used.add(candidate.lower())
            return candidate
        number += 1


def _plan(n, windows):
    """場面数、再掲・予告の数、画面上の項目数の偏りの順で小さくする。"""
    best = {0: ((0, 0, 0), [])}
    for (first, end), page in windows.items():
        if first not in best:
            continue
        (count, repeated, imbalance), prefix = best[first]
        size = len(page['nodes'])
        cost = count + 1, repeated + size - len(page['phrases']), imbalance + size ** 2
        if end not in best or cost < best[end][0]:
            best[end] = cost, [*prefix, (first, end)]
    return best[n][1] if n in best else []


def _partition(sc, indices, starts):
    # 各区間の再掲と矢印は前の区切り方に依存しない。始点の昇順で最短経路を探す。
    n = len(indices)
    windows = {}
    for first in range(n):
        for end in range(first + 1, min(n, first + 9) + 1):
            page = _page(sc, indices, starts, first, end)
            size = len(page['nodes'])
            if size > 9:
                break
            if size >= 2 and len(page['edges']) >= size - 1 and end - first < n:
                windows[first, end] = page

    checked = {}
    while plan := _plan(n, windows):
        pages = [windows[key] for key in plan]
        refs = connections.references(pages, indices)
        for number, (key, page) in enumerate(zip(plan, pages), 1):
            links = {n['id']: refs[n['id']] for n in page['nodes']}
            page.update(page=number, references=links, headline=f'{sc["headline"]}　{number}/{len(plan)}')
            # 区切りが変わると、予告や再掲の番号・ラベル幅も変わる。
            view = page['headline'], {name: ref['home'] for name, ref in links.items()}
            if checked.get(key) == view:
                continue
            try:
                page['layers'] = relations.layers([node['id'] for node in page['nodes']], page['edges'], sc['id'])
                _check_fit(page)
            except relations.NoRoom:
                del windows[key]
                break
            checked[key] = view
        else:
            return pages
    return None


def split(sc, used):
    if 'highlights' not in sc:
        return _split(sc, used)
    plain = dict(sc)
    targets = plain.pop('highlights')
    return highlights.assign(_split(plain, used), targets, plain)


def _split(sc, used):
    """最適な区切りから実寸を調べ、置けない区間だけを候補から外してやり直す。"""
    indices = {node['id']: i for i, node in enumerate(sc['nodes'])}
    try:
        whole = dict(sc, layers=relations.layers(list(indices), sc['edges'], sc['id']))
        _check_fit(whole)
        return [whole]
    except relations.NoRoom as exc:
        reason = str(exc)

    starts = [(e, max(indices[e['from']], indices[e['to']])) for e in sc['edges']]
    pages = _partition(sc, indices, starts)
    if not pages:
        # 両端のうち後の方に全ての矢印が集中する図だけ、先に説明する側へ分散する。
        balanced = connections.distribute(sc['edges'], indices)
        if balanced and balanced != starts:
            pages = _partition(sc, indices, balanced)
        if balanced and not pages:
            # 多対多で一部の項目が場面の中で孤立する場合、相手から線を譲り受ける。
            spread = connections.spread(balanced, indices)
            if spread != balanced and spread != starts:
                pages = _partition(sc, indices, spread)
    if not pages:
        pages = dense.split(sc, indices, _check_fit)
    if not pages:
        raise ValueError(f'{reason}。予告・再掲を使った自動分割でも収まらない。'
                         '矢印の余白を確保できるよう、関係をいくつかの図に分ける')
    for number, page in enumerate(pages[1:], 2):
        page['id'] = _next_id(sc['id'], number, used)
    return pages
