# 拡張のしかた

足せる所は5つ。どれも「1か所に登録する」形にしてある。足したら `tests/` に例を1つ加え、`npm test` を通す。

## 1. 部品を足す（箱や人のほかの絵）

`rakugaki/scenes.py` に関数を書き、`NODES` に登録する。

```python
def node_cloud(st, n, t):
    cx, cy = cell(n['pos'])                       # マス目を px に直す
    w, h = 300, 160
    x, y = cx - w / 2, cy - h / 2
    st.svg.append(popped(S.ellipse(cx, cy, w / 2, h / 2, seed=n['seed'], fill=PAL['gray'][0], stroke=INK, sw=SW), t))
    st.typed(n['label'], x, cy - LABEL * 0.68, LABEL, t + 0.15, width=w, align='center')
    st.seen(t, x, y, w, h)                        # カメラに「ここに物が出た」と知らせる
    return x, y, w, h                             # 矢印がつなぐための範囲

NODES['cloud'] = node_cloud
```

決まりは3つ。時刻 `t` は場面の頭からの秒で受け取る。`st.seen()` を必ず呼ぶ。範囲 `(x, y, w, h)` を返す。

絵の出し方は、ふくらんで出るなら `popped()`、線を引いて出るなら `drawn()`、字を打つなら `st.typed()`。形は `rakugaki/sketch.py` の関数（`box`、`ellipse`、`line`、`arrow`、`stick`、`check` など）で作る。

## 2. 場面の型を足す

`scene_xxx(q, sc, st, idx)` を書き、`SCENES` に登録する。`rakugaki/check.py` に、その型の確かめを足す。たとえば「年表」「2つを比べる」「全体図に戻ってチェックを付ける」。

## 3. 状態を足す

`rakugaki/scenes.py` の `state()` に分岐を足し、`rakugaki/check.py` の `STATES` に名前を足す。

## 4. 声の道具を足す

### コードを書かずにつなぐ

WAV を1つ書き出せるコマンドなら、そのまま使える。

```bash
python3 -m rakugaki voice <フォルダ> --tts command \
  --tts-opt cmd="mytts --text {text} --speed {speed} --out {out}"
```

`{text}` は読み、`{role}` は `narration` か `quote`、`{speed}` は速さ、`{out}` は書き出す WAV の場所。シェルは通さない。

### プロバイダを書く

`rakugaki/tts/` にファイルを置き、`rakugaki/tts/__init__.py` の `get()` と `PROVIDERS` に登録する。

```python
class MyTTS:
    name = 'my-tts'

    def __init__(self, voice='default', **_):
        ...

    def synth(self, text, role, speed):
        return samples, sample_rate      # samples は -1.0〜1.0 の数の並び（モノラル）
```

API の鍵が要る道具は、鍵を環境変数から読む。鍵をコードや `video.json` に書かない。

## 5. 見た目を変える

`design-system/tokens.json` を直す。色の役、字の大きさ、線の太さ、マス目、カメラ、声の間がここにある。書体を替えるときは `font` の `family` と `file` を替え、TTF を `.cache/fonts/` に置く。動きの速さや形は `design-system/rakugaki-video.css`。

変えたら `design-system/DESIGN.md` の表も直す。

## 守ること

- 動きは CSS の `@keyframes` と `animation-delay: calc(var(--scene-start) + N秒)` だけで書く。JavaScript の時計（`setTimeout`、`requestAnimationFrame`、`Date.now`）、`Math.random`、CSS の `transition` は使わない。書き出しはコマごとに時刻を飛ばすので、これらは絵がずれる。
- 乱数は種を固定する（`seed=`）。同じ `video.json` から同じ動画が出るようにする。
- 秒数を `video.json` に書かせない。時刻は句と語から決める。

## まだないもの

縦長（1080 × 1920）、全体図に戻って章ごとにチェックを付ける場面、点のくずれで切り替える場面転換、線画のアイコン、BGM。どれも上の 1 から 3 の形で足せる。
