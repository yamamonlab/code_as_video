"""声を録る前に人が読む台本（script.md）を書く。"""
from . import assets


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
    for sc in q['scenes']:
        lines = []
        for p in sc['phrases']:
            line = '「' + p['text'] + '」' if p.get('role') == 'quote' else p['text']
            if 'tts' in p and p['tts'] != p['text']:
                line += f'<br>（読み：{p["tts"]}）'
            lines.append(line.replace('|', r'\|').replace('\n', '<br>'))
        said = '<br>'.join(lines)
        kind = sc.get('type') or q.get('style', 'graph')
        if kind == 'process':
            shown = '<br>'.join(' → '.join(f'{part["label"]}（{part["detail"]}）' for part in (step['action'], step['result']))
                                for step in sc['steps']).replace('|', r'\|')
        elif kind == 'quote' and 'author' in sc:
            prefix = '伝・' if sc.get('attribution') == 'traditional' else ''
            shown = f'{prefix}{sc["author"]}（出典：{sc["source"]}）'.replace('|', r'\|')
        elif kind == 'quote':
            shown = '人物、引用の札、出典'
        elif kind == 'graph' and 'layers' in sc:
            labels = {n['id']: n['label'] for n in sc['nodes']}
            rows = [('再掲・' if i < sc.get('carry', 0) else '') + f'{n["label"]}（{n["detail"]}）'
                    for i, n in enumerate(sc['nodes'])]
            for edge in sc['edges']:
                verb = f' ─ {edge["label"]}' if 'label' in edge else ''
                rows.append(f'{labels[edge["from"]]}{verb} → {labels[edge["to"]]}')
            shown = '<br>'.join(rows).replace('|', r'\|')
        else:   # graph の nodes か、ほかのスタイルの items
            shown = '、'.join(str(n.get('label') or n.get('text') or n.get('caption') or n.get('asset') or n.get('kind') or n.get('type'))
                             for n in sc.get('nodes', sc.get('items', [])))
        heading = sc.get('headline', '').replace('|', r'\|')
        if kind == 'fuda':
            heading = next((it.get('text', '') for it in sc.get('items', []) if it.get('type') in ('word', 'big')), '')
        out.append(f'| {sc["id"]} | {kind} | {heading} | {said} | {shown} |')
    rows = assets.table(q, path.parent)
    if rows:
        out += ['', '## 使う画像', '', *rows]
    out += ['', '確かめること: 事実と出典、引用の文言、読み（tts）、場面ごとに言いたいことが1つか'
            + ('、使う画像とその出所・条件。' if rows else '。'), '']
    path.write_text('\n'.join(out), encoding='utf-8')
