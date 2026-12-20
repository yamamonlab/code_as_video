"""分割前の関係図から、本文に根拠のある別名候補だけを集める。"""
import re
from collections import defaultdict


def _terms(node, text):
    label = node['label']
    # 名前を定義している箇所と、説明中に再登場する短い形を区別する。
    name = re.escape(label)
    for pattern in (name + r'[（(]([^（）()、。]{1,40})[）)]',
                    name + r'(?:、?つまり|、?略して|、?別名)「([^」]{1,40})」',
                    r'「([^」]{1,40})」こと' + name):
        for term in re.findall(pattern, text):
            yield term, '本文の併記'
    rest = text.replace(label, ' ')
    for alias in node.get('aliases', []):
        rest = rest.replace(alias, ' ')
    if label.startswith('再') and len(label) >= 2:
        for term in re.findall(re.escape(label[1]) + r'[ぁ-ん]{0,2}直(?:します|す|し)', rest):
            yield term, '再び行う表現'
    for term in re.split('[の・／]', label):
        if len(term) >= 2 and term != label and term in rest:
            yield term, '項目名の一部'
    detail = node['detail']
    for term in (detail, detail.split('の')[0]):
        if len(term) >= 2 and term in rest:
            yield term, '補足の表現'
    for a, b in (('と', 'や'), ('や', 'と')):
        if a in detail[1:-1] and detail.replace(a, b) in rest:
            yield detail.replace(a, b), '補足の言い換え'


def suggest(raw):
    """登録済み、別の項目にも当てはまる候補は返さない。台本への反映は作者が決める。"""
    for scene in raw['scenes']:
        if scene['type'] != 'graph':
            continue
        nodes = scene['nodes']
        known = {t for n in nodes for t in [n['label'], *n.get('aliases', [])]}
        found = defaultdict(dict)
        for node in nodes:
            for source in nodes:
                for term, reason in _terms(node, source['text']):
                    if term.strip() != term or term in known or not term:
                        continue
                    found[term].setdefault(node['id'], dict(scene=scene['id'], node=node['id'],
                                                            label=node['label'], alias=term,
                                                            reason=reason, example=source['text']))
        for candidates in found.values():
            if len(candidates) == 1:
                yield next(iter(candidates.values()))
