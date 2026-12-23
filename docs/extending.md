# 拡張のしかた

1本の動画だけで使う表現なら、足さずに[自由に描く場面](free-scenes.md)で描く。くり返し使う見た目や部品になったら、ここの形で足す。

いちばん大きな足し方は、スタイル（見た目と部品のひとそろい）を足すこと（0）。いまあるスタイルの中に足すなら 1 から 5。どれも「1か所に登録する」形にしてある。足したら `tests/` に例を1つ加え、`npm test` を通す。

## 0. スタイルを足す

スタイルは `styles/<名前>/` のフォルダ1つ。土台（`code_as_video/`）は声、画像、組み立て、書き出しを受け持ち、スタイルは場面の HTML と配置を受け持つ。共通台本に対応するには `scenes.py` で対応する型の関数を定義し、スタイル固有の場面の辞書を返す。`id` と `phrases` は土台が加える。

- `layout_process(headline, steps)` は `steps[i]` の操作を句番号 `2*i`、結果を `2*i+1` で表示する。
- `layout_quote(headline, citation, phrases)` は `citation` の `author`、`source`、任意の `attribution` と、`role` が `quote` の各句を表示する。導入句の `role` は `lead`。
- `layout_graph(headline, nodes, edges, layers)` はIDをキーとする `nodes` の `label`、`detail`、句番号 `cue`、各矢印の `from`、`to`、任意の `label`、表示時刻 `at` を使う。`layers` は各段のIDを並べたもの。スタイルは段を並べる方向と座標を決め、原稿の矢印の向きと表示時刻は保つ。
- `pages.split` は録音前に組み込み両スタイルの `check.graph_issues(sc, slide)` で配置を調べ、どのスタイルにも同じ区切りを渡す。分割場面の `label` には元の図での通し番号が付く。
- `context=True` の項目は時刻0から無音で表示する。`preview=True` なら後の場面で説明する予告、`False` なら説明済みの再掲で、`detail` に説明する場面の番号が入る。新しく読む項目には元の図での番号 `ordinal`（1始まり）と総数 `total` がある。`cue` は各場面で0から振り直す。
- `dense.split` で作る密集図では、各箱に通し番号 `number` が付き、中心の箱には `focus=True` が付く。中心には読み上げ時の `ordinal` と `total` を続きの場面にも渡す。全ての箱が `context=True` のときは、中心を含む全ての箱を時刻0に置き、矢印の `at` には秒数を使う。自分に戻る線だけを表示する場合は1段になる。
- 関係表に対応するスタイルは `layout_table(page)` を実装する。組み込みの2つは `code_as_video.tables.project` を共有し、`styles/table.py` の描画と実寸検査、共通の `styles/table.css` とスタイルごとの配色を使う。表の共通寸法は `styles/table.json` から各スタイルの `TOKENS["table"]` に読み込む。行の `cells` は接続なしが `None`、ラベルなしの接続が空文字、その他は元のラベル。列の `first` と `last` は両端を含む原稿上の番号。1列にまとめるのは行ごとの関係がすべて同じ連番だけ。各矢印は分割後も `edges` に1回ずつ残す。
- 読み上げ順の強調は `code_as_video/sequence.py` が決める。1つの項目や同じ矢印に複数回の区間が返ることがある。後の区間で前の区間を消さず、全ての開始時刻と長さを残す。組み込み版は同じSVG経路に複数のCSSアニメーションを指定する。
- 強調を描くときは、投影後の場面と録音の1場面を `code_as_video.highlights.timed(scene, slide)` に渡す。返る各指示の `start` と `duration` は場面内の秒。項目は `node`、矢印は `layout_graph` が受け取った順の `edge`（0始まり）、表のマスは `row` と上下段を通した `col`（0始まり）、個別の終点は `number`（1始まり）で識別する。指示は内部属性なので、保存するのは投影前の共通台本にする。組み込みの例は `styles/highlights.py` と `styles/highlights.css`。
- `tables.Table` は内部の関係表で、`tables.More` はその続き。続きは `Continuation` の一種で、6.4秒の間に行を順に見せる。検査用台本は `python3 scripts/large_graph.py 24` または `64` で作る。
- `tables.Wide` は2段の表。`columns` と各行の `cells` を同じ `break_at` で上下に分ける。1段に最大16列を並べ、各マスは1本の矢印を表す。上段と下段で行の番号と登場時刻が一致し、終点の説明先が変わる場所で見出しを分ける。寸法は `styles/table.json` の `wide` でそろえる。`tables.WideMore` は9.6秒の続き。`python3 scripts/large_graph.py dispatch` で全ラベルが異なる例を出力できる。
- 図だけを見せる場面は `cues.Continuation` として扱う。入力JSONからは作れない内部形式で、`phrases` は空の配列になる。見積もり、音声の記録、録音ロックの検査は同じ表示時間を使う。通常の台本の句や音声は追加しない。
- `relations.detours(layers, edges)` は戻り・自己参照（`back`）と段を飛び越す線（`skip`）を矢印の添字で返す。`routes.route` に補足文を含む各項目の矩形、段の間隔、外周で使える範囲、文字サイズを渡すと、折れ線の点列とラベルの位置が得られる。縦に進む図では `vertical=True` を指定し、矩形を段の進む方向、同じ段に並ぶ方向の順で渡す。`straight` に直線の両端（画面上の座標）、`reserved` に直線のラベルの矩形（各項目と同じ軸順）を矢印番号別に渡すと、直線も交差の削減対象になる。返り値には迂回に変わった直線も含まれる。点とラベルの位置は画面上の `[x, y]`。

`check examples/process --style <名前> --strict` で工程を検査する。`examples/relations`（引用、分岐と合流）、`examples/feedback`（循環と段を飛び越す矢印）、`examples/network`（交差の削減と自動分割）、`examples/junction`（場面をまたぐ分岐・合流）、`examples/dense`（密集した関係図）も同じように検査する。

スタイル固有の台本に `"style": "<名前>"` と書くと切り替わる（書かなければ `rakugaki`）。

```
styles/<名前>/
  __init__.py      空でよい
  scenes.py        TOKENS、CSS、render_scene（要る）。EXAMPLES（new で写す見本。あれば）
  tokens.json      canvas（width / height / fps）と font（書体の一覧）。色や大きさもここに
  <名前>.css       動き。CSS の @keyframes と calc(var(--scene-start) + N秒) だけ
  check.py         check(q) と shape(q)（あれば。台本の点検）、quality（あれば。止める誤り）、advice（あれば。止めない目安）、density
  DESIGN.md        見た目の決まりと、その理由
  examples/        見本（video.json、voice.lock.json、自作の画像なら assets/）
```

`render_scene(q, sc, seg, idx)` は、場面1つの `<section class="slide" id="…" data-start="{{START}}" data-duration="{{DUR}}" style="--scene-start:{{START}}s;…">` を返す。`seg` は声の実測（句ごとの `offset` と `duration`）で、時刻はここから決める。画像は土台が `assets.json` の名前を道筋に直してから渡す（`src`、`img`、縦横比 `_aspect`）。

`check.py` が無いスタイルでも、土台が名前・句の形を確かめ、見積もりの時刻で実際に組んでみて、組めなければ止める。HTML に入る字は、組むときに必ず置き換える（`&`、`<`、`>`、`"`、`'`）。数を入れる所は `check.py` で数だと確かめる。

リポジトリの外にスタイルを置くこともできる。そのフォルダの親を環境変数 `CODE_AS_VIDEO_STYLES` に書く（`:` 区切りで複数）。使えるスタイルは `python3 -m code_as_video styles` で見られる。

見本の自作素材も `new` で写す場合は、`scenes.py` の `EXAMPLE_ASSETS` に見本の型ごとのファイル名を列挙する（例 `{"explainer": ("dict-icon.svg",)}`）。部品に新しい項目を足したら、そのスタイルの `check.py` の `FIELDS`（らくがき図解の部品は `NODE_FIELDS`）と値の検査も更新する。

ここからは、らくがき図解（`styles/rakugaki/`）を例にする。札ならべ（`styles/fuda/`）でも、`ITEMS` に関数を登録する同じ形。

## 1. 部品を足す（箱や人のほかの絵）

`styles/rakugaki/scenes.py` に関数を書き、`NODES` に登録する。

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

絵の出し方は、ふくらんで出るなら `popped()`、線を引いて出るなら `drawn()`、字を打つなら `st.typed()`。形は `styles/rakugaki/sketch.py` の関数（`box`、`ellipse`、`line`、`arrow`、`stick`、`check` など）で作る。

## 2. 場面の型を足す

`scene_xxx(q, sc, st, idx)` を書き、`SCENES` に登録する。`styles/rakugaki/check.py` に、その型の確かめを足す。たとえば「年表」「2つを比べる」「全体図に戻ってチェックを付ける」。

## 3. 状態を足す

`styles/rakugaki/scenes.py` の `state()` に分岐を足し、`styles/rakugaki/check.py` の `STATES` に名前を足す。

## 4. 声の道具を足す

### コードを書かずにつなぐ

WAV を1つ書き出せるコマンドなら、そのまま使える。

```bash
python3 -m code_as_video voice <フォルダ> --tts command \
  --tts-opt cmd="mytts --text {text} --speed {speed} --out {out}"
```

`{text}` は読み、`{role}` は `narration` か `quote`、`{speed}` は速さ、`{out}` は書き出す WAV の場所。シェルは通さない。

### Irodori（標準の声）

[Irodori-TTS v5](https://github.com/Aratako/Irodori-TTS) を手元で動かす。Python 3.12 以上と uv が要る。GPU か Apple Silicon を勧める。

```bash
git clone https://github.com/Aratako/Irodori-TTS.git .cache/irodori
git -C .cache/irodori checkout <versions.lock.json の irodori.commit>
(cd .cache/irodori && uv sync --frozen --extra cpu)     # Mac と CPU。NVIDIA は --extra cu128
```

別の所に入れてあるなら、環境変数 `CODE_AS_VIDEO_IRODORI` にその場所を書く。モデル（約 5GB）は初回に取ってくる。

| `--tts-opt` | 中身 | 既定 |
|---|---|---|
| `voice=` | 声の説明文 | 落ち着いた低めの声の男性 |
| `style=` | 話し方の説明文 | はっきりと、ほどよい速さで読むナレーション |
| `pace=` | 速さ（大きいほど速い。0.5〜2） | 1.4 |
| `ref=` | 自分で用意した声の WAV（`voice` は使わない） | なし |
| `seed=` | 乱数の種 | 42 |
| `device=` | `cuda` / `mps` / `cpu` | 自動 |
| `steps=` | 生成の段数（減らすと速く、粗くなる） | 40 |

声は、最初に説明文から参照の声を1本作り、全部の句をそれで読む。句ごとに声が変わらないようにするため。本人の同意がない人の声を `ref` に使わない。

### プロバイダを書く

`code_as_video/tts/` にファイルを置き、`code_as_video/tts/__init__.py` の `get()` と `PROVIDERS` に登録する。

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

`styles/rakugaki/tokens.json` を直す。色の役、字の大きさ、線の太さ、マス目、カメラがここにある（句の間と速さは、どのスタイルでも同じなので `code_as_video/voice.json`）。書体を替えるときは `font` の `family` と `file` を替え、TTF を `.cache/fonts/` に置く。配る見本で使う書体は、`scripts/fetch_fonts.py` と `versions.lock.json` にも足す。動きの速さや形は `styles/rakugaki/rakugaki.css`。

変えたら `styles/rakugaki/DESIGN.md` の表も直す。

## 守ること

- 動きは CSS の `@keyframes` と `animation-delay: calc(var(--scene-start) + N秒)` だけで書く。JavaScript の時計（`setTimeout`、`requestAnimationFrame`、`Date.now`）、`Math.random`、CSS の `transition` は使わない。書き出しはコマごとに時刻を飛ばすので、これらは絵がずれる。
- 乱数は種を固定する（`seed=`）。同じ `video.json` から同じ動画が出るようにする。
- 秒数を `video.json` に書かせない。時刻は句と語から決める。
- 点検で止めるのは、動画が壊れるもの、読めなくなるもの、権利に関わるものだけ。数や好みで決まる目標は `advice` に入れ、止めない。

## まだないもの

スタイルの部品としては、縦長（1080 × 1920）、全体図に戻って章ごとにチェックを付ける場面、点のくずれで切り替える場面転換、線画のアイコン。上の 1 から 3 の形で足せる。[自由に描く場面](free-scenes.md)なら、いまでも作れる。
