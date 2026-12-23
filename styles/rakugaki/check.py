"""らくがき図解（rakugaki）の台本を、声を録る前に確かめる。直す所を全部ならべて返す。"""
import re

from code_as_video.tables import Table
from styles import table

from code_as_video.check import NAME, _at, _cue, _num, estimate_segments, names, orthogonal, point  # noqa: F401  土台の共通の点検

from code_as_video.cues import Continuation, timing_issues

from .scenes import NODES, PAL, SCENES, quote_data, quote_matches
from .sketch import ICONS

CROWD_MAX = 24



SIZES = ('w', 'h', 'size', 'every', 'dur', 'dx', 'dy', 'cols')   # 0 より大きい数で書く項目
TEXTS = ('id', 'kind', 'label', 'sub', 'unit', 'icon', 'fill', 'source', 'from', 'node', 'color')
FILE = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,127}')   # assets/ に置く画像の名前
BIG_SIZE, FAR = 4000, 100   # 大きさ（px）と pos（マス）の上限


def _people(q, errs):
    """person と quote の型。"""
    person, quote = q.get('person'), q.get('quote')
    if person is not None:
        if not isinstance(person, dict):
            return errs.append('person は { } にする')
        for k in ('name', 'years'):
            if k in person and not isinstance(person[k], str):
                errs.append(f'person.{k} は字にする')
        por = person.get('portrait')
        if por is not None and not (isinstance(por, dict) and (
                isinstance(por.get('file'), str) and FILE.fullmatch(por['file'])
                or isinstance(por.get('asset'), str) and NAME.fullmatch(por['asset']))):
            errs.append('person.portrait は { "asset": "assets.json の名前" } か { "file": "名前.jpg" }。名前は英数字と . - _ だけ（assets/ に置く）')
    if quote is not None:
        if not isinstance(quote, dict):
            return errs.append('quote は { } にする')
        lines = quote.get('lines')
        if lines is not None and not (isinstance(lines, list) and lines and all(isinstance(v, str) and v for v in lines)):
            errs.append('quote.lines は字の並びにする')
            lines = None
        for k in ('source', 'attribution'):
            if k in quote and not isinstance(quote[k], str):
                errs.append(f'quote.{k} は字にする')
        c = quote.get('circle')
        if c is not None and not (isinstance(c, dict) and isinstance(c.get('text'), str) and c['text'] and isinstance(c.get('note'), str)
                                  and isinstance(c.get('line'), int) and not isinstance(c['line'], bool)
                                  and lines and 0 <= c['line'] < len(lines)):
            errs.append('quote.circle は { "line": 行の番号, "text": "語", "note": "添える字" }。line は lines の中の行')


NODE_FIELDS = {
    'box': 'label sub icon img fill w h size compact slot_at _aspect _alpha',
    'stick': 'label pose h',
    'pile': 'items fill every label',
    'counter': 'to unit fill label dur',
    'chip': 'label fill size',
    'crowd': 'n cols label every h dx dy',
    'bar': 'to label unit fill w dur',
    'note': 'label to fill size bend',
    'text': 'label fill size',
    'cite': 'label source w',
    'image': 'asset src shape w h tilt label size _aspect _alpha _kind',
}
FIELDS = {
    'nodes': {'id', 'kind', 'pos', 'at'},
    'edges': set('from to at label color bend flow dash points label_pos'.split()),
    'states': set('node to at cross'.split()),
}


def shape(q):
    """video.json の型（辞書・並び・数・字）が合っているか。絵や声を作るコードは、これが通った台本だけを受け取る。"""
    if not isinstance(q, dict):
        return ['video.json の一番上は { } にする']
    errs = [f'video.json に {k} がない' for k in ('slug', 'title', 'scenes') if k not in q]
    if errs:
        return errs
    if not (isinstance(q['scenes'], list) and q['scenes'] and all(isinstance(s, dict) for s in q['scenes'])):
        return ['scenes は場面（{ }）の並びにする']
    errs = names(q)
    if errs:
        return errs
    if not isinstance(q['title'], str):
        errs.append('title は字にする')
    _people(q, errs)
    for sc in q['scenes']:
        sid = sc['id']
        if isinstance(sc, Table):
            continue
        for key in sc.keys() - {'id', 'type', 'headline', 'color', 'phrases', 'person_at', 'citation', *FIELDS}:
            errs.append(f'{sid}: 未知の項目 {key}')
        for k in ('type', 'headline', 'color'):
            if k in sc and not isinstance(sc[k], str):
                errs.append(f'{sid}: {k} は字にする')
        if 'color' in sc and isinstance(sc['color'], str) and sc['color'] not in PAL:
            errs.append(f'{sid}: color は {" / ".join(PAL)} のどれか')
        if 'citation' in sc:
            c = sc['citation']
            if (sc.get('type') != 'quote' or not isinstance(c, dict)
                    or c.keys() - {'author', 'source', 'attribution'}
                    or not all(isinstance(c.get(k), str) and c[k].strip() and len(c[k]) <= n
                               for k, n in (('author', 16), ('source', 30)))
                    or c.get('attribution', 'sourced') not in ('sourced', 'traditional')):
                errs.append(f'{sid}: citation は引用場面に著者と出典を指定する')
        if not _cue(sc.get('person_at')):
            errs.append(f'{sid}: person_at は [句の番号, "語", ずらす秒] か、秒の数にする')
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
                allowed = FIELDS[kind]
                if kind == 'nodes':
                    if not isinstance(n.get('kind'), str) or n['kind'] not in NODES:
                        errs.append(f'{w}: kind は {" / ".join(NODES)} のどれか')
                        continue
                    allowed = allowed.union(NODE_FIELDS[n['kind']].split())
                for key in n.keys() - allowed:
                    errs.append(f'{w}: 未知の項目 {key}')
                if kind == 'nodes' and not (isinstance(n.get('id'), str) and NAME.fullmatch(n['id'])):
                    errs.append(f'{w}: id は英数字と - _ の名前にする（HTML の id に入るため）')
                if kind == 'edges' and ('points' in n or 'label_pos' in n):
                    if not orthogonal(n.get('points')) or 'bend' in n:
                        errs.append(f'{w}: points は水平・垂直に結ぶ4〜6点。bend とは併用しない')
                    if ('label_pos' in n or n.get('label')) and not point(n.get('label_pos')):
                        errs.append(f'{w}: 折れ線の字には label_pos が要る')
                if 'compact' in n and not isinstance(n['compact'], bool):
                    errs.append(f'{w}: compact は true か false にする')
                if 'tilt' in n and not (_num(n['tilt']) and abs(n['tilt']) <= 360):
                    errs.append(f'{w}: tilt は -360 から 360 までの数にする')
                for k in SIZES:
                    if k in n and not (_num(n[k]) and 0 < n[k] <= BIG_SIZE):
                        errs.append(f'{w}: {k} は 0 より大きく {BIG_SIZE} までの数にする')
                if 'cols' in n and not (isinstance(n['cols'], int) and not isinstance(n['cols'], bool)):
                    errs.append(f'{w}: cols は整数にする')
                if n.get('kind') == 'cite' and _num(n.get('w', 900)) and n.get('w', 900) < 300:
                    errs.append(f'{w}: cite の w は 300 以上にする')
                for k in TEXTS:
                    if k in n and not isinstance(n[k], str):
                        errs.append(f'{w}: {k} は字にする')
                if kind != 'nodes' and 'to' in n and not isinstance(n['to'], str):
                    errs.append(f'{w}: to は字にする')
                if kind == 'nodes' and 'to' in n and n.get('kind') not in ('bar', 'counter') and not isinstance(n['to'], str):
                    errs.append(f'{w}: to は部品の名前（字）にする')
                if kind == 'nodes' and 'to' in n and n.get('kind') in ('bar', 'counter') and not (_num(n['to']) and abs(n['to']) <= 1e9):
                    errs.append(f'{w}: to は数にする（10億まで）')
                if 'pos' in n and not (isinstance(n['pos'], list) and len(n['pos']) == 2 and all(_num(v) and abs(v) <= FAR for v in n['pos'])):
                    errs.append(f'{w}: pos は [横, 縦] の数2つ（±{FAR} まで）')
                if 'bend' in n and not (_num(n['bend']) and abs(n['bend']) <= 2):
                    errs.append(f'{w}: bend は -2〜2 の数にする')
                if 'color' in n and isinstance(n['color'], str) and n['color'] not in PAL:
                    errs.append(f'{w}: color は {" / ".join(PAL)} のどれか')
                if 'items' in n and not (isinstance(n['items'], list) and all(isinstance(v, str) for v in n['items'])):
                    errs.append(f'{w}: items は字の並びにする')
                for k in ('at', 'slot_at'):
                    if not _cue(n.get(k)):
                        errs.append(f'{w}: {k} は [句の番号, "語", ずらす秒] か、秒の数にする')
    return errs


STATES = tuple(PAL) + ('dim', 'strike', 'circle', 'check')


def check(q):
    errs = shape(q)
    if errs:
        return errs
    ids = set()
    for sc in q['scenes']:
        sid = sc.get('id', '?')
        if sid in ids:
            errs.append(f'{sid}: 場面の id が重なっている')
        ids.add(sid)
        ph = sc.get('phrases') or []
        if not ph and not isinstance(sc, Continuation):
            errs.append(f'{sid}: phrases がない')
            continue
        if isinstance(sc, Table):
            continue
        if sc.get('type') not in SCENES:
            errs.append(f'{sid}: type は {" / ".join(SCENES)} のどれか')
            continue
        if not sc.get('headline'):
            errs.append(f'{sid}: headline がない')
        if sc['type'] == 'quote':
            person, quote = quote_data(q, sc)
            if not person.get('name'):
                errs.append('quote の場面があるのに person.name がない')
            for k in ('lines', 'source'):
                if not quote.get(k):
                    errs.append(f'quote.{k} がない（出典のない引用は作らない）')
            c = quote.get('circle')
            if c and c['text'] not in quote['lines'][c['line']]:
                errs.append(f'quote.circle: 「{c["text"]}」が {c["line"]} 行目にない')
            if any(k in sc for k in FIELDS):
                errs.append(f'{sid}: quote では nodes・edges・states は使えない')
            if not any(p.get('role') == 'quote' for p in ph):
                errs.append(f'{sid}: quote の場面には role が "quote" の句が要る')
            elif quote.get('lines') and not quote_matches(quote['lines'], ph):
                errs.append(f'{sid}: quote.lines と引用の句の text を行ごとにそろえる（読み方は tts に書く）')
            _at(errs, f'{sid}.person_at', sc.get('person_at'), ph)
            continue
        if 'person_at' in sc:
            errs.append(f'{sid}: person_at は quote で使う')
        nodes = {}
        for n in sc.get('nodes', []):
            w = f'{sid}.nodes.{n.get("id", "?")}'
            if 'fill' in n and n['fill'] not in PAL:
                errs.append(f'{w}: fill は {" / ".join(PAL)} のどれか')
            need = {'box': 'label', 'chip': 'label', 'note': 'label', 'text': 'label', 'cite': 'label', 'pile': 'items', 'crowd': 'n', 'bar': 'to', 'counter': 'to', 'image': 'asset'}.get(n.get('kind'))
            if need == 'asset' and ('asset' in n or 'src' in n):
                need = None
            if need and need not in n:
                errs.append(f'{w}: {n["kind"]} には {need} が要る')
            if n.get('icon') and n['icon'] not in ICONS:
                errs.append(f'{w}: icon は {" / ".join(ICONS)} のどれか')
            if n.get('kind') == 'note' and n.get('to') and n['to'] not in nodes:
                errs.append(f'{w}: to の「{n["to"]}」は、この注より前に書いた部品の名前にする')
            if 'pos' not in n:
                errs.append(f'{w}: pos がない')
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
            _at(errs, w + '.slot_at', n.get('slot_at'), ph)
            if n['id'] in nodes:
                errs.append(f'{w}: 部品の id が重なっている')
            nodes[n['id']] = n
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
    if not errs:   # 最後の確かめ: 見積もりの時刻で実際に組んでみる。ここで組めない台本は、あとの段でも組めない
        from .scenes import render_scene
        segs = {x['id']: x for x in estimate_segments(q)['slides']}
        for i, sc in enumerate(q['scenes']):
            try:
                render_scene(q, sc, segs[sc['id']], i)
            except Exception as e:   # noqa: BLE001  どんな値で落ちても、例外ではなく直す所として返す
                errs.append(f'{sc["id"]}: 組み立てられない（{type(e).__name__}: {e}）。値を確かめる')
    return errs


DENSE = 15   # 10秒あたりに出る・変わる要素の目安（手本の動画で、図を組み始める場面が約16）。届かなくても止めない


def marks(sc):
    """場面に出る・変わる要素の数。箱とその字は別に数える（手本の動画を数えたときと同じ数え方）。"""
    if isinstance(sc, Table):
        return table.marks(sc)
    if sc.get('type') != 'graph':
        return None
    m = 1   # 見出し
    for n in sc.get('nodes', []):
        k = n.get('kind')
        m += len(n['items']) if k == 'pile' else int(n['n']) if k == 'crowd' else 1
        m += sum(1 for f in ('sub', 'icon', 'img', 'slot_at') if n.get(f) is not None)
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
        d = dur.get(sc['id']) or (sc.duration if isinstance(sc, Continuation)
                                 else sum(len(p['text']) for p in sc['phrases']) / 5.5)
        out.append((sc['id'], m, round(d, 1), round(m / d * 10, 1)))
    return out


BIG = 40     # いちばん濃い場面の終わりに画面にある要素の目安（手本の動画で 40〜50）


def advice(q, seg=None):
    """見本（図を足していく解説）と比べて、要素が少ない所。数は伝わりやすさそのものではないので、止めずに知らせるだけ。"""
    rows = density(q, seg)
    out = [f'{sid}: 10秒あたり {per} 個（見本は {DENSE} 個以上）。間が狙いどおりなら、そのままでよい' for sid, _, _, per in rows if per < DENSE]
    if rows and max(m for _, m, _, _ in rows) < BIG:
        out.append(f'いちばん濃い場面が {max(m for _, m, _, _ in rows)} 個（見本は {BIG} 個以上）。図を育てる話なら、場面をまとめると厚くなる')
    return out


def graph_issues(sc, slide):
    from .scenes import layout_issues
    return layout_issues({}, sc, slide)


def quality(q, seg=None):
    """時刻と配置の誤りを文で返す（空なら合格）。seg は声の実測。なければ見積もりで判定する。"""
    from .scenes import layout_issues
    out = []
    segs = {s['id']: s for s in (seg or estimate_segments(q))['slides']}
    for i, sc in enumerate(q['scenes']):
        slide = segs[sc['id']]
        out += timing_issues(sc, slide, {'at', 'slot_at', 'person_at'})
        out += layout_issues(q, sc, slide, i)
    return out
