"""video.json を、声を録る前に確かめる。直す所を全部ならべて返す。"""
import math
import re

from .scenes import NODES, PAL, SCENES
from .sketch import ICONS

NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}')   # ファイル名と HTML の id に使う名前
CROWD_MAX = 24


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


SIZES = ('w', 'h', 'size', 'every', 'dur', 'dx', 'dy', 'cols')   # 0 より大きい数で書く項目
TEXTS = ('id', 'kind', 'label', 'sub', 'unit', 'icon', 'fill', 'to_label')


def shape(q):
    """video.json の型（辞書・並び・数・字）が合っているか。絵や声を作るコードは、これが通った台本だけを受け取る。"""
    if not isinstance(q, dict):
        return ['video.json の一番上は { } にする']
    errs = names(q) if isinstance(q.get('scenes'), list) and all(isinstance(s, dict) for s in q['scenes']) else ['scenes は場面（{ }）の並びにする']
    if errs:
        return errs
    for k in ('slug', 'title'):
        if k in q and not isinstance(q[k], str):
            errs.append(f'{k} は字にする')
    for sc in q['scenes']:
        sid = sc['id']
        for k in ('type', 'headline', 'color'):
            if k in sc and not isinstance(sc[k], str):
                errs.append(f'{sid}: {k} は字にする')
        if sc.get('color') is not None and sc.get('color') not in PAL:
            errs.append(f'{sid}: color は {" / ".join(PAL)} のどれか')
        for k in ('phrases', 'nodes', 'edges', 'states'):
            if k in sc and not (isinstance(sc[k], list) and all(isinstance(v, dict) for v in sc[k])):
                errs.append(f'{sid}: {k} は {{ }} の並びにする')
                sc = {**sc, k: []}
        for i, p in enumerate(sc.get('phrases', [])):
            if not isinstance(p.get('text'), str) or not p['text']:
                errs.append(f'{sid}.phrases[{i}]: text（字）が要る')
            for k in ('role', 'tts'):
                if k in p and not isinstance(p[k], str):
                    errs.append(f'{sid}.phrases[{i}]: {k} は字にする')
        for kind in ('nodes', 'edges', 'states'):
            for i, n in enumerate(sc.get(kind, [])):
                w = f'{sid}.{kind}[{i}]'
                for k in SIZES:
                    if k in n and not (_num(n[k]) and n[k] > 0):
                        errs.append(f'{w}: {k} は 0 より大きい数にする')
                for k in TEXTS + ('from', 'node', 'color', 'label'):
                    if k in n and n[k] is not None and not isinstance(n[k], str):
                        errs.append(f'{w}: {k} は字にする')
                if kind != 'nodes' and 'to' in n and not isinstance(n['to'], str):
                    errs.append(f'{w}: to は字にする')
                if 'bend' in n and not _num(n['bend']):
                    errs.append(f'{w}: bend は数にする')
                if n.get('color') is not None and n.get('color') not in PAL:
                    errs.append(f'{w}: color は {" / ".join(PAL)} のどれか')
                if 'items' in n and not (isinstance(n['items'], list) and all(isinstance(v, str) for v in n['items'])):
                    errs.append(f'{w}: items は字の並びにする')
                a = n.get('at')
                if isinstance(a, list) and not (a and isinstance(a[0], int) and not isinstance(a[0], bool) and (len(a) < 2 or a[1] is None or isinstance(a[1], str))
                                                and (len(a) < 3 or _num(a[2])) and len(a) <= 3):
                    errs.append(f'{w}: at は [句の番号, "語", ずらす秒] の形にする')
                elif a is not None and not isinstance(a, list) and not _num(a):
                    errs.append(f'{w}: at は [句の番号, "語", ずらす秒] か、秒の数にする')
    return errs


def names(q):
    """slug と場面の id が、ファイル名と HTML の id に使って安全な字だけか。声や絵を作る前に必ず確かめる。"""
    errs = []
    if not isinstance(q.get('slug'), str) or not NAME.fullmatch(q['slug']):
        errs.append('slug は英数字と - _ だけ（先頭は英数字、64字まで）')
    for sc in q.get('scenes') or []:
        sid = sc.get('id') if isinstance(sc, dict) else None
        if not isinstance(sid, str) or not NAME.fullmatch(sid):
            errs.append(f'場面の id「{sid}」は英数字と - _ だけ（先頭は英数字、64字まで）')
    return errs

STATES = tuple(PAL) + ('dim', 'strike', 'circle', 'check')


def _at(errs, where, spec, phrases):
    if not isinstance(spec, list):   # 型は shape が確かめている
        return
    if not 0 <= spec[0] < len(phrases):
        errs.append(f'{where}: 句の番号 {spec[0]} がない（句は {len(phrases)} 個）')
        return
    word = spec[1] if len(spec) > 1 else None
    if word and word != '$' and word not in phrases[spec[0]]['text']:
        errs.append(f'{where}: 語「{word}」が句「{phrases[spec[0]]["text"]}」にない')


def check(q):
    errs = shape(q)
    if errs:
        return errs
    for k in ('slug', 'title', 'scenes'):
        if k not in q:
            errs.append(f'video.json に {k} がない')
    if errs:
        return errs
    if any(sc.get('type') == 'quote' for sc in q['scenes']):   # 引用の場面があるときだけ、人物と引用が要る
        if not q.get('person', {}).get('name'):
            errs.append('quote の場面があるのに person.name がない')
        quote = q.get('quote') or {}
        for k in ('lines', 'source'):
            if not quote.get(k):
                errs.append(f'quote.{k} がない（出典のない引用は作らない）')
        c = quote.get('circle')
        if c and quote.get('lines') and c['text'] not in quote['lines'][c['line']]:
            errs.append(f'quote.circle: 「{c["text"]}」が {c["line"]} 行目にない')
    ids = set()
    for sc in q['scenes']:
        sid = sc.get('id', '?')
        if sid in ids:
            errs.append(f'{sid}: 場面の id が重なっている')
        ids.add(sid)
        ph = sc.get('phrases') or []
        if not ph:
            errs.append(f'{sid}: phrases がない')
            continue
        if sc.get('type') not in SCENES:
            errs.append(f'{sid}: type は {" / ".join(SCENES)} のどれか')
            continue
        if not sc.get('headline'):
            errs.append(f'{sid}: headline がない')
        if sc['type'] == 'quote':
            n = sum(1 for p in ph if p.get('role') == 'quote')
            if n == 0:
                errs.append(f'{sid}: quote の場面には role が "quote" の句が要る')
            _at(errs, f'{sid}.person_at', sc.get('person_at'), ph)
            continue
        nodes = {}
        for n in sc.get('nodes', []):
            w = f'{sid}.nodes.{n.get("id", "?")}'
            if n.get('kind') not in NODES:
                errs.append(f'{w}: kind は {" / ".join(NODES)} のどれか')
            if n.get('fill') and n['fill'] not in PAL:
                errs.append(f'{w}: fill は {" / ".join(PAL)} のどれか')
            need = {'box': 'label', 'chip': 'label', 'note': 'label', 'text': 'label', 'cite': 'label', 'pile': 'items', 'crowd': 'n', 'bar': 'to', 'counter': 'to'}.get(n.get('kind'))
            if need and need not in n:
                errs.append(f'{w}: {n["kind"]} には {need} が要る')
            if n.get('icon') and n['icon'] not in ICONS:
                errs.append(f'{w}: icon は {" / ".join(ICONS)} のどれか')
            if n.get('kind') == 'note' and n.get('to') and n['to'] not in nodes:
                errs.append(f'{w}: to の「{n["to"]}」は、この注より前に書いた部品の名前にする')
            if 'pos' not in n:
                errs.append(f'{w}: pos がない')
            elif not (isinstance(n['pos'], list) and len(n['pos']) == 2 and all(_num(v) for v in n['pos'])):
                errs.append(f'{w}: pos は [横, 縦] の数2つ')
            if n.get('kind') in ('bar', 'counter') and 'to' in n and not _num(n['to']):
                errs.append(f'{w}: to は数にする')
            if n.get('kind') == 'pile' and 'items' in n and not (isinstance(n['items'], list) and n['items']):
                errs.append(f'{w}: items は1つ以上の並び')
            if n.get('kind') == 'crowd' and 'n' in n:
                if not (isinstance(n['n'], int) and not isinstance(n['n'], bool) and 1 <= n['n'] <= CROWD_MAX):
                    errs.append(f'{w}: n は 1〜{CROWD_MAX} の整数（それより多い量は bar か counter で見せる）')
                fig = n.get('h', 120)
                if not all(_num(n.get(f, 1)) for f in ('h', 'dx', 'dy', 'cols')) or n.get('cols', 4) < 1:
                    errs.append(f'{w}: h / dx / dy / cols は数にする')
                elif n.get('dx', 84) < fig * 0.5 or n.get('dy', 150) < fig:
                    errs.append(f'{w}: 人が重なる。dx は h の半分以上、dy は h 以上にする')
            _at(errs, w, n.get('at'), ph)
            nodes[n.get('id')] = n
        for i, e in enumerate(sc.get('edges', [])):
            w = f'{sid}.edges[{i}]'
            for end in ('from', 'to'):
                if e.get(end) not in nodes:
                    errs.append(f'{w}: {end} の「{e.get(end)}」という部品がない')
            _at(errs, w, e.get('at'), ph)
        for i, s in enumerate(sc.get('states', [])):
            w = f'{sid}.states[{i}]'
            if s.get('node') not in nodes:
                errs.append(f'{w}: 「{s.get("node")}」という部品がない')
            if s.get('to') not in STATES:
                errs.append(f'{w}: to は {" / ".join(STATES)} のどれか')
            _at(errs, w, s.get('at'), ph)
    return errs


DENSE = 15   # 10秒あたりに出る・変わる要素の目安（手本の動画で、図を組み始める場面が約16）


def marks(sc):
    """場面に出る・変わる要素の数。箱とその字は別に数える（手本の動画を数えたときと同じ数え方）。"""
    if sc.get('type') != 'graph':
        return None
    m = 1   # 見出し
    for n in sc.get('nodes', []):
        k = n.get('kind')
        m += len(n['items']) if k == 'pile' else int(n['n']) if k == 'crowd' else 1
        m += sum(1 for f in ('sub', 'icon', 'slot_at') if n.get(f) is not None)
        m += 1 if n.get('label') and k not in ('chip', 'note', 'text', 'cite') else 0
    for e in sc.get('edges', []):
        m += 1 + sum(1 for f in ('label', 'flow') if e.get(f))
    return m + len(sc.get('states', []))


def density(q, seg=None):
    """場面ごとの (id, 要素の数, 秒, 10秒あたり)。seg がなければ字数から秒を見積もる（1秒に約5.5字）。"""
    dur = {s['id']: s['slide_duration'] for s in seg['slides']} if seg else {}
    out = []
    for sc in q['scenes']:
        m = marks(sc)
        if m is None:
            continue
        d = dur.get(sc['id']) or sum(len(p['text']) for p in sc['phrases']) / 5.5
        out.append((sc['id'], m, round(d, 1), round(m / d * 10, 1)))
    return out


BIG = 40     # いちばん濃い場面の終わりに画面にある要素の目安（手本の動画で 40〜50）


def estimate_segments(q):
    """声を録る前の、句の時刻の見積もり（1秒に約5.5字、句の間 0.32 秒）。"""
    slides = []
    for sc in q['scenes']:
        t, ph = 0.45, []
        for p in sc['phrases']:
            d = max(len(p['text']) / 5.5, 0.6)
            ph.append({'text': p['text'], 'role': p.get('role', 'narration'), 'offset': round(t, 3), 'duration': round(d, 3)})
            t += d + 0.32
        slides.append({'id': sc['id'], 'phrases': ph, 'slide_duration': round(t + 0.9, 3)})
    return {'provider': 'estimate', 'slides': slides}


def quality(q, seg=None):
    """合格の基準に届かない点を文で返す（空なら合格）。seg は声の実測。なければ見積もりで判定する。"""
    from .scenes import layout_issues
    out = []
    rows = density(q, seg)
    for sid, m, d, per in rows:
        if per < DENSE:
            out.append(f'{sid}: 薄い。10秒あたり {per} 個（{m} 個 / {d} 秒）。{DENSE} 以上にする')
    if rows and max(m for _, m, _, _ in rows) < BIG:
        out.append(f'いちばん濃い場面でも要素が {max(m for _, m, _, _ in rows)} 個。同じ図を育てる場面を1つ作り、{BIG} 個以上にする')
    segs = {s['id']: s for s in (seg or estimate_segments(q))['slides']}
    for i, sc in enumerate(q['scenes']):
        out += layout_issues(q, sc, segs[sc['id']], i)
    return out
