"""video.json を、声を録る前に確かめる。直す所を全部ならべて返す。"""
from .scenes import NODES, PAL, SCENES

STATES = tuple(PAL) + ('dim', 'strike', 'circle', 'check')


def _at(errs, where, spec, phrases):
    if spec is None or isinstance(spec, (int, float)):
        return
    if not isinstance(spec, list) or not spec or not isinstance(spec[0], int):
        errs.append(f'{where}: at は [句の番号, "語", ずらす秒] の形にする')
        return
    if not 0 <= spec[0] < len(phrases):
        errs.append(f'{where}: 句の番号 {spec[0]} がない（句は {len(phrases)} 個）')
        return
    word = spec[1] if len(spec) > 1 else None
    if word and word != '$' and word not in phrases[spec[0]]['text']:
        errs.append(f'{where}: 語「{word}」が句「{phrases[spec[0]]["text"]}」にない')


def check(q):
    errs = []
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
            if 'pos' not in n:
                errs.append(f'{w}: pos がない')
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
