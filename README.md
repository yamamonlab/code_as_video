# code-as-video

解説動画を、コードのように書いて作る道具。台本を JSON に書くと、声を録り、声の長さに合わせて絵が動く動画（MP4）ができる。絵は場面ごとに1から描いても、用意したスタイルの部品で組んでもよい。

Explainer videos as code. Write one JSON script, and the tool records narration, measures it, and renders an MP4 in which each diagram element appears on the word that names it. Draw any scene from scratch in HTML, SVG, Canvas or WebGL, or use the plug-in styles (hand-drawn `rakugaki`, card-board `fuda`) as ready-made samples. Rendered with HyperFrames. Documentation is in Japanese.

- 図は、話に出た瞬間に1つずつ現れる。秒数を手で書く所はない
- 場面ごとに、絵を1から自由に描ける（[自由に描く場面](docs/free-scenes.md)）。登場人物、カメラ、昼と夜、縦長の画面、音楽と効果音も
- 部品で手早く作るなら、スタイルを選ぶ。手描き風の **らくがき図解**（`rakugaki`）と、罫線紙に札を並べて組み替える **札ならべ図解**（`fuda`）
- 実在の会社・製品・人・論文が出てきたら、描かずに本物のロゴや写真を取り込める。出所と条件は一覧に残る
- 題材は選ばない。しくみの解説、手順の説明、名言の紹介などを、同じ台本の形で書ける
- Claude Code、Codex、Antigravity などのエージェントが、同じスキルで作れる
- スタイル、声の道具、図の部品、場面の型を足せる

| らくがき図解（`rakugaki`） | 札ならべ図解（`fuda`） |
|---|---|
| 手書きの箱と矢印を、1つの図に足していく。カメラが少しずつ引く。引用は活字 | 生成りの罫線紙に白い札を並べ、状態を変え、札を飛ばして組み替える |
| 見本: `styles/rakugaki/examples/`（解説 1 本、名言 2 本） | 見本: `styles/fuda/examples/`（かな漢字変換、画像の取り込み） |

自由に描く場面の見本は `styles/free/examples/dns-town`。らくがき図解の `dns-no-shikumi` と同じ台本を、町をたずね回る配達員の話として描いている。スタイルも見本も、出発点として使うもので、従う決まりではない。

## 準備

要るもの：Python 3.10 以上（3.13 で確認）、Node.js 22 以上、FFmpeg、Chrome か Chromium。

```bash
npm ci                             # HyperFrames（書き出し）。版は package-lock.json のとおり
pip install -r requirements.txt    # 書体の処理と、軽い下書きの声（kokoro）
python3 scripts/fetch_fonts.py     # 書体を .cache/fonts/ に取ってくる（約 35MB）
python3 -m code_as_video doctor    # 道具の版が、固定した版と同じかを確かめる
```

エージェントに話者が映らない日本語の図解解説を依頼すると、指定がなければ[アカリ一人の会話調](docs/scenario-guide.md)で制作する。参照音声9本と基準の冒頭音声を使う。素材はローカル保管で、通常の CLI の既定音声は変わらない。

標準の声は [Irodori-TTS v5](https://github.com/Aratako/Irodori-TTS)（手元で動く。モデルは約 5GB）。入れ方は [docs/extending.md](docs/extending.md) の「Irodori」。軽い下書きの声でよければ、`bash scripts/fetch_kokoro.sh`（約 340MB）のあと `--tts kokoro` を付ける。

声の道具を入れずに絵だけ確かめるなら、`requirements.txt` の上2行（fonttools、brotli）だけでよい。その場合は `--tts silent` を付ける。

単語同期を使う場合のみ、解析用 Python 3.12 に [requirements-word-sync.txt](requirements-word-sync.txt) の依存をそろえ、[指定版のモデルを配置](docs/video-json.md#録音から単語時刻を取得する)する。録音と解析を別の環境で実行してもよい。`python3.12 -m code_as_video doctor --word-sync` でライブラリの版とモデルの中身を検査する。

書き出しに使うブラウザを指定するときは、環境変数 `HYPERFRAMES_BROWSER_PATH` に場所を入れる。

## 同じ台本を2つのデザインで書き出す

共通台本では、説明する内容と読み上げ文を書けば、各スタイルが配置と動きを決める。1本の中で工程、引用、関係図の場面を組み合わせられる。

| 見本 | 書く内容 | 始め方 |
|---|---|---|
| [工程の説明](examples/process/video.json) | 操作と結果の組 | `new videos/duo --like process` |
| [引用と関係図](examples/relations/video.json) | 出典付きの引用、8項目が3つの経路に分かれて合流する図 | `new videos/duo --like relations` |
| [循環と段を飛び越す矢印](examples/feedback/video.json) | 再録音を省く「再利用」と、確認から台本へ戻る「再修正」 | `new videos/duo --like feedback` |
| [交差の削減と自動分割](examples/network/video.json) | 一つの台本から二つの動画を作り、両方を確認する図 | `new videos/duo --like network` |
| [分岐・合流が多い図](examples/junction/video.json) | 上映前に10項目を確かめ、すべてそろったら上映する図 | `new videos/duo --like junction` |
| [密集した関係図](examples/dense/video.json) | 7つの島が互いに絵はがきを送る図。双方向で計42本 | `new videos/duo --like dense` |
| [十二の島の気象だより](examples/weather/video.json) | 12の島が観測結果を送り合う132本の関係を2枚の表で表示 | `new videos/duo --like weather` |

[七つの島の絵はがき](examples/dense/video.json)を2つのデザインで作る。7つの島がそれぞれほかの6島に1枚ずつ送る。1枚目は「01 浜の島」を中心に、届く絵はがきと送る絵はがきを見せる。全10場面のうち3場面は「続き」として図だけを見せる。読み上げは各項目1回で、`script.md` に予告と再掲の一覧が付く。

```bash
python3 -m code_as_video new videos/duo --like dense
python3 -m code_as_video check videos/duo --strict --style rakugaki --style fuda
python3 -m code_as_video script videos/duo
python3 -m code_as_video all videos/duo --style rakugaki --style fuda
```

`all` は両方の配置を確認し、音声を一度録り、実測でもう一度両方を検査する。`videos/duo/build/` に次のファイルができる。

| 出力 | 内容 |
|---|---|
| `audio/`、`segments.json` | 共通の音声と読み上げ時刻 |
| `rakugaki/duo.mp4` | 左から右に描き、交差する矢印を上下の余白へ回す |
| `fuda/duo.mp4` | 上から下に札を並べ、交差する矢印を左右の余白へ回す |
| 各スタイルの `frames/sheet.png`、`timing.json` | 画面と場面の時刻を確認する資料。13場面目からは `sheet_2.png`、`sheet_3.png` と続く |

`--style` を省くと `rakugaki` だけを作る。`all` は毎回録音する。表示だけを直して録音を再利用するときは、[共通台本の書き方](docs/video-json.md#共通台本)の手順で `build` から進める。

### 説明中の項目と矢印を強調する

[図書館の予約](examples/highlights/video.json)では、関係図に `"highlights": "auto"` を加えている。読み上げに合わせて、項目の枠が太くなり、そこまでの線と折り返す矢印が際立つ。

```bash
python3 -m code_as_video new videos/library --like highlights
python3 -m code_as_video check videos/library --strict --style rakugaki --style fuda
python3 -m code_as_video script videos/library
python3 -m code_as_video all videos/library --style rakugaki --style fuda --tts silent
```

関係表では、説明中の行と、説明文から終点を一つに絞れるときのマスを示す。特定のマスを選ぶなら、[強調の指定](docs/video-json.md#説明中の項目や関係の強調)に始点と終点のIDを書く。座標や秒数、分割後のページ番号を調べる必要はない。

### 略称と言い換えを読み上げ順に追う

[共通台本の見本](examples/sequence/video.json)は `"highlights": "sequence"` を使う。「映像と音声、両方を確かめたら完成です」の一文で、映像の確認、音声の確認、完成の順に枠と矢印が切り替わる。項目ごとの `aliases` に「映像」「音声」などの呼び方を登録できる。[照合と切り替えの規則](docs/video-json.md#略称や言い換えを読み上げ順に強調する)

```bash
python3 -m code_as_video new videos/revision --like sequence
python3 -m code_as_video check videos/revision --strict --style rakugaki --style fuda
python3 -m code_as_video script videos/revision
python3 -m code_as_video all videos/revision --style rakugaki --style fuda --tts silent
```

### 説明文から別名を探し、録音に合わせて強調する

`python3 -m code_as_video suggest examples/feedback` で「映像の確認」に対する「映像」「文字や矢印」などを抽出する。根拠の文を読み、使う候補だけ各項目の `aliases` に加える。上の `sequence` は採用後の見本。

音声付きで作るときは、[単語同期の準備と制約](docs/video-json.md#録音から単語時刻を取得する)を確認し、上の無音の `all` を次の命令に替える。

```bash
python3 -m code_as_video all videos/revision --word-sync --style rakugaki --style fuda
```

録音済みなら `python3 -m code_as_video align videos/revision` で時刻だけを更新し、両デザインを `build`、`render`、`frames` の順に作り直せる。候補抽出だけなら音声モデルは要らない。

### 大きな図を短く見せる

同じ `graph` の書式で、特に密集した図は[関係表](docs/video-json.md#関係表)に自動で切り替わる。左の行が始点、上の列が終点。行ごとに読み上げ、複数の相手が同じ関係なら連番でまとめる。全ての接続は `script.md` で1本ずつ確認できる。

64拠点の配送経路を例に、すべての矢印に異なる3桁のコードを付けた動画を作れる。1画面に始点8件、終点は上下に16件ずつ。4,096本を16場面で表示する。数字や色の読み方は[2段の関係表](docs/video-json.md#2段の関係表)を参照。

| 入力 | 項目 | 矢印 | ラベル | 場面 | 各スタイルの動画 |
|---|---:|---:|---|---:|---|
| `24` | 24 | 553 | 4種類 | 9 | `demo.mp4` |
| `64` | 64 | 4,096 | すべて同じ | 8 | `demo.mp4` |
| `dispatch` | 64 | 4,096 | すべて異なる | 16 | `dispatch.mp4` |
| `itinerary` | 64 | 4,096 | 同じ行の複数の配送先を順に強調 | 16 | `itinerary.mp4` |
| `guided` | 64 | 4,096 | 同じ配送図で行とマスを強調 | 16 | `guided.mp4` |

次の例は新しいフォルダに2つのスタイルで無音動画を作る。出力先は `videos/large-dispatch/build/<スタイル>/dispatch.mp4`。他の見本を試すときは `dispatch` を `24`、`64`、`guided`、`itinerary` のいずれかに置き換える。

```bash
mkdir -p videos
n=dispatch
dir="videos/large-$n"
mkdir "$dir" &&
  python3 scripts/large_graph.py "$n" > "$dir/video.json" &&
  python3 -m code_as_video check "$dir" --strict --style rakugaki --style fuda &&
  python3 -m code_as_video script "$dir" &&
  python3 -m code_as_video all "$dir" --style rakugaki --style fuda --tts silent
```

同じ64項目でも、同じ関係が連続すれば列をまとめられる。全ラベルが異なる場合は1本ずつ個別のマスで表示する。

## スタイル固有の台本で作る

```bash
python3 -m code_as_video all styles/rakugaki/examples/dns-no-shikumi
```

`styles/rakugaki/examples/dns-no-shikumi/build/dns-no-shikumi.mp4` ができる。1本（約 70 秒）で 3 分ほどかかる。

札ならべ図解の見本は `python3 -m code_as_video all styles/fuda/examples/kana-kanji-henkan`。

`all` は、重なりと収まり、足りない素材を点検してから進み、誤りがあれば止まる。終わると `build/frames/sheet.png` に、場面ごとのコマが並ぶ。

1段ずつ進めるとき：

```bash
python3 -m code_as_video styles                         # 使えるスタイルと見本の型
python3 -m code_as_video new    videos/<名前>            # 見本を写して始める（--style fuda で札ならべ、--style free で白紙から）
python3 -m code_as_video check  <フォルダ> --strict      # 台本の誤り、重なり、足りない素材
python3 -m code_as_video script <フォルダ>               # 人が読む台本 script.md
python3 -m code_as_video voice  <フォルダ>               # 声を録る（--tts kokoro で下書きの声、silent で無音）
python3 -m code_as_video build  <フォルダ>               # 場面を組む
python3 -m code_as_video look   <フォルダ>               # 書き出す前に画面を見る。字のはみ出し・重なりも測る
python3 -m code_as_video render <フォルダ>               # MP4 に書き出す
python3 -m code_as_video frames <フォルダ>               # 場面ごとのコマを取り出す
python3 -m code_as_video assets <フォルダ>               # 使う画像（ロゴ・写真・紙面）の一覧と、入れると伝わりやすそうな所
python3 -m code_as_video build  <フォルダ> --draft       # まだ無い画像を点線の枠にして組む（下書き）
```

`new` は台本に一致する見本の `voice.lock.json` と、再配布できると指定した見本素材も写す。自分の動画は、`new` で作った `videos/<名前>/video.json` を書き換える。書き方は [docs/video-json.md](docs/video-json.md)、場面の組み立て方は [docs/recipes.md](docs/recipes.md)。実在の会社・製品・人・論文・画面が出るなら、描かずに本物のロゴや写真を入れられる（[docs/assets.md](docs/assets.md)）。

## 同じ動画を再現するしくみ

同じ台本から、誰がどのエージェントで作っても同じ動画が出るよう、4つを入れてある。絵の作り方はそろえない。くわしくは [docs/reproducibility.md](docs/reproducibility.md)。

- **壊れる所だけを機械が止める。** 演出の時刻、部品の重なり、画面からのはみ出し、素材の出所を確かめる。要素の数などは「目安」として知らせ、止めない。`look` が実際の画面で、字の切れ、はみ出し、重なりを測る
- **声の時刻を記録する。** `voice.lock.json` を Git に入れ、再録音時に場面の長さの差を知らせる。描画は最新の録音に合わせる
- **道具の版を固定する。** 書体、声のモデル、パッケージの版と sha256 を `versions.lock.json` に書き、取得時に照合する
- **ゴールデン比較。** 両スタイルの見本5本で、場面のHTMLやスタイルが変わっていないかを、テストと CI が比べる

## エージェントに頼む

このリポジトリを開いて、「〇〇のしくみを解説する動画を作って」「〇〇の名言で動画を作って」と頼む。スキルが手順（事実と出典を確かめる、台本を見せる、作る、コマを見て確かめる）を案内する。

| エージェント | スキルを探す場所 |
|---|---|
| Claude Code | `.claude/skills/code-as-video/` |
| Codex | `.agents/skills/code-as-video/` |
| Antigravity | `.agents/skills/code-as-video/` |
| そのほか | `AGENTS.md` から `skills/code-as-video/SKILL.md` を読む |

正本は `skills/` にある。直したら `python3 scripts/sync_skill.py` で写しをそろえる。

## しくみ

```
video.json ─ check ─ voice ───────── build ─────────────── render ─ MP4
assets.json  確かめる 句ごとに録って   声の実測から、図が       HyperFrames
                     長さを測る       出る時刻を決める
                                      （場面の HTML はスタイルが作る）
```

土台（`code_as_video/`）が、台本の検査、声、画像の取り込み、書体、組み立て、書き出しを受け持つ。スタイル（`styles/<名前>/`）は「場面の HTML を作る」ことと、そのスタイルの点検だけを受け持つ。スタイル固有の台本で札ならべを選ぶときは `"style": "fuda"` と書き、図の指示も札ならべの `items` 形式で書く。リポジトリの外に置いたスタイルも、環境変数 `CODE_AS_VIDEO_STYLES` で読める。

| 場所 | 中身 |
|---|---|
| `code_as_video/` | 土台（Python） |
| `styles/rakugaki/` | らくがき図解。[DESIGN.md](styles/rakugaki/DESIGN.md)、`tokens.json`、`rakugaki.css`、点検と目安、見本 3 本 |
| `styles/fuda/` | 札ならべ図解。[DESIGN.md](styles/fuda/DESIGN.md)、`tokens.json`、`fuda.css`、点検、見本 2 本 |
| `styles/free/` | 決まった見た目を持たないスタイル。白紙の始まりと、町の配達員で DNS を見せる見本 |
| `docs/` | [自由に描く場面と音](docs/free-scenes.md)、[video.json の書き方](docs/video-json.md)、[場面の型](docs/recipes.md)、[本物の画像の取り込み](docs/assets.md)、[再現のしくみ](docs/reproducibility.md)、[拡張のしかた](docs/extending.md) |
| `skills/` | エージェント用のスキル |

スタイルの動きは CSS の `@keyframes`、自由に描く場面は時刻 t の関数で書き、実際の時計を使わない。どのコマに飛んでも同じ絵になるので、書き出しがずれない。

## 広げる

スタイル、声の道具、図の部品、場面の型、状態、見た目は、それぞれ1か所に登録して足せる。[docs/extending.md](docs/extending.md) に例がある。好きな読み上げコマンドは、コードを書かずにつなげる。

```bash
python3 -m code_as_video voice <フォルダ> --tts command --tts-opt cmd="mytts --text {text} --out {out}"
```

## いまできないこと

- 図が出る時刻は、句の長さを字数で割った見積もり。語と 0.2 秒ほどずれることがある
- らくがき図解の場面の型は、図を足していく `graph` と、人物の言葉を引用する `quote` の2つ。年表や比較表などは、型を足すか、自由に描く場面で作る
- 札ならべの自動判定は、移動中の札やパネル内部、画像の回転、細かな文字のはみ出しを網羅しない。コマを目で見て確かめる
- 共通台本の関係図は最大64項目。1画面に9項目、5段、各段3項目までを目安に[自動分割](docs/video-json.md#交差の削減と自動分割)する。矢印が多いときは[図の続き](docs/video-json.md#密集した関係図)を自動で挟む。場面数と動画の長さを録音前に確認する
- 縦長（1080 × 1920）は、全部の場面を自由に描く動画だけで使える。スタイルの部品は横長だけ
- 声は固有名詞などの読みを誤ることがあり、`tts` にかなで書いて直す。見本の `voice.lock.json` と違う声で録ると長さの違いが注意に出る（動画は録った声に合う）
- BGM、効果音は入らない
- 肖像やロゴは同梱しない。使うときは動画ごとに `assets/` に置き、`assets.json` に出所と条件を書く。手描き版の共通引用には文書の印が出る。人物の肖像を使う場合はスタイル固有の台本を使う

## テスト

```bash
npm test
```

声と書き出しを使わない所を確かめる（数秒）。部品、点検、機密の点検、合格した見本とのゴールデン比較が入っている。

書体・HyperFrames・FFmpeg・ブラウザがある環境では `python3 -m unittest tests.render_smoke` で両スタイルの短い場面を無音で書き出せる。一時フォルダで `new` と `all` を実行し、解像度、コマ数、映像と音声の長さ、確認用のコマ一覧を検査する。

## ライセンス

コードと文書は [MIT License](LICENSE)。書体、HyperFrames、声のモデルは同梱せず、それぞれのライセンスで配られている。くわしくは [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。

事実と引用は出典を確かめ、肖像やロゴは権利を確かめてから入れること。
