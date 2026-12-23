"""共通台本を読み、読み上げ順を確定してから各スタイルに配置を任せる。"""
from copy import deepcopy

from . import check, free, highlights, pages, relations, styles, tables
from .cues import Continuation

FORMAT = 'story-v1'


def _fields(obj, path, keys):
    if not isinstance(obj, dict):
        raise ValueError(f'{path}: {{ }} にする')
    extra = obj.keys() - set(keys.split())
    if extra:
        raise ValueError(f'{path}: 未知の項目 {", ".join(sorted(extra))}')


def _text(obj, path, key, limit=None):
    value = obj.get(key)
    if not isinstance(value, str) or not value.strip() or not value.replace('　', ' ').isprintable():
        raise ValueError(f'{path}.{key}: 空でない1行の字にする')
    if limit and len(value) > limit:
        raise ValueError(f'{path}.{key}: {limit}字以内にする')


def _phrase(part, where, role=None, limit=40):
    _text(part, where, 'text', limit)
    phrase = {'text': part['text']}
    if 'tts' in part:
        _text(part, where, 'tts')
        phrase['tts'] = part['tts']
    if role:
        phrase['role'] = role
    return phrase


def _quote(sc, path):
    _fields(sc, path, 'id type headline author source attribution lead lines')
    _text(sc, path, 'author', 16)
    _text(sc, path, 'source', 30)
    if sc.get('attribution', 'sourced') not in ('sourced', 'traditional'):
        raise ValueError(f'{path}.attribution: sourced か traditional を指定する')
    lines = sc.get('lines')
    if not isinstance(lines, list) or not 1 <= len(lines) <= 3:
        raise ValueError(f'{path}.lines: 引用は1〜3行にする')
    phrases = []
    if 'lead' in sc:
        _fields(sc['lead'], path + '.lead', 'text tts')
        phrases.append(_phrase(sc['lead'], path + '.lead', 'lead'))
    for i, line in enumerate(lines):
        where = f'{path}.lines[{i}]'
        _fields(line, where, 'text tts')
        phrases.append(_phrase(line, where, 'quote', 20))
    return dict(sc, phrases=phrases)


def _graph(sc, path):
    _fields(sc, path, 'id type headline nodes edges highlights')
    nodes, edges = sc.get('nodes'), sc.get('edges')
    if not isinstance(nodes, list) or not 2 <= len(nodes) <= pages.MAX_NODES:
        raise ValueError(f'{path}.nodes: 項目を2〜{pages.MAX_NODES}個にする')
    if not isinstance(edges, list) or not edges:
        raise ValueError(f'{path}.edges: 矢印を1本以上書く')
    # 自己参照を含め、向きのある異なる組は高々 n² 本。
    if len(edges) > len(nodes) ** 2:
        raise ValueError(f'{path}.edges: 矢印が多すぎる。重複や参照先を確かめる')
    ids, phrases = [], []
    for i, node in enumerate(nodes):
        where = f'{path}.nodes[{i}]'
        _fields(node, where, 'id label detail text tts aliases')
        key = node.get('id')
        if not isinstance(key, str) or not check.NAME.fullmatch(key) or key in ids:
            raise ValueError(f'{where}.id: 重複のない英数字と - _ の名前にする')
        ids.append(key)
        _text(node, where, 'label', 6)
        _text(node, where, 'detail', 10)
        if 'aliases' in node:
            aliases = node['aliases']
            if not isinstance(aliases, list) or not 1 <= len(aliases) <= 16:
                raise ValueError(f'{where}.aliases: 別名は1〜16個の配列にする')
            seen = {node['label']}
            for j, term in enumerate(aliases):
                _text({'aliases': term}, where, 'aliases', 40)
                if term != term.strip() or term in seen:
                    raise ValueError(f'{where}.aliases[{j}]: 前後の空白や名前の重複を除く')
                seen.add(term)
        phrases.append(_phrase(node, where))
    for i, edge in enumerate(edges):
        where = f'{path}.edges[{i}]'
        _fields(edge, where, 'from to label')
        for key in ('from', 'to'):
            _text(edge, where, key, 64)
        if 'label' in edge:
            _text(edge, where, 'label', 3)
    relations.validate(ids, edges, path)
    highlights.validate(sc, ids, path)
    return dict(sc, phrases=phrases)


def _scene(sc, index):
    path = f'scenes[{index}]'
    if not isinstance(sc, dict):
        raise ValueError(f'{path}: 場面は {{ }} にする')
    if free.is_free(sc):   # 絵は scenes/ のファイルが描く。形は check.base が確かめる
        return dict(sc)
    _text(sc, path, 'headline', 18)
    if sc.get('type') == 'quote':
        return _quote(sc, path)
    if sc.get('type') == 'graph':
        return _graph(sc, path)
    if sc.get('type') != 'process':
        raise ValueError(f'{path}.type: process / quote / graph / free を指定する')
    _fields(sc, path, 'id type headline steps')
    steps = sc.get('steps')
    if not isinstance(steps, list) or not 2 <= len(steps) <= 4:
        raise ValueError(f'{path}.steps: 操作と結果の組を2〜4個にする')
    phrases = []
    for i, step in enumerate(steps):
        where = f'{path}.steps[{i}]'
        _fields(step, where, 'action result')
        for key in ('action', 'result'):
            part = step.get(key)
            _fields(part, f'{where}.{key}', 'label detail text tts')
            _text(part, f'{where}.{key}', 'label', 6)
            _text(part, f'{where}.{key}', 'detail', 11)
            phrases.append(_phrase(part, f'{where}.{key}'))
    return dict(sc, phrases=phrases)


def parse(raw):
    _fields(raw, 'video.json', 'format slug title sources scenes')
    if raw.get('format') != FORMAT:
        raise ValueError(f'format: 共通台本は {FORMAT} を指定する')
    if not isinstance(raw.get('scenes'), list):
        raise ValueError('scenes は場面の並びにする')
    _text(raw, 'video.json', 'title')
    q = dict(raw, scenes=[_scene(sc, i) for i, sc in enumerate(raw['scenes'])])
    errors = check.base(q)
    if errors:
        raise ValueError('\n'.join(errors))
    # 大文字小文字を区別しないファイルシステムでも、新しい WAV の名前を衝突させない。
    used = {sc['id'].lower() for sc in q['scenes']}
    q['scenes'] = [page for sc in q['scenes']
                   for page in (pages.split(sc, used) if sc['type'] == 'graph' else [sc])]
    return q


def project(story, name):
    """スタイルが決めるのは絵だけ。場面の順序、ID、読み上げは両方で同じ。"""
    st = styles.load(name)
    q = {k: v for k, v in story.items() if k not in ('format', 'scenes')}
    q.update(style=st.name, scenes=[])
    for sc in story['scenes']:
        if free.is_free(sc):   # 自由に描いた場面は、どのスタイルでも同じ絵を使う
            q['scenes'].append(deepcopy(sc))
            continue
        kind = 'table' if isinstance(sc, tables.Table) else sc['type']
        layout = getattr(st.scenes, 'layout_' + kind, None)
        if not callable(layout):
            raise ValueError(f'{name} は {FORMAT} の {kind} に未対応')
        if kind == 'table':
            table = layout(sc)
            table.update(id=sc['id'], phrases=deepcopy(sc['phrases']))
            q['scenes'].append(highlights.attach(sc, table))
            continue
        if kind == 'process':
            result = layout(sc['headline'], deepcopy(sc['steps']))
        elif kind == 'quote':
            citation = {k: sc[k] for k in ('author', 'source', 'attribution') if k in sc}
            result = layout(sc['headline'], citation, deepcopy(sc['phrases']))
        else:
            result = pages.layout(sc, layout)
        scene = Continuation if isinstance(sc, Continuation) else dict
        view = scene(result, id=sc['id'], phrases=deepcopy(sc['phrases']))
        q['scenes'].append(highlights.attach(sc, view))
    return q
