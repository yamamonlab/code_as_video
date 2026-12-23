"""場面の HTML・音声・書体を、HyperFrames が書き出せる1つのフォルダ（build/video/）に組む。"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

from . import ROOT, assets, check, free, sound, styles, voice, word_sync
from .tables import Table


def style_of(quote):
    """台本の style から、(tokens, CSS の場所, 場面を作る関数) を返す。既定は rakugaki。"""
    st = styles.of(quote)
    return st.tokens, st.css, st.render_scene

FONT_DIR = ROOT / '.cache' / 'fonts'


def fonts_css(TOKENS):
    return '/* 使う字だけに絞った woff2（build のたびに作る） */\n' + ''.join(
        f'@font-face {{ font-family: "{f["family"]}"; font-weight: {f["weight"]}; font-display: block; '
        f'src: url("fonts/{f["file"]}.woff2") format("woff2"); }}\n' for f in TOKENS['font'].values())


def subset_fonts(quote, out_dir, font_dir=FONT_DIR, TOKENS=None, extra=''):
    """使う字だけを含む woff2 を作る（どの書体も OFL。配るのは build の出力の中だけ）。extra は台本の外にある字。"""
    TOKENS = TOKENS or style_of(quote)[0]
    text = ''.join(sorted(set(json.dumps(quote, ensure_ascii=False)) | {c for c in extra if c.isprintable()} | set('出典：伝—「」『』0123456789–、。・？！＝×')))
    out_dir.mkdir(parents=True, exist_ok=True)
    if any(isinstance(sc, Table) for sc in quote['scenes']):
        from styles.table import FONT_TEXT
        text += FONT_TEXT
    for f in TOKENS['font'].values():
        src = Path(font_dir) / f'{f["file"]}.ttf'
        if not src.exists():
            raise FileNotFoundError(f'{src} がない。先に python3 scripts/fetch_fonts.py を実行する')
        subprocess.check_call([sys.executable, '-m', 'fontTools.subset', str(src), f'--text={text}', '--flavor=woff2',
                               f'--output-file={out_dir / (f["file"] + ".woff2")}', '--layout-features=*'])


def assemble(quote, build_dir, font_dir=FONT_DIR, draft=False, *, recording_dir=None, hold_gap=False):
    """draft なら、まだ用意していない画像を点線の枠にして組む（仕上げでは止まる）。"""
    build_dir = Path(build_dir)
    recording = Path(recording_dir) if recording_dir is not None else build_dir
    proj = recording.parent
    seg = json.loads((recording / 'segments.json').read_text(encoding='utf-8'))
    if not voice.matches(seg, quote):
        if isinstance(seg, dict) and 'word_sync' in seg:
            raise ValueError('単語同期の記録が台本と合わない。文を変えた場合は voice から、別名だけなら align からやり直す')
        raise ValueError('声の記録（build/segments.json）が台本と合わない。voice をやり直す')
    for slide in seg['slides']:
        expected = f"audio/{slide['id']}.wav"
        if slide.get('file') != expected or not (recording / expected).is_file():
            raise ValueError(f'場面 {slide["id"]} の音声が見つからない。voice をやり直す')
        if 'wav_sha256' in slide and word_sync.digest(word_sync.audio_path(recording, slide)) != slide['wav_sha256']:
            raise ValueError(f'{expected} が単語同期後に変更された。align をやり直す')
    manifest = assets.load(proj)
    miss = assets.missing(quote, proj, manifest)
    if miss and not draft:
        raise FileNotFoundError('画像がまだ無い: ' + '、'.join(miss) + '（assets.json の file の所に置く。仮の枠で見るなら --draft）')
    broken = free.problems(quote, proj)
    if broken:
        raise ValueError('\n'.join(broken))
    if not draft:
        issues = check.quality(assets.resolve(quote, proj, manifest), seg)
        if issues:
            raise ValueError('\n'.join(issues))
    video = build_dir / 'video'
    if video.exists():
        shutil.rmtree(video / 'assets', ignore_errors=True)
    original = quote
    quote = assets.resolve(quote, proj, manifest, draft=draft, out_dir=video)
    TOKENS, css, render_scene = style_of(quote)
    segs = {s['id']: s for s in seg['slides']}
    (video / 'audio').mkdir(parents=True, exist_ok=True)
    shutil.rmtree(video / 'cav', ignore_errors=True)
    c = {**TOKENS['canvas'], **quote.get('canvas', {})}
    drawn = any(map(free.is_free, quote['scenes']))
    if drawn:   # どのスタイルと混ぜても、自由な場面では同じ書体が使える
        have = {f['family'] for f in TOKENS['font'].values()}
        more = {f'free_{k}': f for k, f in styles.load('free').tokens['font'].items() if f['family'] not in have}
        TOKENS = dict(TOKENS, font={**TOKENS['font'], **more})
    t, parts, audio, timing = 0.0, [], [], []
    for i, sc in enumerate(quote['scenes']):
        s = segs[sc['id']]
        gap = seg.get('scene_gap', 0.4) if i < len(quote['scenes']) - 1 else 0
        shown, end = s['slide_duration'], t + s['slide_duration'] + gap
        if hold_gap or c.get('hold_gap') or free.is_free(sc):   # 場面の間も、前の絵を残す。丸めた時刻どうしで測り、すき間のコマを作らない
            shown = round(end, 2) - round(t, 2)
        html = (free.render(sc, s, proj, c, video) if free.is_free(sc) else render_scene(quote, sc, s, i)).replace('{{START}}', f'{t:.2f}').replace('{{DUR}}', f'{shown:.2f}')
        parts.append(f'<!-- ===== {sc["id"]} ===== -->\n{html}')
        shutil.copy(recording / s['file'], video / 'audio' / f'{sc["id"]}.wav')
        audio.append(f'<audio id="{sc["id"]}_audio" class="clip" data-composition-id="{sc["id"]}_audio" data-no-timeline '
                     f'data-start="{t:.2f}" data-duration="{s["slide_duration"]:.2f}" data-track-index="10" src="./audio/{sc["id"]}.wav"></audio>')
        timing.append({'id': sc['id'], 'start': round(t, 2), 'duration': s['slide_duration']})
        t = end
    total = {'total': round(t, 2), 'slides': timing}
    bed = sound.make(proj, video, total, seg)
    if bed:
        audio.append(f'<audio id="cav_bed" class="clip" data-composition-id="cav_bed" data-no-timeline '
                     f'data-start="0" data-duration="{t:.2f}" data-track-index="11" src="./audio/{bed.name}"></audio>')
    else:
        (video / 'audio' / 'bed.wav').unlink(missing_ok=True)   # 前に作った音を残さない
    title = quote['title'].replace('<', '&lt;')
    script = '<script src="./cav.js"></script>\n' if drawn else ''
    doc = (f'<!DOCTYPE html>\n<html lang="ja">\n<head>\n<meta charset="UTF-8" />\n<title>{title}</title>\n'
           f'<link rel="stylesheet" href="./fonts.css" />\n<link rel="stylesheet" href="./{css.name}" />\n{script}</head>\n<body>\n'
           f'<main id="stage" data-composition-id="root" data-no-timeline data-width="{c["width"]}" data-height="{c["height"]}" '
           f'data-start="0" data-duration="{t:.2f}" data-fps="{c["fps"]}">\n\n' + '\n'.join(parts) + '\n' + '\n'.join(audio) + '\n</main>\n</body>\n</html>\n')
    (video / 'index.html').write_text(doc, encoding='utf-8')
    shutil.copy(css, video / css.name)
    if drawn:
        shutil.copy(ROOT / 'code_as_video' / 'cav.js', video / 'cav.js')
        shutil.rmtree(video / 'scenes', ignore_errors=True)
        shutil.copytree(proj / 'scenes', video / 'scenes', ignore=shutil.ignore_patterns('*.html', '.*'))
        for p in (video / 'scenes').rglob('*.css'):   # HyperFrames は CSS の ../ を受け付けない
            p.write_text(free.UP.sub('/', p.read_text(encoding='utf-8')), encoding='utf-8')
        with (video / css.name).open('a', encoding='utf-8') as out:
            out.write(free.css(c))
    if any(isinstance(sc, Table) for sc in quote['scenes']):
        with (video / css.name).open('a', encoding='utf-8') as out:
            out.write((ROOT / 'styles/table.css').read_text(encoding='utf-8'))
    if any(hasattr(sc, 'highlights') for sc in quote['scenes']):
        with (video / css.name).open('a', encoding='utf-8') as out:
            out.write((ROOT / 'styles/highlights.css').read_text(encoding='utf-8'))
    if (proj / 'assets').is_dir():   # 肖像などの画像
        shutil.copytree(proj / 'assets', video / 'assets', dirs_exist_ok=True, ignore=free.SKIP)
    (video / 'fonts.css').write_text(fonts_css(TOKENS), encoding='utf-8')
    subset_fonts(original, video / 'fonts', font_dir, TOKENS, free.text_of(original, proj) if drawn else '')
    if any(True for _ in assets.refs(original)) or free.used_assets(original, proj, manifest)[0] or (drawn and manifest):
        (build_dir / 'credits.md').write_text(assets.credits(original, proj, manifest), encoding='utf-8')
    (build_dir / 'timing.json').write_text(json.dumps(total, indent=2) + '\n')
    return t
