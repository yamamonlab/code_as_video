"""組み込み2スタイルの関係表。CSS Grid と同じ寸法で、文字と表示時間を検査する。"""
import json
from html import escape
from pathlib import Path

from code_as_video.cues import seconds
from code_as_video.tables import SIDE, More

FONT_TEXT = '関係表続き始点終点行列全項目本枚目を参照再掲予告この表の番号は空欄なし範囲内すべてに接続→–／（）'


def dimensions():
    """組み込み両スタイルで同じ表を使う。各スタイルには独立した設定を渡す。"""
    return json.loads(Path(__file__).with_suffix('.json').read_text(encoding='utf-8'))


def issues(sc, seg, tokens):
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


def marks(sc):
    # 見出し、行・列の箱と文字、接続のあるセルとそのラベルを数える。束の中の元の本数は足さない。
    return (1 + 3 * (len(sc['rows']) + len(sc['columns']))
            + sum(1 + bool(v) for row in sc['rows'] for v in row['cells'] if v is not None))


def _column(c, page):
    a, b = c['first'], c['last']
    title = f'{a:02}–{b:02}' if a != b else f'{a:02}'
    label = escape(c['label']) if a == b else f'{b - a + 1}項目'
    role = '再掲' if c['home'] < page else '予告' if c['home'] > page else 'この表'
    sub = role if role == 'この表' else f'{role} {c["home"]}枚目'
    return f'<div class="mt-dest"><b>{title}</b><span>{label}</span><small>{sub}</small></div>'


def _cell(value, col, tones):
    if value is None:
        return '<div class="mt-empty"></div>'
    amount = col['last'] - col['first'] + 1
    text = escape(value) if value else '→'
    dots = '<i></i>' * amount if amount > 1 else ''
    return (f'<div class="mt-cell t{tones[value]}" data-count="{amount}">'
            f'<span>{text}</span><div class="mt-dots">{dots}</div></div>')


def render(sc, seg, tokens, colors, caption=''):
    """セルに使う文字はすべてエスケープし、座標と時刻は内部で決める。"""
    sid, cols = sc['id'], sc['columns']
    layout = dict(tokens['table'])
    layout['row'] = layout['row'] * SIDE // len(sc['rows'])
    css = ''.join(f'--mt-{k}:{v}px;' for k, v in layout.items())
    css += ''.join(f'--{k}:{v};' for k, v in colors.items())
    css += f'--mt-cols:{max(len(cols), 1)};'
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
    part = '続き' if isinstance(sc, More) else '関係表'
    info = f'始点は{sc["home"]}枚目を参照' if isinstance(sc, More) else f'全{sc["total"]}項目'
    note = '番号の範囲内すべてに接続' if any(c['first'] != c['last'] for c in cols) else '空欄は接続なし'
    return (f'<section class="slide mt" id="{sid}" data-composition-id="{sid}" data-no-timeline '
            f'data-start="{{{{START}}}}" data-duration="{{{{DUR}}}}" data-scene-type="table" '
            f'style="--scene-start:{{{{START}}}}s;--scene-dur:{{{{DUR}}}}s;{css}">'
            f'<div class="mt-title"><span>{part}</span><strong>{escape(sc["headline"])}</strong>'
            f'<div>{info}　／　この表 {sc["count"]}本</div><b>{sc["page"]:02} / {sc["pages"]:02}</b></div>'
            f'<div class="mt-body"><div class="mt-head"><div class="mt-guide">'
            f'<b>始点（行）→ 終点（列）</b><small>{note}</small></div>{heads}</div>'
            f'{"".join(body)}</div>{caption}</section>\n')
