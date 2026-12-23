"""読み上げる項目を中心に、入る矢印と出る矢印を別の段にまとめる。"""
from collections import Counter

from . import check, connections, relations, tables, voice
from .cues import Continuation


def _owners(edges, indices):
    """双方向の2本を別の場面へ分け、片方向の線は空きのある側で描く。"""
    pairs = [(indices[e['from']], indices[e['to']]) for e in edges]
    present = set(pairs)
    load, total = Counter(), Counter()
    owners = {}

    def cost(slot):
        # まず3本までを埋める。超えるときは、既に続きのある側に寄せる。
        count = load[slot]
        return (count >= 3, count % 3 == 0 and count > 0, count, total[slot[0]], -slot[0])

    # 近い項目から処理し、同じ向きの線が一部の項目に集中するのを防ぐ。
    for a, b in sorted(pairs, key=lambda pair: (abs(pair[0] - pair[1]), pair)):
        if (b, a) in present:
            # 往復の両方を始点側で描く組と、両方を終点側で描く組に分ける。
            slot = (a, 'out') if (a + b) % 2 else (b, 'in')
        else:
            slot = min((a, 'out'), (b, 'in'), key=cost)
        owners[a, b] = slot[0]
        load[slot] += 1
        total[slot[0]] += 1
    assigned = [(e, owners[pair]) for e, pair in zip(edges, pairs)]
    return connections.spread(assigned, indices)


def _groups(sc, indices):
    """1つの中心に対して上下流それぞれ3本まで。元の矢印順で各束を返す。"""
    buckets = [[] for _ in indices]
    for e, owner in _owners(sc['edges'], indices):
        buckets[owner].append(e)
    for i, bucket in enumerate(buckets):
        key = sc['nodes'][i]['id']
        # 最後に1本だけ残さず、続きの場面にも入出力を均等に配る。
        directions = ['loop' if e['from'] == e['to'] else 'out' if e['from'] == key else 'in'
                      for e in bucket]
        sizes = Counter(directions)
        parts = max(1, (max(sizes.values(), default=0) + 2) // 3)
        groups = [[] for _ in range(parts)]
        counts = Counter()
        for edge, direction in zip(bucket, directions):
            part = counts[direction] * parts // sizes[direction]
            counts[direction] += 1
            groups[part].append(edge)
        for j, group in enumerate(groups):
            yield i, group, j == 0


def _page(sc, indices, focus, edges, speak):
    ids = {indices[e[k]] for e in edges for k in ('from', 'to')} | {focus}
    first = focus if speak else focus + 1
    scene = dict if speak else Continuation
    return scene(sc, nodes=[sc['nodes'][i] for i in sorted(ids)], edges=edges,
                 phrases=sc['phrases'][focus:focus + 1] if speak else [],
                 carry=sum(i < first for i in ids), first=first, total=len(indices),
                 focus=sc['nodes'][focus]['id'])


def _shorter(groups, pages, n):
    """同じ句の音声は相殺し、前後の間・句間・場面間・続きを比較する。"""
    v = voice.V
    spoken = sum(bool(page['phrases']) for page in pages)
    saved = (n - spoken) * (v['head_pad'] + v['tail_pad'] - v['gap'])
    saved += (len(groups) - spoken) * v['scene_gap']
    saved += (len(groups) - n) * Continuation.duration
    return len(pages) < len(groups) and saved > _extra_time(pages)


def _extra_time(pages):
    # 続きの表示時間と、直前の場面からの間。通常表と2段の表で表示時間が異なる。
    return sum(getattr(page, 'duration', tables.More.duration) + voice.V['scene_gap']
               for page in pages if not page['phrases'])


def _fits(pages):
    # 受け取り専用の行が続くと、説明文の長さに対して画面の変化が足りないことがある。
    scenes = []
    for page in pages:
        scene = tables.project(page)
        scene.update(id=f"page_{page['page']}", phrases=page['phrases'])
        scenes.append(scene)
    docs = [dict(style=name, scenes=scenes) for name in ('rakugaki', 'fuda')]
    return all(not check.quality(doc) + check.advice(doc) for doc in docs)


def split(sc, indices, check_fit):
    """全ての図を実寸で検査し、収まらない束だけを小さくして再試行する。"""
    groups = list(_groups(sc, indices))
    # 1項目あたり入出力各3本を超える規模でも、続きの多い表は採用しない。
    if len(indices) > tables.SIDE and len(sc['edges']) > 6 * len(indices):
        compact = tables.split(sc, indices)
        # 通常表が16枚を超えた場合だけ、同じ始点を上下に並べる案を試す。
        # 両表とも読み上げる行のまとまりは同じ。差は続きの秒数と場面間の間だけ。
        if len(compact) > 16:
            wide = tables.split(sc, indices, wide=True)
            if (len(wide) < len(compact) and _extra_time(wide) < _extra_time(compact)
                    and _shorter(groups, wide, len(indices)) and _fits(wide)):
                return wide
        if _shorter(groups, compact, len(indices)) and _fits(compact):
            return compact
    while True:
        pages = [_page(sc, indices, *group) for group in groups]
        refs = connections.references(pages, indices)
        smaller = []
        for number, (page, group) in enumerate(zip(pages, groups), 1):
            ids = [node['id'] for node in page['nodes']]
            suffix = '' if page['phrases'] else '続き '
            page.update(page=number, references={k: refs[k] for k in ids},
                        headline=f'{sc["headline"]}　{suffix}{number}/{len(pages)}')
            try:
                # 自分自身に戻る線だけの束では、中心の箱を1つ置く。
                page['layers'] = ((ids[0],),) if len(ids) == 1 else relations.layers(ids, page['edges'], sc['id'])
                check_fit(page)
                smaller.append(group)
            except relations.NoRoom:
                focus, edges, speak = group
                if len(edges) < 2:
                    return None
                mid = len(edges) // 2
                smaller.extend([(focus, edges[:mid], speak), (focus, edges[mid:], False)])
        if len(smaller) == len(groups):
            return pages
        groups = smaller
