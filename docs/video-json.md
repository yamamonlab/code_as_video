# video.json の書き方

動画1本は、フォルダ1つと `video.json` 1つ。秒数を書く所はない。出る時刻は「どの句の、どの語で出るか」で決め、長さは録った声から測る。

## 共通台本

一番上に `"format": "story-v1"`、ファイル名の `slug`、題名の `title` と場面の配列 `scenes` を書く。任意の `sources` は動画全体の出典を文字列で並べる。各場面に固有の `id`、見出し `headline`（18字以内）、場面の型 `type` を書く。工程、引用、関係図を好きな順で組み合わせられる。

[引用と関係図の全文](../examples/relations/video.json)は `python3 -m code_as_video new videos/duo --like relations` で写せる。

### 引用（quote）

```json
{
  "id": "promise", "type": "quote", "headline": "図を出すのは、いつ？",
  "author": "code-as-video", "source": "README.md 冒頭",
  "lead": {"text": "この動画の制作ガイドには、こう書かれています。"},
  "lines": [
    {"text": "図は、話に出た瞬間に1つずつ現れる。", "tts": "ずは、はなしにでたしゅんかんに、ひとつずつあらわれる。"},
    {"text": "秒数を手で書く所はない"}
  ]
}
```

- `author` は著者・発言者・文書名（16字以内）、`source` は出典（30字以内）。どちらも場面ごとに必要。伝承の場合は `"attribution": "traditional"` と書く。両版で「伝」と表示される。既定は `sourced`。出典の正しさは原典と照合する。
- `lines` に原文を1〜3行、各20字以内で書く。1行ずつ表示して読み上げる。`lead` は任意の導入文（40字以内）。読みを変えるときだけ各行に `tts` を添える。

### 関係図（graph）

`nodes` に項目を読み上げ順に2〜64個、`edges` に矢印を並べる。例えば見本の「読み上げ」から「音声と時刻」への関係は、次のように書く。

```json
{
  "from": "read", "to": "timing", "label": "計測"
}
```

- 各項目に固有の `id`、名前 `label`（6字以内）、補足 `detail`（10字以内）、読み上げ文 `text`（40字以内）を置く。`tts` は任意。IDは英数字で始め、英数字と `-` と `_` で64字以内にする。
- `from` と `to` は場面内の項目ID。矢印の `label` は任意で3字以内。両端が登場した時点で線を描く。読み上げ順を保ったまま、線の交差が少ない配置を選ぶ。
- 一つにつながる図を自動配置する。分岐、合流、複数の入力、循環、段を飛び越す矢印を組み合わせられる。同じ項目に戻るときは `from` と `to` に同じIDを書く。双方向は向きを変えて2本書く。
- 同じ向きの重複、存在しないID、孤立した項目は録音前に止める。分割前の図全体で参照先を調べる。
- 画面上の線と文字が読みやすいか、両方の `frames/sheet.png` で確認する。

#### 交差の削減と自動分割

[12項目の見本](../examples/network/video.json)は `python3 -m code_as_video new videos/duo --like network` で試せる。元の `video.json` には図を一つ書く。場面番号や矢印の経路は書かなくてよい。

- 同じ段の項目の並べ替えに加え、直線と折れ線の交点を数える。箱やラベルを避けられる候補の中から、交差が減る経路を選ぶ。図によっては交差が残る。
- 両スタイルで1画面に収まれば、そのまま表示する。予告と再掲を含め9項目、5段、各段3項目を超えるときや、線や文字が収まらないときは、読み順を保つ連続した場面に分ける。場面数、予告と再掲の合計、画面ごとの項目数の偏りの順で小さくする。
- 見本は前半7項目、後半5項目。後半の冒頭に「手描き版」と「札ならべ版」を再掲し、読み上げは「耳で確認」から続ける。17本の矢印は、それぞれの両端が初めてそろう場面で1回ずつ描く。戻る矢印も元の向きを保つ。
- 最初の場面は元のIDを使い、続きは `production_2` のように重複しないIDを付ける。図ごとに項目を原稿順に01から数え、各項目はどの場面でも同じ番号で表示する。手描き版では余白があれば下段に最大12個の番号を並べ、読み進めた位置にチェックを付ける。

#### 分岐と合流が多い図

[上映前の十のチェック](../examples/junction/video.json)は `python3 -m code_as_video new videos/duo --like junction` で試せる。「01 試写」から10項目へ分岐し、「12 上映開始」に合流する。20本の矢印は4場面に分かれる。

| 表示 | 意味 | 見本での使い方 |
|---|---|---|
| 予告・4枚目 | この図の4枚目で説明する項目 | 1〜3枚目で「12 上映開始」を手描き版では紫、札ならべ版では青で示す |
| 再掲・1枚目 | この図の1枚目で説明した項目 | 2〜4枚目で「01 試写」から分岐する線を描く |
| 原稿の補足 | 今回説明する項目 | 4枚目で「12 上映開始」に「十項目すべて合格」と添える |

- 再掲だけでは分割できない場合、矢印を両端のどちらかの説明に振り分ける。先に読む側で描くときは相手を予告する。予告と再掲は場面の最初から表示し、読み上げは元の順で1項目につき1回。矢印は元の向きとラベルを保ち、その場面で両端がそろったときに1回だけ描く。
- `check` で各場面の読み上げ、再掲、予告の件数が分かる。`script.md` の「場面をまたぐ項目」で、各項目を予告、説明、再掲する場面を追える。区切りが変わったら録音し直す。
- 振り分けを試すときは、各項目が担当する矢印を最大3本とする。つなげられる総数は3本を超えてよい。全ての矢印を振り分けられない場合や、どちらかのスタイルで余白を確保できない場合は録音前に止まる。関係をいくつかの図に分ける。

#### 循環と段を飛び越す矢印

[見本の台本](../examples/feedback/video.json)を `python3 -m code_as_video new videos/duo --like feedback` で写せる。台本の修正 → 再録音 → 組み立て → 音声の確認と進む図に、次の2本を加えている。

```json
[
  {"from": "edit", "to": "build", "label": "再利用"},
  {"from": "sound", "to": "edit", "label": "再修正"}
]
```

「再利用」は再録音を飛び越えて組み立てへ進む。「再修正」は音声の確認から台本の修正へ戻る。手描き版では図の上下、札ならべ版では左右の余白を使う。座標や折れ曲がる位置は自動で決まる。項目は `nodes` の順に一度ずつ読み上げる。

### 工程（process）

[工程の見本](../examples/process/video.json)は `python3 -m code_as_video new videos/duo --like process` で写せる。1場面に2〜4工程の `steps` を置く。

1工程は、操作とその結果を対にする。

```json
{
  "action": {"label": "声を録る", "detail": "一文ずつ読み上げる", "text": "次に、台本を一文ずつ読み上げます。"},
  "result": {"label": "音声と時刻", "detail": "話し始めと長さを記録", "text": "声と、話し始めの時刻と長さが残ります。"}
}
```

- `action` と `result` には画面の名前 `label`（6字以内）、補足 `detail`（11字以内）、読み上げ文 `text`（40字以内）をそれぞれ1行で書く。発音だけ変えるときは `tts` を添える。
- 操作、結果の順で各1句を生成し、各句の開始に合わせて表示する。`phrases`、`style`、座標や部品は書かない。


### 検査と再生成

- `python3 -m code_as_video check videos/duo --strict --style rakugaki --style fuda` で両版を検査する。手描き版で工程や関係図を使うと、図の各場面に10秒あたり15要素以上、少なくとも1場面に40要素以上が必要。小さな図だけでは不足する場合がある。引用だけの動画にはこの密度基準は適用されない。
- `script.md` と `voice.lock.json` はプロジェクト全体で共有する。表示だけ変えた場合や、録った声で別のデザインを作る場合は次の順で進める。矢印の変更で分割位置が変わったときや、読み上げや場面の順序を変えたときは `all` で録り直す。

```bash
python3 -m code_as_video script videos/duo
python3 -m code_as_video build videos/duo --style fuda
python3 -m code_as_video render videos/duo --style fuda
python3 -m code_as_video frames videos/duo --style fuda
```

`render` は直前に組んだ場面、`frames` は書き出し済みの動画を使う。肖像や座標を細かく指定する動画には、以下のスタイル固有の形式を使う。

## スタイル固有の台本

`slug`、`title`、`scenes`、場面の `id` と `phrases` は、どのスタイルでも同じ。場面の中の部品の書き方はスタイルごとに違う。この文書はらくがき図解（既定）のもの。札ならべ図解は [styles/fuda/DESIGN.md](../styles/fuda/DESIGN.md) と、見本 `styles/fuda/examples/`。本物の画像の取り込み（`assets.json`）は、どのスタイルでも [assets.md](assets.md)。

## 全体

解説の動画は、`slug`、`title`、`scenes` があれば作れる（見本は `styles/rakugaki/examples/dns-no-shikumi/`）。

```json
{
  "slug": "dns-no-shikumi",
  "title": "DNS のしくみ",
  "sources": ["RFC 1034", "RFC 1035"],
  "scenes": [ ... ]
}
```

人物の言葉を引用する動画は、`person` と `quote` を足す（見本は `styles/rakugaki/examples/yozan-nasebanaru/`）。

```json
{
  "slug": "yozan-nasebanaru",
  "title": "「為せば成る」の後半",
  "person": { "name": "上杉鷹山", "years": "1751–1822", "portrait": null },
  "quote": {
    "lines": ["為せば成る　為さねば成らぬ何事も", "成らぬは人の為さぬなりけり"],
    "circle": { "line": 1, "text": "為さぬ", "note": "＝やらない" },
    "source": "上杉鷹山が家臣に示したと伝わる歌",
    "attribution": "traditional"
  },
  "scenes": [ ... ]
}
```

| 項目 | 意味 |
|---|---|
| `slug` | 動画のファイル名になる名前。英数字と `-` `_` だけ（先頭は英数字、64字まで）。場面の `id` も同じ決まり |
| `style` | 見た目（`rakugaki` か `fuda`。書かなければ `rakugaki`）。`python3 -m code_as_video styles` で一覧 |
| `sources` | 内容の根拠にした資料の名前の配列（任意）。台本の確認表に出る |
| `person`、`quote` | 人物の言葉を引用する場面（`type` が `quote`）を使うときだけ書く。解説だけの動画には要らない |
| `person.portrait` | 肖像を使うなら `{ "asset": "assets.json の名前" }`（か `{ "file": "portrait.jpg" }`）。画像は動画のフォルダの `assets/` に置く。なければ `null` |
| `quote.lines` | 画面に出す引用。1行が1要素。原文のまま書く。行ごとに1つずつ `role: "quote"` の句を用意する。句の `text` は空白や句読点を除いてその行と一致させる |
| `quote.circle` | 要の語。`line` 行目の `text` にマーカーと楕円を付け、`note` を手書きで添える |
| `quote.source` | 出典。引用を使うなら必ず書く |
| `quote.attribution` | `"sourced"`（出典で確かめられる）か `"traditional"`（伝承。「伝」の印が付く） |

## 場面

```json
{
  "id": "s03",
  "type": "graph",
  "headline": "17歳で継いだ、借金の藩",
  "phrases": [
    { "text": "鷹山が十七歳で継いだ米沢藩は、", "tts": "ようざんが じゅうななさいで ついだ 米沢藩は、" },
    { "text": "大きな借金を抱えていました。" }
  ],
  "nodes": [ ... ], "edges": [ ... ], "states": [ ... ]
}
```

| 項目 | 意味 |
|---|---|
| `type` | `graph`（図を1つずつ足す）か `quote`（人物の言葉の引用） |
| `headline` | 左上の見出し。16字まで |
| `phrases[].text` | 字幕に出る文。1句は 20 字前後 |
| `phrases[].tts` | 声の道具に渡す読み。読み違える語だけ、かなに開く。なければ `text` を読む |
| `phrases[].role` | `quote` にすると、引用として遅く読み、前後に長い間を置く |

`quote` の場面は、`role` が `quote` の句を、`quote.lines` と同じ数だけ持つ。

## 出る時刻（at）

```json
"at": [1, "借金", 0.2]
```

「1番目の句（0から数える）の『借金』という語が読まれる時、そこから 0.2 秒あと」。語は、その句の `text` に入っている文字列をそのまま書く。語の代わりに `"$"` と書くと句の終わり。3つ目は省ける。時刻は、句の長さを字数で割って求めた見積もりなので、0.2 秒ほどずれることがある。

## 部品（nodes）

どの部品も `id`、`kind`、`pos`、`at` を持つ。`pos` は `[列, 行]` のマス目（小数も可）。1列は 540px、1行は 290px。

| kind | 見た目 | 項目 |
|---|---|---|
| `box` | 色の箱と字 | `label`、`fill`（色の役）、`icon`（箱の中の小さな絵。`server`、`db`、`doc`、`globe`、`clock`、`book`）、`img`（`icon` の代わりに本物のロゴ。`assets.json` の名前）、`sub`（箱の下の小さい字）、`slot_at`（先に点線の空き枠を出す時刻）、`compact`（`true` で番号などの短い字の箱を通常の最小幅より狭くできる。文字と余白は残る）、`w`、`h`、`size` |
| `stick` | 棒人間 | `label`、`pose`（`stand`、`hand`、`walk`、`sit`）、`h` |
| `pile` | 積み上がる札 | `items`（札の字の配列）、`fill`、`every`（1枚ごとの間隔の秒）、`label` |
| `counter` | 数え上がる数字 | `to`（目的の数）、`unit`、`fill`、`label`、`dur` |
| `chip` | 小さな札（問い合わせ、返事、合言葉など、行き来する物） | `label`、`fill`、`size` |
| `crowd` | 棒人間の群れ。1人ずつ増える | `n`（人数）、`cols`（1行の人数）、`label`、`every` |
| `bar` | 量のバー。伸びながら数字も増える | `to`（0〜100）、`label`、`unit`、`fill`、`w`、`dur` |
| `note` | 手書きの注。部品へ曲がった矢印が伸びる | `label`、`to`（指す部品の `id`。この注より前に書く）、`fill`、`size` |
| `text` | 枠のない手書きの字 | `label`、`fill`、`size` |
| `cite` | 原文の引用（活字の札） | `label`、`source`、`w` |
| `image` | 本物の画像（ロゴ、人の写真、紙面、画面） | `asset`（`assets.json` の名前）、`shape`（`card` 手描きの枠の白い札 / `circle` 丸い枠 / `cutout` 切り抜きのまま）、`w`（高さは縦横比から。`h` で決めてもよい）、`tilt`、`label`、`size` |

本物の画像を入れる所の決め方、`assets.json` の書き方、出典の扱いは [assets.md](assets.md)。

`fill` は blue、green、yellow、red、purple、orange、gray、white。使い分けは `styles/rakugaki/DESIGN.md`。

## 矢印（edges）

```json
{ "from": "a", "to": "b", "label": "言い換える", "at": [1, "言い換えて"], "flow": true }
```

`from` から `to` へ 0.4 秒で伸びる。`label` は伸びきったあとに出る。`flow` を付けると青い点が流れ続ける。`color` で線の色、`dash` で破線、`bend`（0.3 や -0.3）で曲げる向きと深さを変えられる。行きと戻りの矢印を分けるときは、戻りを曲げる。

## 状態（states）

```json
{ "node": "a", "to": "strike", "at": [1, "言い換えて", 0.4] }
```

| to | 起きること |
|---|---|
| 色の役（`red` など） | 箱がその色に変わる。`red` は × も付く（`"cross": false` で消せる） |
| `dim` | 白い幕で沈める |
| `strike` | 取り消し線 |
| `circle` | 赤い丸で囲む |
| `check` | 緑のチェック |

## 情報量の目安

手本にした動画は、同じ図に部品を足し続ける。数えると、図を組み始める場面で10秒あたり約 16 個の要素が出るか変わり、濃い場面は終わりに 40 個前後が画面にある。ここでも同じ水準をねらう。

- 1つの図を、場面を変えずに育てる。場面を変えると図が白紙に戻るので、話のまとまり1つを1場面（20 秒から 40 秒、句は 5 個から 10 個）にする
- 1句につき、部品か矢印か状態の変化を 2 つから 4 つ出す
- 箱には、小さな絵（`icon`）と下の字（`sub`）を付ける。やりとりは `chip` で見せ、言い足したいことは `note` で書き込む
- 要素の数え方は、箱とその字を別に数える（`python3 -m code_as_video check` が場面ごとに出す）

## 確かめ方

```bash
python3 -m code_as_video check <動画のフォルダ> --strict
```

語が句にない、部品の名前が違う、出典がない、といった誤りを全部ならべて返す。`--strict` を付けると、合格の基準（graph は各場面で 10 秒あたり 15 個以上、いちばん濃い場面は 40 個以上、重なりなし、画面に収まる）も判定し、届かなければ失敗にする。基準のくわしい説明は `docs/reproducibility.md`。
