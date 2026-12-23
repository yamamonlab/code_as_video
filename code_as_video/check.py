"""台本の点検のうち、どのスタイルにも共通の所。スタイルの点検（styles/<名前>/check.py）があれば、それも通す。
自由に描く場面（type: free）は、スタイルの点検には渡さない。

  check(q)          声を録る前に、直す所を全部ならべて返す（空なら通った）
  quality(q, seg)   配置と時刻の誤り（重なり、はみ出し、場面外の時刻）。スタイルの部品で組んだ場面だけ
  advice(q, seg)    見本と比べた目安。届かなくても止めない
  density(q, seg)   場面ごとの (id, 要素の数, 秒, 10秒あたり)
"""
import math
import re

from . import free, highlights, styles
from .cues import Continuation

NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}')   # ファイル名と HTML の id に使う名前


def _num(v):
    try:
        return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)
    except OverflowError:  # JSON の整数が float の範囲を超えた
        return False


def point(p):
    return isinstance(p, list) and len(p) == 2 and all(_num(v) and abs(v) <= 10000 for v in p)


def orthogonal(points):
    """折れ線は各区間で横か縦のどちらかだけが変わる。"""
    return (isinstance(points, list) and 4 <= len(points) <= 6 and all(map(point, points))
            and all((x == u) != (y == v) for (x, y), (u, v) in zip(points, points[1:])))


def names(q):
    """slug と場面の id が、ファイル名と HTML の id に使って安全な字だけか。"""
    errs = []
    if not isinstance(q.get('slug'), str) or not NAME.fullmatch(q['slug']):
        errs.append('slug は英数字と - _ だけ（先頭は英数字、64字まで）')
    for sc in q.get('scenes') or []:
        sid = sc.get('id') if isinstance(sc, dict) else None
        if not isinstance(sid, str) or not NAME.fullmatch(sid):
            errs.append(f'場面の id「{sid}」は英数字と - _ だけ（先頭は英数字、64字まで）')
    return errs


def _cue(spec):
    """at の形: 秒の数か、[句の番号, "語", ずらす秒]。"""
    if spec is None:
        return True
    if not isinstance(spec, list):
        return _num(spec) and abs(spec) <= 3600
    return (1 <= len(spec) <= 3 and isinstance(spec[0], int) and not isinstance(spec[0], bool)
            and (len(spec) < 2 or spec[1] is None or isinstance(spec[1], str)) and (len(spec) < 3 or (_num(spec[2]) and abs(spec[2]) <= 3600)))



def _at(errs, where, spec, phrases):
    if not isinstance(spec, list):   # 型は shape が確かめている
        return
    if not 0 <= spec[0] < len(phrases):
        errs.append(f'{where}: 句の番号 {spec[0]} がない（句は {len(phrases)} 個）')
        return
    word = spec[1] if len(spec) > 1 else None
    if word and word != '$' and word not in phrases[spec[0]]['text']:
        errs.append(f'{where}: 語「{word}」が句「{phrases[spec[0]]["text"]}」にない')



def estimate_segments(q):
    """声を録る前の、句の時刻の見積もり（1秒に約5.5字、句の間 0.32 秒）。"""
    slides = []
    for sc in q['scenes']:
        if isinstance(sc, Continuation):
            slides.append({'id': sc['id'], 'phrases': [], 'slide_duration': sc.duration})
            continue
        t, ph = 0.45, []
        for p in sc['phrases']:
            d = max(len(p['text']) / 5.5, 0.6)
            ph.append({'text': p['text'], 'role': p.get('role', 'narration'), 'offset': round(t, 3), 'duration': round(d, 3)})
            t += d + 0.32
        slides.append({'id': sc['id'], 'phrases': ph, 'slide_duration': round(t + 0.9, 3)})
    return {'provider': 'estimate', 'slides': slides}




def base(q):
    """どのスタイルでも同じ形の所: slug・title・scenes、場面の id、句。"""
    if not isinstance(q, dict):
        return ['video.json の一番上は { } にする']
    errs = [f'video.json に {k} がない' for k in ('slug', 'title', 'scenes') if k not in q]
    if errs:
        return errs
    if 'style' in q and not (isinstance(q['style'], str) and styles.NAME.fullmatch(q['style'])):
        return ['style は英小文字・数字・_ の名前にする']
    if not (isinstance(q['scenes'], list) and q['scenes'] and all(isinstance(s, dict) for s in q['scenes'])):
        return ['scenes は場面（{ }）の並びにする']
    errs = names(q)
    if not isinstance(q['title'], str):
        errs.append('title は字にする')
    if 'sources' in q and not (isinstance(q['sources'], list) and all(isinstance(s, str) for s in q['sources'])):
        errs.append('sources は字の並びにする')
    seen = set()
    for sc in q['scenes']:
        sid = sc.get('id')
        if not isinstance(sid, str):
            continue
        if sid in seen:
            errs.append(f'{sid}: 場面の id が重なっている')
        seen.add(sid)
        ph = sc.get('phrases')
        if isinstance(sc, Continuation) and ph == []:
            continue
        if not (isinstance(ph, list) and ph and all(isinstance(p, dict) and isinstance(p.get('text'), str) and p['text'] for p in ph)):
            errs.append(f'{sid}: phrases は {{ "text": "…" }} の並びにする（1つ以上）')
            continue
        for i, p in enumerate(ph):
            if q.get('style', styles.DEFAULT) in ('rakugaki', 'fuda'):
                for key in p.keys() - {'text', 'tts', 'role'}:
                    errs.append(f'{sid}.phrases[{i}]: 未知の項目 {key}')
            for k in ('tts', 'role'):
                if k in p and not isinstance(p[k], str):
                    errs.append(f'{sid}.phrases[{i}]: {k} は字にする')
    if 'canvas' in q:
        c = q['canvas']
        if not all(map(free.is_free, q['scenes'])):
            errs.append('canvas（画面の大きさ）は、全部の場面が free のときだけ変えられる')
        elif not (isinstance(c, dict) and c.keys() <= {'width', 'height', 'fps'} and all(
                isinstance(v, int) and not isinstance(v, bool) and (12 <= v <= 60 if k == 'fps' else 240 <= v <= 3840 and v % 2 == 0)
                for k, v in c.items())):
            errs.append('canvas は { "width": 1080, "height": 1920, "fps": 30 } の形にする（大きさは 240〜3840 の偶数、fps は 12〜60）')
    return errs or free.shape(q)


def shape(q):
    """名前と型とスタイル。どの命令でも、最初にこれを通す。"""
    errs = base(q)
    if errs:
        return errs
    try:
        st = styles.of(q)
    except ValueError as e:
        return [str(e)]
    q = free.styled(q)[0]
    return st.check.shape(q) if q['scenes'] and st.check and hasattr(st.check, 'shape') else []


def trial(q, render_scene):
    """見積もりの時刻で、場面を実際に組んでみる。ここで組めない台本は、あとの段でも組めない。"""
    errs = []
    segs = {x['id']: x for x in estimate_segments(q)['slides']}
    for i, sc in enumerate(q['scenes']):
        try:
            render_scene(q, sc, segs[sc['id']], i)
        except Exception as e:   # noqa: BLE001  どんな値で落ちても、例外ではなく直す所として返す
            errs.append(f'{sc["id"]}: 組み立てられない（{type(e).__name__}: {e}）。値を確かめる')
    return errs


def check(q):
    errs = base(q)
    if errs:
        return errs
    try:
        st = styles.of(q)
    except ValueError as e:
        return [str(e)]
    q = free.styled(q)[0]
    if not q['scenes']:
        return []
    if st.check and hasattr(st.check, 'check'):
        return st.check.check(q)
    return trial(q, st.render_scene)


def quality(q, seg=None):
    st = styles.of(q)
    q, seg = free.styled(q, seg)
    if any(hasattr(sc, 'highlights') for sc in q['scenes']):
        errors = highlights.issues(q, seg or estimate_segments(q))
        if errors:
            return errors
    return st.check.quality(q, seg) if q['scenes'] and st.check and hasattr(st.check, 'quality') else []


def advice(q, seg=None):
    st = styles.of(q)
    q, seg = free.styled(q, seg)
    return st.check.advice(q, seg) if q['scenes'] and st.check and hasattr(st.check, 'advice') else []


def density(q, seg=None):
    st = styles.of(q)
    q, seg = free.styled(q, seg)
    return st.check.density(q, seg) if q['scenes'] and st.check and hasattr(st.check, 'density') else []


def has_quality(q):
    return callable(getattr(styles.of(q).check, 'quality', None))
