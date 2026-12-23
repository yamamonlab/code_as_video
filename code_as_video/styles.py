"""スタイルを名前で読み込む。

スタイルは、フォルダ1つ（Python のパッケージ）。中に scenes.py を置き、次を持たせる:

    TOKENS        dict。少なくとも canvas（width / height / fps）と font（書体の一覧）
    CSS           Path。build/video/ に写す CSS
    render_scene  (台本, 場面, 声の実測, 場面の番号) -> 場面の HTML

あれば使うもの:

    check.py      check(q) -> [直す所]、quality(q, seg) -> [止める誤り]、
                  advice(q, seg) -> [止めない目安]、density(q, seg)
    EXAMPLES      scenes.py の dict。new --like で写す見本 {"型の名前": "examples/ の下のフォルダ名"}

探す場所は、リポジトリの styles/ と、環境変数 CODE_AS_VIDEO_STYLES に書いたフォルダ（: 区切り）。
リポジトリの外に置いたスタイルも、そのフォルダを CODE_AS_VIDEO_STYLES に書けば使える。
"""
import importlib.util
import os
import re
import sys
import types
from pathlib import Path

from . import ROOT

DEFAULT = 'rakugaki'
NAME = re.compile(r'[a-z][a-z0-9_]{0,31}')


def roots():
    extra = [Path(p) for p in os.environ.get('CODE_AS_VIDEO_STYLES', '').split(os.pathsep) if p]
    return [ROOT / 'styles', *extra]


def available():
    out = []
    for r in roots():
        if r.is_dir():
            out += sorted(d.name for d in r.iterdir() if (d / 'scenes.py').is_file() and NAME.fullmatch(d.name))
    return list(dict.fromkeys(out))


class Style:
    def __init__(self, name, folder, scenes, check):
        self.name, self.folder, self.scenes, self.check = name, folder, scenes, check
        self.tokens, self.css, self.render_scene = scenes.TOKENS, Path(scenes.CSS), scenes.render_scene
        self.examples = getattr(scenes, 'EXAMPLES', {})


def _module(pkg, folder, sub):
    """styles.<名前>.<sub> を、場所から読み込む（中の相対 import が効くように、パッケージとして読む）。"""
    if pkg not in sys.modules:
        init = folder / '__init__.py'
        if init.exists():
            spec = importlib.util.spec_from_file_location(pkg, init, submodule_search_locations=[str(folder)])
            mod = importlib.util.module_from_spec(spec)
            sys.modules[pkg] = mod
            spec.loader.exec_module(mod)
        else:   # __init__.py の無いフォルダも、パッケージとして扱う
            mod = types.ModuleType(pkg)
            mod.__path__ = [str(folder)]
            sys.modules[pkg] = mod
    full = f'{pkg}.{sub}'
    if full in sys.modules:
        return sys.modules[full]
    path = folder / f'{sub}.py'
    if not path.is_file():
        return None
    spec = importlib.util.spec_from_file_location(full, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[full] = mod
    spec.loader.exec_module(mod)
    return mod


_CACHE = {}


def load(name=None):
    name = name or DEFAULT
    if name in _CACHE:
        return _CACHE[name]
    if not isinstance(name, str) or not NAME.fullmatch(name):
        raise ValueError(f'style「{name}」は英小文字・数字・_ の名前にする')
    for r in roots():
        folder = r / name
        if (folder / 'scenes.py').is_file():
            pkg = f'styles.{name}' if r == ROOT / 'styles' else f'cav_style_{name}'
            if pkg.startswith('styles.') and 'styles' not in sys.modules:   # リポジトリの styles/ をパッケージとして読む
                spec = importlib.util.spec_from_file_location('styles', ROOT / 'styles' / '__init__.py', submodule_search_locations=[str(ROOT / 'styles')])
                sys.modules['styles'] = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(sys.modules['styles'])
            st = Style(name, folder, _module(pkg, folder, 'scenes'), _module(pkg, folder, 'check'))
            _CACHE[name] = st
            return st
    raise ValueError(f'style「{name}」が見つからない（あるもの: {" / ".join(available())}）')


def of(q):
    """台本の style から。書いていなければ rakugaki。"""
    return load(q.get('style') or DEFAULT)
