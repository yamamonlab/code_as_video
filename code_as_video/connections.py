"""多対多の矢印の表示を両端に振り分け、各項目に共通の参照番号を付ける。"""
from collections import Counter, defaultdict


def distribute(edges, indices):
    """各項目は最大3本までを担当する。前の項目で描く線は、相手を予告する。"""
    pairs = [(indices[e['from']], indices[e['to']]) for e in edges]
    if len(pairs) > len(indices) * 3:
        return None
    degree = Counter(k for pair in pairs for k in set(pair))
    # 線の少ない側を優先して、合流先や分岐元を共有。同数なら既存の読み順を優先する。
    choices = [sorted(set(pair), key=lambda k: (degree[k], -k)) for pair in pairs]
    slots = [[] for _ in indices]

    def place(i, visited):
        # 空きがなければ、先に入った矢印の担当をもう一方へ移せるか試す。
        for k in choices[i]:
            if k in visited:
                continue
            visited.add(k)
            if len(slots[k]) < 3:
                slots[k].append(i)
                return True
            for j, other in enumerate(slots[k]):
                if place(other, visited):
                    slots[k][j] = i
                    return True
        return False

    for i in range(len(edges)):
        if not place(i, set()):
            return None
    owners = {i: k for k, group in enumerate(slots) for i in group}
    return [(edge, owners[i]) for i, edge in enumerate(edges)]


def spread(assigned, indices):
    """説明の際に線が1本もない項目へ、相手が複数担当している線を移す。"""
    result = list(assigned)
    count = Counter(owner for _, owner in result)
    for key, k in indices.items():
        if count[k]:
            continue
        choices = [(count[owner], i) for i, (edge, owner) in enumerate(result)
                   if count[owner] > 1 and key in (edge['from'], edge['to'])]
        if choices:
            _, i = max(choices)
            edge, owner = result[i]
            count[owner] -= 1
            count[k] += 1
            result[i] = edge, k
    return result


def references(pages, indices):
    """同じ項目にはどの場面でも原稿順の番号を使う。場面番号はこの図の中で数える。"""
    home, shown = {}, defaultdict(list)
    for number, page in enumerate(pages, 1):
        for i, node in enumerate(page['nodes']):
            key = node['id']
            shown[key].append(number)
            if page['carry'] <= i < page['carry'] + len(page['phrases']):
                home[key] = number
    return {k: dict(number=indices[k] + 1, home=home[k], shown=appearances)
            for k, appearances in shown.items()}


def label(node, ref):
    return f'{ref["number"]:02} {node["label"]}' if ref else node['label']


def role(ref, page):
    return '再掲' if ref['home'] < page else '予告'
