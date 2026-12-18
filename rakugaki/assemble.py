"""場面の HTML・音声・書体を、HyperFrames が書き出せる1つのフォルダ（build/video/）に組む。"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import importlib

from . import assets
from .scenes import ROOT


def style_of(quote):
    """台本の style から、(tokens, CSS の場所, 場面を作る関数) を返す。既定は rakugaki。"""
    name = quote.get('style', 'rakugaki')
    if name == 'rakugaki':
        from . import scenes
        return scenes.TOKENS, ROOT / 'design-system' / 'rakugaki-video.css', scenes.render_scene
    mod = importlib.import_module(f'styles.{name}.scenes')
    return mod.TOKENS, mod.CSS, mod.render_scene

FONT_DIR = ROOT / '.cache' / 'fonts'


def fonts_css(TOKENS):
    return '/* 使う字だけに絞った woff2（build のたびに作る） */\n' + ''.join(
        f'@font-face {{ font-family: "{f["family"]}"; font-weight: {f["weight"]}; font-display: block; '
        f'src: url("fonts/{f["file"]}.woff2") format("woff2"); }}\n' for f in TOKENS['font'].values())


def subset_fonts(quote, out_dir, font_dir=FONT_DIR, TOKENS=None):
    TOKENS = TOKENS or style_of(quote)[0]
    """使う字だけを含む woff2 を作る（どの書体も OFL。配るのは build の出力の中だけ）。"""
    text = ''.join(sorted(set(json.dumps(quote, ensure_ascii=False)) | set('出典：伝—「」『』0123456789–、。・？！＝×')))
    out_dir.mkdir(parents=True, exist_ok=True)
    for f in TOKENS['font'].values():
        src = Path(font_dir) / f'{f["file"]}.ttf'
        if not src.exists():
            raise FileNotFoundError(f'{src} がない。先に scripts/fetch_fonts.sh を実行する')
        subprocess.check_call([sys.executable, '-m', 'fontTools.subset', str(src), f'--text={text}', '--flavor=woff2',
                               f'--output-file={out_dir / (f["file"] + ".woff2")}', '--layout-features=*'])


def assemble(quote, build_dir, font_dir=FONT_DIR, draft=False):
    """draft なら、まだ用意していない画像を点線の枠にして組む（仕上げでは止まる）。"""
    build_dir = Path(build_dir)
    proj = build_dir.parent
    manifest = assets.load(proj)
    miss = assets.missing(quote, proj, manifest)
    if miss and not draft:
        raise FileNotFoundError('画像がまだ無い: ' + '、'.join(miss) + '（assets.json の file の所に置く。仮の枠で見るなら --draft）')
    video = build_dir / 'video'
    if video.exists():
        shutil.rmtree(video / 'assets', ignore_errors=True)
    original = quote
    quote = assets.resolve(quote, proj, manifest, draft=draft, out_dir=video)
    TOKENS, css, render_scene = style_of(quote)
    seg = json.loads((build_dir / 'segments.json').read_text(encoding='utf-8'))
    if [s['id'] for s in seg['slides']] != [sc['id'] for sc in quote['scenes']] or any(
            [p['text'] for p in s['phrases']] != [p['text'] for p in sc['phrases']] for s, sc in zip(seg['slides'], quote['scenes'])):
        raise ValueError('声の記録（build/segments.json）が台本と合わない。台本を直したら voice をやり直す')
    segs = {s['id']: s for s in seg['slides']}
    (video / 'audio').mkdir(parents=True, exist_ok=True)
    c = TOKENS['canvas']
    t, parts, audio, timing = 0.0, [], [], []
    for i, sc in enumerate(quote['scenes']):
        s = segs[sc['id']]
        gap = seg.get('scene_gap', 0.4) if i < len(quote['scenes']) - 1 else 0
        shown = s['slide_duration'] + (gap if c.get('hold_gap') else 0)   # hold_gap: 場面の間も、前の絵を残す
        html = render_scene(quote, sc, s, i).replace('{{START}}', f'{t:.2f}').replace('{{DUR}}', f'{shown:.2f}')
        parts.append(f'<!-- ===== {sc["id"]} ===== -->\n{html}')
        shutil.copy(build_dir / s['file'], video / 'audio' / f'{sc["id"]}.wav')
        audio.append(f'<audio id="{sc["id"]}_audio" class="clip" data-composition-id="{sc["id"]}_audio" data-no-timeline '
                     f'data-start="{t:.2f}" data-duration="{s["slide_duration"]:.2f}" data-track-index="10" src="./audio/{sc["id"]}.wav"></audio>')
        timing.append({'id': sc['id'], 'start': round(t, 2), 'duration': s['slide_duration']})
        t += s['slide_duration'] + (seg.get('scene_gap', 0.4) if i < len(quote['scenes']) - 1 else 0)
    title = quote['title'].replace('<', '&lt;')
    doc = (f'<!DOCTYPE html>\n<html lang="ja">\n<head>\n<meta charset="UTF-8" />\n<title>{title}</title>\n'
           f'<link rel="stylesheet" href="./fonts.css" />\n<link rel="stylesheet" href="./{css.name}" />\n</head>\n<body>\n'
           f'<main id="stage" data-composition-id="root" data-no-timeline data-width="{c["width"]}" data-height="{c["height"]}" '
           f'data-start="0" data-duration="{t:.2f}" data-fps="{c["fps"]}">\n\n' + '\n'.join(parts) + '\n' + '\n'.join(audio) + '\n</main>\n</body>\n</html>\n')
    (video / 'index.html').write_text(doc, encoding='utf-8')
    shutil.copy(css, video / css.name)
    if (build_dir.parent / 'assets').is_dir():   # 肖像などの画像
        shutil.copytree(build_dir.parent / 'assets', video / 'assets', dirs_exist_ok=True)
    (video / 'fonts.css').write_text(fonts_css(TOKENS), encoding='utf-8')
    subset_fonts(original, video / 'fonts', font_dir, TOKENS)
    if any(True for _ in assets.refs(original)):
        (build_dir / 'credits.md').write_text(assets.credits(original, proj, manifest), encoding='utf-8')
    (build_dir / 'timing.json').write_text(json.dumps({'total': round(t, 2), 'slides': timing}, indent=2) + '\n')
    return t
