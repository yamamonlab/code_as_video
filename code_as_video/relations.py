"""関係図の段を決める。読み上げ順、表示位置、矢印の向きは独立させる。"""
from functools import lru_cache
from itertools import combinations, permutations, product


def _flow_rank(ids, parents, neighbors):
    """5段、各段3項目に収まる配置のうち、戻る線が少ないものを探す。"""
    cue = {k: i for i, k in enumerate(ids)}

    # 最大9項目。残りの項目と段数をキーにするので、高々 512 × 6 状態。
    @lru_cache(None)
    def order(rest, available):
        if not rest:
            return (0, 0, 0, 0), ()
        if len(rest) > 3 * available:
            return None
        best = None
        # 1段ずつ、互いに線がない項目を3個までまとめて置く。
        for size in range(1, min(len(rest), 3) + 1):
            for group in combinations(rest, size):
                if any(a in neighbors[b] for a, b in combinations(group, 2)):
                    continue
                tail = tuple(k for k in rest if k not in group)
                suffix = order(tail, available - 1)
                if suffix is None:
                    continue
                (back, crowded, early, length), rows = suffix
                # 自分に戻る線は同じ段に他の箱があると出口を取りにくい。
                crowded += sum(k in parents[k] for k in group) * (size - 1)
                # 戻る線が同数なら、できるだけ原稿順に進む線を残す。
                for k in group:
                    incoming = parents[k].intersection(tail)
                    back += len(incoming)
                    early += sum(cue[a] < cue[k] for a in incoming)
                # 各境界を横切る組数の和が、線がまたぐ段数の合計。
                length += sum(len(neighbors[k].difference(tail)) for k in tail)
                score = (back, crowded, early, length)
                if best is None or score < best[0]:
                    best = score, (group, *rows)
        return best

    result = order(tuple(ids), 5)
    if result is None:
        return None
    return {k: i for i, row in enumerate(result[1]) for k in row}


class NoRoom(ValueError):
    """入力自体は有効だが、一つの場面に置けない。"""


def _connections(ids, edges, path):
    parents = {key: set() for key in ids}
    neighbors = {key: set() for key in ids}
    for i, edge in enumerate(edges):
        a, b = edge['from'], edge['to']
        if a not in parents or b not in parents:
            raise ValueError(f'{path}.edges[{i}]: 存在しない項目を参照している（{a} → {b}）')
        if a in parents[b]:
            raise ValueError(f'{path}.edges[{i}]: 矢印の重複（{a} → {b}）')
        parents[b].add(a)
        neighbors[a].add(b)
        neighbors[b].add(a)

    # 従来どおり全ての線を隣の段に引けるなら、途中の段からの合流もそのまま残す。
    rank = {ids[0]: 0}
    queue = [ids[0]]
    adjacent = True
    while queue:
        a = queue.pop()
        for b in neighbors[a]:
            target = rank[a] + (-1 if b in parents[a] else 1)
            if b not in rank:
                rank[b] = target
                queue.append(b)
            elif rank[b] != target:
                adjacent = False
    if len(rank) != len(ids):
        raise NoRoom(f'{path}: 孤立した項目や別の図がある。ひとつにつなぐ')
    return parents, neighbors, rank if adjacent else None


def validate(ids, edges, path):
    """全体の連結と参照を、ページの探索（最大9項目ずつ）より先に調べる。"""
    _connections(ids, edges, path)


def layers(ids, edges, path):
    if not 2 <= len(ids) <= 9:
        raise NoRoom(f'{path}: 画面あたり2〜9項目にする')
    parents, neighbors, rank = _connections(ids, edges, path)
    if rank is None:
        rank = _flow_rank(ids, parents, neighbors)
    rows = [[key for key in ids if rank[key] == level] for level in sorted(set(rank.values()))] if rank else []
    if not rows or len(rows) > 5 or any(len(row) > 3 for row in rows):
        raise NoRoom(f'{path}: 関係図は5段、各段3項目まで。場面を分ける')

    # 同じ段の順を入れ替えて交差を最小化。同点なら短い線、次に原稿順を優先。
    pairs = [(e['from'], e['to']) for e in edges if rank[e['to']] == rank[e['from']] + 1]

    def cost(candidate):
        x = {key: i - (len(row) - 1) / 2 for row in candidate for i, key in enumerate(row)}
        crossings = sum(1 for i, (a, b) in enumerate(pairs) for c, d in pairs[:i]
                        if rank[a] == rank[c] and (x[a] - x[c]) * (x[b] - x[d]) < 0)
        return crossings, sum(abs(x[a] - x[b]) for a, b in pairs)

    # 全体9項目・各段3項目までなので最大でも 6³ 通り。
    return min(product(*(permutations(row) for row in rows)), key=cost)


def detours(layers, edges):
    """外側に回す線の番号と種類。原稿の向き・順番・表示時刻は変えない。"""
    rank = {key: level for level, row in enumerate(layers) for key in row}
    result = {}
    for i, e in enumerate(edges):
        delta = rank[e['to']] - rank[e['from']]
        if delta != 1:
            result[i] = 'skip' if delta > 1 else 'back'
    return result
