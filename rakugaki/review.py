"""声を録る前に人が読む台本（script.md）を書く。"""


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
        said = '<br>'.join(('「' + p['text'] + '」') if p.get('role') == 'quote' else p['text'] for p in sc['phrases'])
        if sc['type'] == 'quote':
            shown = '人物、引用の札、出典'
        else:
            shown = '、'.join(str(n.get('label') or n.get('kind')) for n in sc.get('nodes', []))
        out.append(f'| {sc["id"]} | {sc["type"]} | {sc["headline"]} | {said} | {shown} |')
    out += ['', '確かめること: 事実と出典、引用の文言、読み（tts）、場面ごとに言いたいことが1つか。', '']
    path.write_text('\n'.join(out), encoding='utf-8')
