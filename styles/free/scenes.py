"""決まった見た目を持たないスタイル。全部の場面を自由に描く（type: free）ときに使う。

持っているのは、画面の大きさの初めの値と、すぐ使える書体だけ。色も部品も動きも、動画ごとに決める。
"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOKENS = json.loads((HERE / 'tokens.json').read_text(encoding='utf-8'))
CSS = HERE / 'free.css'
EXAMPLES = {'blank': 'blank', 'town': 'dns-town'}
NOTE = '見た目の決まりなし。絵は1から描く（docs/free-scenes.md）'


def render_scene(q, sc, seg, idx):
    raise ValueError(f'style が free の動画では、場面の type を free にする（{sc.get("type")} は使えない）')
