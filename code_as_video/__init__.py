"""code-as-video: 1つの JSON（台本と図の指示）から、声に合わせて図が動く解説動画（MP4）を作る。

土台（このパッケージ）は、台本の検査、声の録音と実測、画像の取り込み、組み立て、書き出しを受け持つ。
見た目と部品はスタイル（styles/<名前>/）が受け持つ。スタイルの足し方は docs/extending.md。
"""
from pathlib import Path

__version__ = '0.2.0'
ROOT = Path(__file__).resolve().parent.parent
