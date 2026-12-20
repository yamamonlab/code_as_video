"""句から場面内の秒を求める。描画と品質検査で同じ計算を使う。"""


class Continuation(dict):
    """自動分割した図の続き。入力JSONの空の句と区別し、音声合成をせずに見せる。"""
    duration = 2.8


def continuation_arrow(index):
    return round(.4 + .13 * index, 2)


def seconds(spec, phrases, default=None):
    if spec is None:
        return default
    if spec == 'start':
        return None
    if isinstance(spec, (int, float)):
        return float(spec)
    p = phrases[spec[0]]
    t = p['offset']
    word = spec[1] if len(spec) > 1 else None
    if word == '$':
        t += p['duration']
    elif word:
        t += p['duration'] * p['text'].index(word) / len(p['text'])
    return t + (spec[2] if len(spec) > 2 else 0)


def timing_issues(scene, slide, keys):
    """形式と参照先を確認した台本で、入退場が場面内にあるか調べる。"""
    errors = []
    duration = slide['slide_duration']

    def walk(value, path):
        if isinstance(value, list):
            for i, child in enumerate(value):
                walk(child, f'{path}[{i}]')
        elif isinstance(value, dict):
            times = {}
            for k, child in value.items():
                if k == 'phrases':
                    continue
                if k not in keys:
                    walk(child, f'{path}.{k}')
                    continue
                t = seconds(child, slide['phrases'])
                if t is None:
                    continue
                times[k] = t
                if not 0 <= t < duration:
                    errors.append(f'{path}.{k}: 時刻 {t:.2f} 秒が場面外（長さ {duration:.2f} 秒）')
            for end in ('out', 'until'):
                if end in times and times[end] <= times.get('at', 0):
                    errors.append(f'{path}.{end}: 終わる時刻は開始より後にする')
            if 'slot_at' in times and times['slot_at'] >= times.get('at', 0.2):
                errors.append(f'{path}.slot_at: 空き枠の時刻は部品の登場より前にする')

    walk(scene, scene['id'])
    return errors
