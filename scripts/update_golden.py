#!/usr/bin/env python3
"""らくがき図解の合格した見本を記録し直す。--fuda は札ならべの記録だけを更新する。

絵を意図して変えたときだけ実行する。変える前に、見本を書き出してコマを目で確かめること。
記録するのは、見本ごとの場面の HTML の sha256（声の時刻は voice.lock.json を使う）と、場面ごとの要素の数。
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from code_as_video import assets, check as engine, voice   # noqa: E402
from styles.rakugaki import check, scenes   # noqa: E402

STYLE = ROOT / 'styles' / 'rakugaki'
TABLE_FILES = (ROOT / 'styles/table.css', ROOT / 'styles/table.json')


def style():
    """見た目の決まり（色・大きさ・動き）の sha256。場面の HTML には出ない変更を拾う。"""
    h = hashlib.sha256()
    for name in ('tokens.json', 'rakugaki.css'):
        h.update((STYLE / name).read_bytes())
    for path in TABLE_FILES:
        h.update(path.read_bytes())
    return h.hexdigest()


def snapshot():
    out = {}
    for p in sorted((STYLE / 'examples').glob('*/video.json')):
        q = json.loads(p.read_text(encoding='utf-8'))
        seg = json.loads((p.parent / voice.LOCK).read_text(encoding='utf-8'))
        segs = {s['id']: s for s in seg['slides']}
        html = ''.join(scenes.render_scene(q, sc, segs[sc['id']], i) for i, sc in enumerate(q['scenes']))
        out[p.parent.name] = {
            'voice': seg['provider'],
            'seconds': round(sum(s['slide_duration'] for s in seg['slides']), 1),
            'scenes': {sid: {'marks': m, 'per10s': per} for sid, m, _, per in check.density(q, seg)},
            'html_sha256': hashlib.sha256(html.encode('utf-8')).hexdigest(),
        }
    return out


def fuda_snapshot():
    from styles.fuda import scenes as fuda
    folder = ROOT / 'styles/fuda'
    out = {}
    for p in sorted((folder / 'examples').glob('*/video.json')):
        q = assets.resolve(json.loads(p.read_text(encoding='utf-8')), p.parent)
        slides = engine.estimate_segments(q)['slides']
        html = ''.join(fuda.render_scene(q, sc, slides[i], i) for i, sc in enumerate(q['scenes']))
        out[p.parent.name] = hashlib.sha256(html.encode('utf-8')).hexdigest()
    for name in ('fuda.css', 'tokens.json'):
        out[name] = hashlib.sha256((folder / name).read_bytes()).hexdigest()
    for path in TABLE_FILES:
        out[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
    return out


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fuda', action='store_true')
    if parser.parse_args().fuda:
        name, data = 'fuda.json', fuda_snapshot()
    else:
        name, data = 'golden.json', {'style': {'sha256': style()}, **snapshot()}
    path = ROOT / 'tests' / 'golden' / name
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'OK  {path}')
