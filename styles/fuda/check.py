"""札ならべ図解（fuda）の台本を、声を録る前に確かめる。

型（数・字・並び）と、部品の種類、出る時刻を確かめたあと、見積もりの時刻で実際に組んでみる。
HTML に入る値は、字なら組むときに置き換え、数・名前はここで形を決めて、組む前に止める。
品質検査は文字サイズ、表示時間、部品の収まりと重なりを調べる。
"""
import re

from code_as_video.tables import Table
from styles import table

from code_as_video import routes
from code_as_video.check import _at, _cue, _num, estimate_segments, orthogonal, trial
from code_as_video.cues import timing_issues

from .scenes import H, ITEMS, TOKENS, W, Board, layout, render_scene

GROUNDS = ('paper', 'ink', 'accent')
ENUMS = {'shape': ('sticker', 'circle', 'plain', 'frame'), 'enter': ('pop', 'rise', 'in'), 'anchor': ('left', 'right', 'center'),
         'state': ('accent', 'gray', 'pale')}   # state は札の class に入るので、fuda.css にある色だけ
NUMS = ('x', 'y', 'w', 'h', 'cx', 'size', 'tilt', 'dur', 'inset', 'img_h', 'img_w', 'caption_size', 'pct', 'bend', 'bar_x',
        'accent_first', 'max_h', 'row_h', 'stagger', 'dx', 'dy')
CUES = ('at', 'out', 'bar_at', 'step_at', 'until')
TEXTS = ('text', 'small', 'label', 'caption', 'sub', 'note', 'step', 'accent')
REFS = ('id', 'card', 'cand', 'row', 'asset')
FIELDS = {
    'scene': 'ground step step_at items',
    'row': 'y cx size cards states',
    'panel': 'x y w h size row_h cands bar_x bars bar_at stagger win note',
    'image': 'x y w h asset src shape tilt zoom marks caption caption_size enter _aspect _alpha _kind',
    'logo': 'x y w h asset src label size img_h inset _aspect _alpha _kind',
    'box': 'x y w h label small size',
    'fly': 'from to text size',
    'arcs': 'from to max_h',
    'arrow': 'from to bend accent via',
    'word': 'x y size text anchor',
    'pill': 'x y size text to',
    'big': 'cx y size text accent_first',
    'lead': 'cx y size text',
    'mini': 'x y w h num text size',
    'num': 'x y size text accent',
    'cards': 'id text img img_w sub at out _aspect _alpha',
    'states': 'card state at until',
    'cands': 'id text img img_w at pct _aspect _alpha',
    'win': 'cand at',
    'to': 'card at w lift accent',
    'zoom': 'at to dur',
    'marks': 'at box',
}
LIMIT = 10000
NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,127}')   # 部品の名前（列の札は「列.札」）


def _walk(errs, where, v, ph, group="scene"):
    if isinstance(v, list):
        for i, x in enumerate(v):
            _walk(errs, f'{where}[{i}]', x, ph, group)
        return
    if not isinstance(v, dict):
        if not (v is None or isinstance(v, (str, bool)) or _num(v) and abs(v) <= LIMIT):
            errs.append(f'{where}: 値は字か数にする（数は ±{LIMIT} まで）')
        return
    if group == 'items':
        ty = v.get('type')
        if not isinstance(ty, str) or ty not in ITEMS:
            errs.append(f'{where}: type は {" / ".join(ITEMS)} のどれか')
            return
        allowed = {'type', 'id', 'out', *FIELDS[ty].split()}
        if ty != 'arcs':
            allowed.add('at')
    else:
        allowed = set(FIELDS.get(group, '').split())
    for k, x in v.items():
        w = f'{where}.{k}'
        if k not in allowed:
            errs.append(f'{w}: 未知の項目')
        elif k == 'via':
            if not isinstance(x, list) or not orthogonal([v.get('from'), *x, v.get('to')]) or 'bend' in v:
                errs.append(f'{w}: 矢印の途中に水平・垂直に結ぶ2〜4点を指定する。bend とは併用しない')
        elif k in NUMS and not (_num(x) and abs(x) <= LIMIT):
            errs.append(f'{w}: 数にする')
        elif k in ('size', 'w', 'h', 'caption_size', 'img_w', 'img_h', 'row_h', 'dur') and x <= 0:
            errs.append(f'{w}: 正の数にする')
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
        elif k in ('from', 'to') and isinstance(x, list) and x and all(isinstance(n, dict) for n in x):
            _walk(errs, w, x, ph, k)   # arcs の to: 弧の並び
        elif k in ('from', 'to') and not (isinstance(x, str) and NAME.fullmatch(x)
                                          or isinstance(x, list) and 2 <= len(x) <= 3 and all(_num(n) and abs(n) <= LIMIT for n in x)):
            errs.append(f'{w}: 部品の名前か、数の並び [横, 縦] にする')
        elif k == 'box' and not (isinstance(x, list) and len(x) == 4 and all(_num(n) and -1 <= n <= 2 for n in x)):
            errs.append(f'{w}: [x, y, w, h]（画像の中の 0〜1）にする')
        elif k in ('img', 'src') and not (isinstance(x, str) and x):
            errs.append(f'{w}: 画像の名前か、assets/ の道筋にする')
        else:
            _walk(errs, w, x, ph, k)


def check(q):
    errs = []
    for sc in q['scenes']:
        sid = sc['id']
        if isinstance(sc, Table):
            continue
        if sc.get('ground', 'paper') not in GROUNDS:
            errs.append(f'{sid}: ground は {" / ".join(GROUNDS)} のどれか')
        items = sc.get('items')
        if not (isinstance(items, list) and all(isinstance(it, dict) for it in items)):
            errs.append(f'{sid}: items は部品（{{ }}）の並びにする')
            continue
        if not items:
            errs.append(f'{sid}: items に部品がない')
        ids = set()
        for i, it in enumerate(items):
            if 'id' in it and isinstance(it['id'], str):
                if it['id'] in ids:
                    errs.append(f'{sid}.items[{i}]: id が重なっている')
                ids.add(it['id'])
        _walk(errs, sid, {k: v for k, v in sc.items() if k not in ('id', 'phrases')}, sc['phrases'])
    if errs:
        return errs
    for sc in q['scenes']:
        if isinstance(sc, Table):
            continue
        for i, item in enumerate(sc['items']):
            where = f"{sc['id']}.items[{i}]"
            if item['type'] not in ('row', 'panel'):
                continue
            children = item.get('cards' if item['type'] == 'row' else 'cands')
            if not isinstance(children, list) or not children or not all(isinstance(c, dict) and 'id' in c for c in children):
                errs.append(f'{where}: 札には id が要る')
                continue
            ids = {c['id'] for c in children}
            if len(ids) != len(children):
                errs.append(f'{where}: 札の id が重なっている')
            states = item.get('states', [])
            if not isinstance(states, list) or any(not isinstance(s, dict) or s.get('card') not in ids for s in states):
                errs.append(f'{where}: states の card がない')
            win = item.get('win')
            if win is not None and (not isinstance(win, dict) or win.get('cand') not in ids):
                errs.append(f'{where}: win の cand がない')
    return errs or trial(q, render_scene)


class _Layout(Board):
    """描画と同じ寸法を採取する。パネルの内側や飛ぶ途中の札は意図して重なる。"""

    def put(self, x, y, w, h, inner, t=None, out=None, **kwargs):
        self.parts.append((x, y, w, h, t or 0, self.dur if out is None else out))

    def regions(self, item):
        self.parts = []
        ITEMS[item['type']](self, item)
        if item['type'] == 'row':
            # 同時に出る札だけを中央に寄せた各時点の配置を使う。
            layouts, widths, span, height = self.row_layouts
            for (start, positions), (end, _) in zip(layouts, layouts[1:] + [(self.dur, {})]):
                for key, x in positions.items():
                    stop = span[key][1]
                    if max(0, start) < end and (stop is None or stop > max(0, start)):
                        yield x, item['y'], widths[key], height, max(0, start), min(end, stop if stop is not None else end)
        elif self.parts and item['type'] != 'fly':
            yield self.parts[0]


def graph_issues(sc, slide):
    if isinstance(sc, Table):
        return table.issues(sc, slide, TOKENS)
    b = _Layout(sc['id'], slide['phrases'], slide['slide_duration'])
    layout(b, sc['items'])
    regions, errors, paths = [], [], []
    for i, item in enumerate(sc['items']):
        name = f"{sc['id']}.items[{i}]"
        for key in ('size', 'caption_size'):
            if key in item and item[key] < 28:
                errors.append(f'{name}.{key}: 文字は28px以上にする')
        if item['type'] == 'arrow':
            points = [item['from'], *item.get('via', []), item['to']]
            if 'via' in item:
                end = b.at(item.get('out'))
                paths.append((name, points, b.at(item['at']) or 0, b.dur if end is None else end))
            if any(not (0 <= x <= W and 0 <= y <= H) for x, y in points):
                errors.append(f'{name}: 矢印が画面外にある')
        for x, y, w, h, start, end in b.regions(item):
            if x < 0 or y < 0 or x + w > W or y + h > H:
                errors.append(f'{name}: 画面に収まらない')
            for other, left, top, right, bottom, a, z in regions:
                if other != name and start < z and a < end and x < right and left < x + w and y < bottom and top < y + h:
                    errors.append(f'{name}: {other} と重なっている')
            regions.append((name, x, y, x + w, y + h, start, end))
        if item['type'] == 'row':
            for key, (start, end) in b.row_layouts[2].items():
                if end is not None and end <= max(0, start):
                    errors.append(f'{name}.{key}: 札を表示する時間がない')
    for name, points, start, end in paths:
        for other, left, top, right, bottom, a, z in regions:
            if start < z and a < end and routes.hits(points, (left, top, right, bottom)):
                errors.append(f'{name}: 折れ線が {other} を横切っている')
    return list(dict.fromkeys(errors))


def quality(q, seg=None):
    errors = []
    for sc, slide in zip(q['scenes'], (seg or estimate_segments(q))['slides']):
        errors += timing_issues(sc, slide, CUES)
        errors += graph_issues(sc, slide)
    return errors
