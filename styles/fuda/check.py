"""札ならべ図解（fuda）の台本を、声を録る前に確かめる。

型（数・字・並び）と、部品の種類、出る時刻を確かめたあと、見積もりの時刻で実際に組んでみる。
HTML に入る値は、字なら組むときに置き換え、数・名前はここで形を決めて、組む前に止める。
合格の基準（密度など）は、まだ無い（quality は空を返す）。
"""
import re

from code_as_video.check import _at, _cue, _num, trial

from .scenes import ITEMS, render_scene

GROUNDS = ('paper', 'ink', 'accent')
ENUMS = {'shape': ('sticker', 'circle', 'plain', 'frame'), 'enter': ('pop', 'rise', 'in'), 'anchor': ('left', 'right', 'center'),
         'state': ('accent', 'gray', 'pale')}   # state は札の class に入るので、fuda.css にある色だけ
NUMS = ('x', 'y', 'w', 'h', 'cx', 'size', 'tilt', 'dur', 'inset', 'img_h', 'img_w', 'caption_size', 'pct', 'bend', 'bar_x',
        'accent_first', 'max_h', 'row_h', 'stagger', 'small', 'dx', 'dy')
CUES = ('at', 'out', 'bar_at', 'step_at')
TEXTS = ('text', 'label', 'caption', 'sub', 'note', 'step', 'accent')
REFS = ('id', 'card', 'cand', 'row', 'asset')
LIMIT = 10000
NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,127}')   # 部品の名前（列の札は「列.札」）


def _walk(errs, where, v, ph):
    if isinstance(v, list):
        for i, x in enumerate(v):
            _walk(errs, f'{where}[{i}]', x, ph)
        return
    if not isinstance(v, dict):
        if not (v is None or isinstance(v, (str, bool)) or _num(v) and abs(v) <= LIMIT):
            errs.append(f'{where}: 値は字か数にする（数は ±{LIMIT} まで）')
        return
    for k, x in v.items():
        w = f'{where}.{k}'
        if k in NUMS and not (_num(x) and abs(x) <= LIMIT):
            errs.append(f'{w}: 数にする')
        elif k in CUES:
            if x == 'start':   # 場面の頭からある（前の盤から持ち越した物）
                continue
            if not _cue(x):
                errs.append(f'{w}: [句の番号, "語", ずらす秒] か、秒の数にする')
            elif ph is not None:
                _at(errs, w, x, ph)
        elif k in TEXTS and not isinstance(x, (str, int, float)):
            errs.append(f'{w}: 字にする')
        elif k in REFS and not (isinstance(x, str) and NAME.fullmatch(x)):
            errs.append(f'{w}: 英数字と - _ の名前にする')
        elif k in ENUMS and x not in ENUMS[k]:
            errs.append(f'{w}: {" / ".join(ENUMS[k])} のどれか')
        elif k == 'type' and isinstance(v.get('type'), str) and where.endswith(']') and '.items[' in where and x not in ITEMS:
            errs.append(f'{w}: type は {" / ".join(ITEMS)} のどれか')
        elif k in ('from', 'to') and isinstance(x, list) and x and all(isinstance(n, dict) for n in x):
            _walk(errs, w, x, ph)   # arcs の to: 弧の並び
        elif k in ('from', 'to') and not (isinstance(x, str) and NAME.fullmatch(x)
                                          or isinstance(x, list) and 2 <= len(x) <= 3 and all(_num(n) and abs(n) <= LIMIT for n in x)):
            errs.append(f'{w}: 部品の名前か、数の並び [横, 縦] にする')
        elif k == 'box' and not (isinstance(x, list) and len(x) == 4 and all(_num(n) and -1 <= n <= 2 for n in x)):
            errs.append(f'{w}: [x, y, w, h]（画像の中の 0〜1）にする')
        elif k in ('img', 'src') and not (isinstance(x, str) and x):
            errs.append(f'{w}: 画像の名前か、assets/ の道筋にする')
        else:
            _walk(errs, w, x, ph)


def check(q):
    errs = []
    for sc in q['scenes']:
        sid = sc['id']
        if sc.get('ground', 'paper') not in GROUNDS:
            errs.append(f'{sid}: ground は {" / ".join(GROUNDS)} のどれか')
        items = sc.get('items')
        if not (isinstance(items, list) and all(isinstance(it, dict) for it in items)):
            errs.append(f'{sid}: items は部品（{{ }}）の並びにする')
            continue
        for i, it in enumerate(items):
            if it.get('type') not in ITEMS:
                errs.append(f'{sid}.items[{i}]: type は {" / ".join(ITEMS)} のどれか')
        _walk(errs, sid, {k: v for k, v in sc.items() if k not in ('id', 'phrases')}, sc['phrases'])
    return errs or trial(q, render_scene)
