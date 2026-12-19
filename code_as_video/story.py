"""共通台本を読み、読み上げ順を確定してから各スタイルに配置を任せる。"""
from copy import deepcopy

from . import check, styles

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


def _scene(sc, index):
    path = f'scenes[{index}]'
    _fields(sc, path, 'id type headline steps')
    if sc.get('type') != 'process':
        raise ValueError(f'{path}.type: process を指定する')
    _text(sc, path, 'headline', 18)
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
            for field, limit in [('label', 6), ('detail', 11), ('text', 40), ('tts', None)]:
                if field != 'tts' or field in part:
                    _text(part, f'{where}.{key}', field, limit)
            phrases.append({k: part[k] for k in ('text', 'tts') if k in part})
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
    return q


def project(story, name):
    """スタイルが決めるのは絵だけ。場面の順序、ID、読み上げは両方で同じ。"""
    st = styles.load(name)
    layout = getattr(st.scenes, 'layout_process', None)
    if not callable(layout):
        raise ValueError(f'{name} は {FORMAT} の process に未対応')
    q = {k: v for k, v in story.items() if k not in ('format', 'scenes')}
    q['style'] = st.name
    q['scenes'] = [dict(layout(sc['headline'], deepcopy(sc['steps'])),
                        id=sc['id'], phrases=deepcopy(sc['phrases'])) for sc in story['scenes']]
    return q
