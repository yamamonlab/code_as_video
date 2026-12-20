"""説明文の左から、同じ位置なら長い名前から、強調する区間を決める。"""
import re
from collections import defaultdict
from itertools import groupby

from . import word_sync
from .cues import continuation_arrow
from .tables import Table


def mentions(nodes, lengths=None):
    owners = defaultdict(set)
    for node in nodes:
        for term in [node['label'], *node.get('aliases', [])]:
            owners[term].add(node['id'])
    pattern = re.compile('|'.join(map(re.escape, sorted(owners, key=len, reverse=True))))
    result = {}
    for node in nodes:
        hits = []
        for match in pattern.finditer(node['text']):
            ids = owners[match.group()]
            if len(ids) == 1:
                hits.append((match.start(), next(iter(ids))))
                if lengths is not None:
                    lengths[node['text'], match.start()] = len(match.group())
        result[node['id']] = hits
    return result


def _table(page, hits):
    labels = {n['id']: n['label'] for n in page['nodes']}
    cols = {k: i for i, col in enumerate(page['columns']) for k in col}
    pairs = {(e['from'], e['to']) for e in page['edges']}
    for row, source in enumerate(page['rows']):
        cue = row if page['phrases'] else None
        found = False
        previous = None
        for pos, key in hits[source]:
            loop = previous == key == source and (source, key) in pairs
            previous = key
            if source == key and not loop:
                if cue is not None:
                    yield dict(node=key, cue=cue, pos=pos)
                    found = True
            elif (source, key) in pairs:
                yield {'from': source, 'to': key, 'cue': cue, 'pos': pos, 'row': row,
                       'col': cols[key], 'number': page['references'][key]['number'],
                       'label': labels[key]}
                found = True
        if not found and cue is not None:
            yield dict(node=source, cue=cue, pos=0)


def _graph(page, hits):
    ids = [n['id'] for n in page['nodes']]
    start = page.get('carry', 0)
    edges = {(e['from'], e['to']): i for i, e in enumerate(page['edges'])}
    if not page['phrases']:
        # 続きはこの画面に残った矢印だけをもとの説明順に追う。
        for source, words in hits.items():
            previous = None
            for pos, key in words:
                if (source, key) in edges and (key != source or previous == source):
                    yield dict(node=key, cue=None, pos=pos)
                    yield {'from': source, 'to': key, 'edge': edges[source, key], 'cue': None, 'pos': pos}
                previous = key
        return
    for cue, source in enumerate(ids[start:start + len(page['phrases'])]):
        visible = [(pos, k) for pos, k in hits[source] if k in ids]
        previous = None
        for pos, key in visible or [(0, source)]:
            yield dict(node=key, cue=cue, pos=pos)
            # 分岐・合流では説明の主役に接続する線を優先。なければ直前からの経路を追う。
            if key != source or previous == source:
                for pair in ((source, key), (key, source), (previous, key)):
                    if pair in edges:
                        yield {'from': pair[0], 'to': pair[1], 'edge': edges[pair], 'cue': cue, 'pos': pos}
                        break
            previous = key


def assign(pages, sc):
    lengths = {}
    hits = mentions(sc['nodes'], lengths)
    for page in pages:
        table = isinstance(page, Table)
        marks = list((_table if table else _graph)(page, hits))
        if not marks:
            continue
        if not page['phrases']:
            # 別の文で同じ文字位置が出ても、別の区間として数える。
            ready = None if table else continuation_arrow(len(page['edges']) - 1) + .55
            for i, m in enumerate(marks):
                m['pos'] = i if table else i // 2
                m['ready'] = ready
        else:
            for mark in marks:
                text = page['phrases'][mark['cue']]['text']
                mark['length'] = lengths.get((text, mark['pos']), 0)
        page['highlights'] = marks
    return pages


def intervals(scene, slide, group, begin, end):
    """録音の単語時刻を優先し、記録がなければ句内の文字位置で見積もる。隣り合う語にも0.6秒ずつ確保する。"""
    beats = [(pos, list(items)) for pos, items in groupby(group, key=lambda m: m['pos'])]
    count = len(beats)
    minimum = .6
    if end - begin < count * minimum - 1e-6:
        raise ValueError(f'{scene["id"]}.highlights: {count}件を各0.6秒以上見せるため、'
                         '説明を長くするか強調する語を減らす')
    cue = group[0]['cue']
    phrase = slide['phrases'][cue] if cue is not None else None
    onsets = {}
    if phrase and 'words' in phrase:
        onsets = {i: w['start'] for i, w in word_sync.indexed(phrase)}
    starts = []
    for i, (pos, _) in enumerate(beats):
        if onsets:
            if pos not in onsets:
                raise ValueError(f'{scene["id"]}: 強調語の境界がない。align をやり直す')
            ideal = begin + onsets[pos]
        elif not i:
            ideal = begin
        elif phrase:
            ideal = begin + phrase['duration'] * pos / len(phrase['text'])
        else:
            ideal = begin + (end - begin) * i / count
        earliest = starts[-1] + minimum if i else begin
        starts.append(min(max(ideal, earliest), end - (count - i) * minimum))
    for (_, items), start, stop in zip(beats, starts, [*starts[1:], end]):
        for m in items:
            yield dict(m, start=start, duration=stop - start)
