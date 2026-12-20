"""組み込み2スタイルの関係表。CSS Grid と同じ寸法で、文字と表示時間を検査する。"""
import json
from html import escape
from itertools import groupby
from pathlib import Path

from code_as_video.cues import seconds

from . import highlights
from code_as_video.tables import SIDE, More, Wide

FONT_TEXT = '関係表続き始点終点行列上段下段名前補足同じ番号の空欄送先全項目本枚目を参照再掲予告この表の番号は空欄なし範囲内すべてに接続→–／（）'


def dimensions():
    """組み込み両スタイルで同じ表を使う。各スタイルには独立した設定を渡す。"""
    return json.loads(Path(__file__).with_suffix('.json').read_text(encoding='utf-8'))


def issues(sc, seg, tokens):
    if isinstance(sc, Wide):
        return _wide_issues(sc, seg, tokens['table']['wide'], tokens['canvas'])
    t, canvas = tokens['table'], tokens['canvas']
    size = t['text']
    available = canvas['width'] - t['margin'] * 2 - t['source']
    n = len(sc['columns'])
    if not 1 <= len(sc['rows']) <= SIDE or n > SIDE or min(size, t['value'], t['heading']) < 28:
        return [f'{sc["id"]}: 関係表は8行8列まで、文字は28px以上にする']
    if (t['top'] + t['header'] + len(sc['rows']) * t['row'] > canvas['height'] - t['foot']
            or 2 * size * 1.35 + t['gap'] > t['row'] or 3 * size * 1.35 + t['gap'] > t['header']
            or len(sc['headline']) * t['heading'] > canvas['width'] * .56):
        return [f'{sc["id"]}: 関係表が画面に収まらない']
    col_width = available / max(n, 1) - t['gap']
    if any(max(len(c['label']), 6) * size > col_width for c in sc['columns']):
        return [f'{sc["id"]}: 終点名が列に収まらない']
    count = 0
    for row in sc['rows']:
        if max(len(row['detail']), len(row['label']) + 4) * size + t['gap'] > t['source']:
            return [f'{sc["id"]}: 始点名や補足が行に収まらない']
        if len(row['cells']) != n or any(len(v) * t['value'] > col_width for v in row['cells'] if v):
            return [f'{sc["id"]}: 関係のラベルが列に収まらない']
        when = seconds(row['at'], seg['phrases'])
        if not 0 <= when <= seg['slide_duration'] - .6:
            return [f'{sc["id"]}: 行を表示する時間が足りない']
        count += sum(c['last'] - c['first'] + 1 for c, v in zip(sc['columns'], row['cells']) if v is not None)
    if count != sc['count']:
        return [f'{sc["id"]}: 表の接続数が矢印と合わない']
    return []


def _bands(sc):
    cut = sc['break_at']
    return (slice(0, cut), slice(cut, len(sc['columns'])))


def _homes(cols):
    for home, group in groupby(cols, key=lambda c: c['home']):
        yield home, list(group)


def _wide_issues(sc, seg, t, canvas):
    size, rows = t['text'], sc['rows']
    width = canvas['width'] - 2 * t['margin']
    height = t['top'] + 2 * (t['header'] + SIDE * t['row']) + t['gutter']
    if (not 1 <= len(rows) <= SIDE or min(size, t['heading'], t['value']) < 28
            or t['source'] < 12 * size + t['gap'] or t['top'] < 1.5 * t['heading'] + 4
            or height > canvas['height'] - t['foot'] or t['header'] < 2.7 * size + t['gap'] + 4
            or max(size, t['value']) * 1.35 + t['gap'] + 2 > t['row']
            or t['heading'] * len(sc['headline']) > width * .5):
        return [f'{sc["id"]}: 2段の関係表の高さ、題または文字サイズを確認する']
    for band in _bands(sc):
        cols = sc['columns'][band]
        if not 1 <= len(cols) <= 16 or any(c['first'] != c['last'] for c in cols):
            return [f'{sc["id"]}: 各段の終点は1列1件、16列までにする']
        step = (width - t['source']) / len(cols)
        if (step - t['gap'] - 4 < max(2 * size, 3 * t['value'])
                or any(len(group) * step < 13 * size for _, group in _homes(cols))):
            return [f'{sc["id"]}: 終点番号、参照先またはラベルが列に収まらない']
    count = 0
    for row in rows:
        if (max(len(row['label']), len(row['detail'])) + 2) * size + t['gap'] + 10 > t['source']:
            return [f'{sc["id"]}: 番号と始点の名前や補足が行に収まらない']
        if len(row['cells']) != len(sc['columns']) or any(len(v) > 3 for v in row['cells'] if v):
            return [f'{sc["id"]}: 接続ラベルの字数か列数が合わない']
        if not 0 <= seconds(row['at'], seg['phrases']) <= seg['slide_duration'] - .6:
            return [f'{sc["id"]}: 上下の行を表示する時間が足りない']
        count += sum(v is not None for v in row['cells'])
    if not count or count != sc['count']:
        return [f'{sc["id"]}: 2段の表の接続数が矢印と合わない']
    return []


def marks(sc):
    # 見出し、行・列の箱と文字、接続のあるセルとそのラベルを数える。束の中の元の本数は足さない。
    rows, columns = len(sc['rows']), len(sc['columns'])
    heads = 4 * rows + 2 * columns if isinstance(sc, Wide) else 3 * (rows + columns)
    return 1 + heads + sum(1 + bool(v) for row in sc['rows'] for v in row['cells'] if v is not None)


def _reference(home, page):
    if home == page:
        return 'この表'
    return ('再掲' if home < page else '予告') + f' {home}枚目'


def _column(c, page):
    a, b = c['first'], c['last']
    title = f'{a:02}–{b:02}' if a != b else f'{a:02}'
    label = escape(c['label']) if a == b else f'{b - a + 1}項目'
    sub = _reference(c['home'], page)
    return f'<div class="mt-dest"><b>{title}</b><span>{label}</span><small>{sub}</small></div>'


def _cell(value, col, tones):
    if value is None:
        return '<div class="mt-empty"></div>'
    amount = col['last'] - col['first'] + 1
    text = escape(value) if value else '→'
    dots = '<i></i>' * amount if amount > 1 else ''
    return (f'<div class="mt-cell t{tones[value]}" data-count="{amount}">'
            f'<span>{text}</span><div class="mt-dots">{dots}</div></div>')


def _band(sc, seg, band, lower):
    cols = sc['columns'][band]
    guide = '下段　始点の補足' if lower else '上段　始点の名前'
    headers = []
    for home, group in _homes(cols):
        numbers = ''.join(f'<b data-to="{c["first"]}">{c["first"]:02}</b>' for c in group)
        titles = f'終点 {group[0]["first"]:02}–{group[-1]["last"]:02}　{_reference(home, sc["page"])}'
        headers.append(f'<div class="mt-dest" style="grid-column:span {len(group)}">'
                       f'<strong>{titles}</strong><div>{numbers}</div></div>')
    rows = []
    for row in sc['rows']:
        at = seconds(row['at'], seg['phrases'])
        name = escape(row['detail' if lower else 'label'])
        cells = []
        for i, v in enumerate(row['cells'][band]):
            if v is None:
                cells.append('<div class="mt-empty"></div>')
            else:
                # 4列ごとに地色を切り替える。ラベルを色に置き換えない。
                tone = (0, 3, 1, 2)[i // 4]
                cells.append(f'<div class="mt-cell t{tone}" data-count="1">{escape(v) or "→"}</div>')
        rows.append(f'<div class="mt-row" data-number="{row["number"]:02}" '
                    f'style="--at:calc(var(--scene-start) + {at:.3f}s)">'
                    f'<div class="mt-from"><b>{row["number"]:02}</b><span>{name}</span></div>'
                    f'{"".join(cells)}</div>')
    return (f'<div class="mt-band" style="--mt-cols:{len(cols)}"><div class="mt-head">'
            f'<div class="mt-guide"><b>{guide}</b><small>行 → 列　空欄は接続なし</small></div>'
            f'{"".join(headers)}</div>{"".join(rows)}</div>')


def _normal(sc, seg, cols):
    tones = {label: i % 4 for i, label in enumerate(sc["tones"])}
    body = []
    for row in sc['rows']:
        start = seconds(row['at'], seg['phrases'])
        cells = ''.join(_cell(value, col, tones) for value, col in zip(row['cells'], cols))
        name = f'{row["number"]:02} {escape(row["label"])}'
        body.append(f'<div class="mt-row" data-number="{row["number"]:02}" style="--at:calc(var(--scene-start) + {start:.3f}s)">'
                    f'<div class="mt-from"><b>{name}</b><small>{escape(row["detail"])}</small></div>'
                    f'{cells or "<div class=mt-empty>接続なし</div>"}</div>')
    heads = ''.join(_column(c, sc['page']) for c in cols)
    note = '番号の範囲内すべてに接続' if any(c['first'] != c['last'] for c in cols) else '空欄は接続なし'
    return (f'<div class="mt-head"><div class="mt-guide"><b>始点（行）→ 終点（列）</b>'
            f'<small>{note}</small></div>{heads}</div>{"".join(body)}')


def render(sc, seg, tokens, colors, caption=''):
    """セルに使う文字はすべてエスケープし、座標と時刻は内部で決める。"""
    sid, cols = sc['id'], sc['columns']
    wide = isinstance(sc, Wide)
    layout = dict(tokens['table']['wide'] if wide else tokens['table'])
    layout.pop('wide', None)
    if wide:
        body = ''.join(_band(sc, seg, band, i) for i, band in enumerate(_bands(sc)))
    else:
        body = _normal(sc, seg, cols)
    layout['row'] = layout['row'] * SIDE // len(sc['rows'])
    css = ''.join(f'--mt-{k}:{v}px;' for k, v in layout.items())
    css += ''.join(f'--{k}:{v};' for k, v in colors.items())
    css += f'--mt-cols:{max(len(cols), 1)};'
    part = '続き' if isinstance(sc, More) else '関係表'
    info = f'始点は{sc["home"]}枚目を参照' if isinstance(sc, More) else f'全{sc["total"]}項目'
    extra = ' mt-wide' if wide else ''
    if hasattr(sc, 'highlights'):
        extra += ' mt-guided'
        if seg['phrases'] and caption:
            extra += ' mt-speaking'
        body += highlights.table(sc, seg)
    return (f'<section class="slide mt{extra}" id="{sid}" data-composition-id="{sid}" data-no-timeline '
            f'data-start="{{{{START}}}}" data-duration="{{{{DUR}}}}" data-scene-type="table" '
            f'style="--scene-start:{{{{START}}}}s;--scene-dur:{{{{DUR}}}}s;{css}">'
            f'<div class="mt-title"><span>{part}</span><strong>{escape(sc["headline"])}</strong>'
            f'<div>{info}　／　この表 {sc["count"]}本</div><b>{sc["page"]:02} / {sc["pages"]:02}</b></div>'
            f'<div class="mt-body">{body}</div>{caption}</section>\n')
