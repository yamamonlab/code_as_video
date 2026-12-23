"""声を録る前に人が読む台本（script.md）を書く。"""
from html import escape

from . import assets, connections, free


def _graph_rows(sc, table):
    labels, rows = {}, []
    for n in sc['nodes']:
        key, label, detail = n['id'], escape(n['label']), escape(n['detail'])
        ref = sc.get('references', {}).get(key)
        labels[key] = escape(connections.label(n, ref))
        if not ref:
            rows.append(f'{label}（{detail}）')
            continue
        page, home = sc['page'], ref['home']
        if page == home:
            rows.append(f'{labels[key]}（{detail}）')
            if len(ref['shown']) == 1:
                continue
            before = '、'.join(str(p) for p in ref['shown'] if p < page) or '—'
            after = '、'.join(str(p) for p in ref['shown'] if p > page) or '—'
            title = labels[key].replace('|', r'\|')
            table.append(f'| {sc["id"]} | {title} | {before} | {home} | {after} |')
        else:
            rows.append(f'{connections.role(ref, page)}・{label}（{ref["number"]:02}、{home}枚目で説明）')
    last = None
    for mark in sc.get('highlights', []):
        if 'pos' in mark and mark['cue'] != last:
            last = mark['cue']
            rows.append(f'第{last + 1}句の強調順')
        if 'node' in mark:
            rows.append('強調：' + labels[mark['node']])
        else:
            part = 'マス' if 'col' in mark else '矢印'
            rows.append(f'強調（{part}）：{labels[mark["from"]]} → {labels[mark["to"]]}')
    for edge in sc['edges']:
        verb = f' ─ {escape(edge["label"])}' if 'label' in edge else ''
        rows.append(f'{labels[edge["from"]]}{verb} → {labels[edge["to"]]}')
    return '<br>'.join(rows).replace('|', r'\|')


def write(q, path):
    out = [f'# {q["title"]}', '']
    quote = q.get('quote')
    if quote:
        kind = '伝（本人の言葉と確かめられていない）' if quote.get('attribution') == 'traditional' else '出典あり'
        out += [f'- 人物: {q["person"]["name"]}（{q["person"].get("years", "")}）',
                f'- 引用: {" / ".join(quote["lines"])}',
                f'- 出典: {quote["source"]}',
                f'- 扱い: {kind}', '']
    if q.get('sources'):
        out += ['- 根拠: ' + '、'.join(q['sources']), '']
    out += ['| 場面 | 型 | 見出し | 読み上げ | 画面に出るもの |', '|---|---|---|---|---|']
    connections_table = []
    for sc in q['scenes']:
        lines = []
        for p in sc['phrases']:
            line = '「' + p['text'] + '」' if p.get('role') == 'quote' else p['text']
            if 'tts' in p and p['tts'] != p['text']:
                line += f'<br>（読み：{p["tts"]}）'
            lines.append(line.replace('|', r'\|').replace('\n', '<br>'))
        said = '<br>'.join(lines) or '図の続き（読み上げなし）'
        kind = 'free' if free.is_free(sc) else sc.get('type') or q.get('style', 'graph')
        if kind == 'free':
            shown = sc['shows'].replace('|', r'\|').replace('\n', '<br>')
        elif kind == 'process':
            shown = '<br>'.join(' → '.join(f'{part["label"]}（{part["detail"]}）' for part in (step['action'], step['result']))
                                for step in sc['steps']).replace('|', r'\|')
        elif kind == 'quote' and 'author' in sc:
            prefix = '伝・' if sc.get('attribution') == 'traditional' else ''
            shown = f'{prefix}{sc["author"]}（出典：{sc["source"]}）'.replace('|', r'\|')
        elif kind == 'quote':
            shown = '人物、引用の札、出典'
        elif kind == 'graph' and ('layers' in sc or 'columns' in sc):
            shown = _graph_rows(sc, connections_table)
            if 'columns' in sc:
                kind = '関係表'
                if 'break_at' in sc:
                    kind = '2段の関係表'
                    cols, cut = sc['columns'], sc['break_at']
                    numbers = [sc['references'][c[0]]['number'] for c in cols]
                    shown = (f'上段の終点 {numbers[0]:02}–{numbers[cut-1]:02}、'
                             f'下段の終点 {numbers[cut]:02}–{numbers[-1]:02}<br>' + shown)
                shown = f'{sc["page"]}/{sc["pages"]}（行が始点、列が終点）<br>' + shown
        else:   # graph の nodes か、ほかのスタイルの items
            shown = '、'.join(str(n.get('label') or n.get('text') or n.get('caption') or n.get('asset') or n.get('kind') or n.get('type'))
                             for n in sc.get('nodes', sc.get('items', [])))
        heading = sc.get('headline', '').replace('|', r'\|')
        if kind == 'fuda':
            heading = next((it.get('text', '') for it in sc.get('items', []) if it.get('type') in ('word', 'big')), '')
        out.append(f'| {sc["id"]} | {kind} | {heading} | {said} | {shown} |')
    if connections_table:
        out += ['', '## 場面をまたぐ項目', '', '枚数はそれぞれの図の中で数えます。予告と再掲に読み上げはありません。', '',
                '| 説明する場面ID | 番号と項目 | 予告（枚目） | 説明（枚目） | 再掲（枚目） |',
                '|---|---|---|---|---|', *connections_table]
    rows = assets.table(q, path.parent)
    if rows:
        out += ['', '## 使う画像', '', *rows]
    out += ['', '確かめること: 事実と出典、引用の文言、読み（tts）、場面ごとに言いたいことが1つか'
            + ('、使う画像とその出所・条件。' if rows else '。'), '']
    path.write_text('\n'.join(out), encoding='utf-8')
