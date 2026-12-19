"""関係図の段を決める。読み上げ順と表示位置は独立させる。"""
from graphlib import CycleError, TopologicalSorter
from itertools import permutations, product


def layers(ids, edges, path):
    parents = {key: set() for key in ids}
    neighbors = {key: set() for key in ids}
    for i, edge in enumerate(edges):
        a, b = edge['from'], edge['to']
        if a not in parents or b not in parents:
            raise ValueError(f'{path}.edges[{i}]: 存在しない項目を参照している（{a} → {b}）')
        if a == b or a in parents[b]:
            raise ValueError(f'{path}.edges[{i}]: 自分への矢印または重複（{a} → {b}）')
        parents[b].add(a)
        neighbors[a].add(b)
        neighbors[b].add(a)

    try:
        order = list(TopologicalSorter(parents).static_order())
    except CycleError as error:
        raise ValueError(f'{path}: 関係が循環している（{" → ".join(error.args[1])}）') from error

    # 矢印の両端は隣の段。同じ段に置くべき複数の入力も、終点から逆にたどる。
    rank = {order[0]: 0}
    queue = [order[0]]
    while queue:
        a = queue.pop()
        for b in neighbors[a]:
            target = rank[a] + (-1 if b in parents[a] else 1)
            if b not in rank:
                rank[b] = target
                queue.append(b)
            elif rank[b] != target:
                raise ValueError(f'{path}: 段を飛び越す矢印がある。場面を分ける')
    if len(rank) != len(ids):
        raise ValueError(f'{path}: 孤立した項目や別の図がある。ひとつにつなぐ')
    rows = [[key for key in ids if rank[key] == level] for level in range(min(rank.values()), max(rank.values()) + 1)]
    if len(rows) > 5 or any(len(row) > 3 for row in rows):
        raise ValueError(f'{path}: 関係図は5段、各段3項目まで。場面を分ける')

    # 同じ段の順を入れ替えて交差を最小化。同点なら短い線、次に原稿順を優先。
    pairs = [(e['from'], e['to']) for e in edges]

    def cost(candidate):
        x = {key: i - (len(row) - 1) / 2 for row in candidate for i, key in enumerate(row)}
        crossings = sum(1 for i, (a, b) in enumerate(pairs) for c, d in pairs[:i]
                        if rank[a] == rank[c] and (x[a] - x[c]) * (x[b] - x[d]) < 0)
        return crossings, sum(abs(x[a] - x[b]) for a, b in pairs)

    # 全体9項目・各段3項目までなので最大でも 6³ 通り。
    return min(product(*(permutations(row) for row in rows)), key=cost)
