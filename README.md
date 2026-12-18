# rakugaki-video

しくみの解説や名言を、手描き風の図解とAI音声で伝える動画を作る道具。台本と図の指示を1つの JSON に書くと、声を録り、声の長さに合わせて図を1つずつ出す動画（MP4）ができる。

Hand-drawn explainer videos with AI narration. Write one JSON script, and the tool records narration, measures it, and renders an MP4 in which each box, arrow and label appears on the word that names it. Scenes are plain HTML and CSS, rendered with HyperFrames. Documentation is in Japanese.

- 図は、話に出た瞬間に1つずつ現れる。秒数を手で書く所はない
- 手書きの書体と淡い色の箱。引用した原文だけ活字にして、本人の言葉と解説を見分けられる
- 題材は選ばない。しくみの解説、手順の説明、名言の紹介などを、同じ台本の形で書ける
- Claude Code、Codex、Antigravity などのエージェントが、同じスキルで作れる
- 声の道具、図の部品、場面の型、見た目を足せる

## 準備

要るもの：Python 3.10 以上（3.13 で確認）、Node.js 22 以上、FFmpeg、Chrome か Chromium。

```bash
npm ci                             # HyperFrames（書き出し）。版は package-lock.json のとおり
pip install -r requirements.txt    # 書体の処理と、下書きの声
python3 scripts/fetch_fonts.py     # 書体を .cache/fonts/ に取ってくる（約 30MB）
bash scripts/fetch_kokoro.sh       # 下書きの声のモデルを .cache/kokoro/ に（約 340MB）
python3 -m rakugaki doctor         # 道具の版が、固定した版と同じかを確かめる
```

声の道具を入れずに絵だけ確かめるなら、`requirements.txt` の上2行（fonttools、brotli）だけでよい。その場合は `--tts silent` を付ける。

書き出しに使うブラウザを指定するときは、環境変数 `HYPERFRAMES_BROWSER_PATH` に場所を入れる。

## 作る

```bash
python3 -m rakugaki all examples/dns-no-shikumi
```

`examples/dns-no-shikumi/build/dns-no-shikumi.mp4` ができる。1本（約 70 秒）で 3 分ほどかかる。

`all` は、合格の基準（情報量、重なり、収まり）を判定してから進み、届かなければ止まる。終わると `build/frames/sheet.png` に、場面ごとのコマが並ぶ。

1段ずつ進めるとき：

```bash
python3 -m rakugaki new    videos/<名前>            # 合格した見本を写して始める
python3 -m rakugaki check  <フォルダ> --strict      # 台本の誤りと、合格の基準
python3 -m rakugaki script <フォルダ>               # 人が読む台本 script.md
python3 -m rakugaki voice  <フォルダ> --tts kokoro  # 声を録る（silent なら無音）
python3 -m rakugaki build  <フォルダ>               # 場面を組む
python3 -m rakugaki render <フォルダ>               # MP4 に書き出す
python3 -m rakugaki frames <フォルダ>               # 場面ごとのコマを取り出す
python3 -m rakugaki assets <フォルダ>               # 使う画像（ロゴ・写真・紙面）の一覧と、入れると伝わりやすそうな所
```

自分の動画は、`new` で作った `videos/<名前>/video.json` を書き換える。書き方は [docs/video-json.md](docs/video-json.md)、場面の組み立て方は [docs/recipes.md](docs/recipes.md)。実在の会社・製品・人・論文・画面が出るなら、描かずに本物のロゴや写真を入れられる（[docs/assets.md](docs/assets.md)）。

## 同じ水準を再現するしくみ

誰がどのエージェントで作っても見本と同じ水準になるよう、4つを入れてある。くわしくは [docs/reproducibility.md](docs/reproducibility.md)。

- **合格の基準を機械が判定する。** どの場面も 10 秒あたり 15 個以上の要素、いちばん濃い場面は 40 個以上、重なりなし
- **声の時刻を記録する。** `voice.lock.json` を Git に入れ、録り直しても絵が変わらないようにする
- **道具の版を固定する。** 書体、声のモデル、パッケージの版と sha256 を `versions.lock.json` に書き、取得時に照合する
- **ゴールデン比較。** 合格した見本3本と同じ絵がいまのコードから出るかを、テストと CI が比べる

## エージェントに頼む

このリポジトリを開いて、「〇〇のしくみを解説する動画を作って」「〇〇の名言で動画を作って」と頼む。スキルが手順（事実と出典を確かめる、台本を見せる、作る、コマを見て確かめる）を案内する。

| エージェント | スキルを探す場所 |
|---|---|
| Claude Code | `.claude/skills/rakugaki-video/` |
| Codex | `.agents/skills/rakugaki-video/` |
| Antigravity | `.agents/skills/rakugaki-video/` |
| そのほか | `AGENTS.md` から `skills/rakugaki-video/SKILL.md` を読む |

正本は `skills/` にある。直したら `python3 scripts/sync_skill.py` で写しをそろえる。

## しくみ

```
video.json ─ check ─ voice ───────── build ─────────── render ─ MP4
             確かめる 句ごとに録って   声の実測から、図が   HyperFrames
                     長さを測る       出る時刻を決める
```

| 場所 | 中身 |
|---|---|
| `rakugaki/` | 道具の本体（Python） |
| `design-system/` | 見た目の決まり。[DESIGN.md](design-system/DESIGN.md)、`tokens.json`、`rakugaki-video.css` |
| `examples/` | 見本 3 本（解説 1 本、名言 2 本） |
| `docs/` | [video.json の書き方](docs/video-json.md)、[場面の型](docs/recipes.md)、[再現のしくみ](docs/reproducibility.md)、[拡張のしかた](docs/extending.md) |
| `skills/` | エージェント用のスキル |

動きは CSS の `@keyframes` だけで書いてあり、JavaScript の時計を使わない。どのコマに飛んでも同じ絵になるので、書き出しがずれない。

## 広げる

声の道具、図の部品、場面の型、状態、見た目は、それぞれ1か所に登録して足せる。[docs/extending.md](docs/extending.md) に例がある。好きな読み上げコマンドは、コードを書かずにつなげる。

```bash
python3 -m rakugaki voice <フォルダ> --tts command --tts-opt cmd="mytts --text {text} --out {out}"
```

## いまできないこと

- 図が出る時刻は、句の長さを字数で割った見積もり。語と 0.2 秒ほどずれることがある
- 場面の型は、図を足していく `graph` と、人物の言葉を引用する `quote` の2つ。年表や比較表などは、型を足して作る
- 縦長（1080 × 1920）は未対応
- 同梱の声（kokoro）は下書き向け。固有名詞の読みを誤ることがあり、`tts` にかなで書いて直す
- BGM、効果音は入らない
- 肖像は同梱しない。引用の場面では、丸い枠に人の印が出る

## テスト

```bash
npm test
```

声と書き出しを使わない所を確かめる（数秒）。部品、点検、機密の点検、合格した見本とのゴールデン比較が入っている。

## ライセンス

コードと文書は [MIT License](LICENSE)。書体、HyperFrames、声のモデルは同梱せず、それぞれのライセンスで配られている。くわしくは [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。

事実と引用は出典を確かめ、肖像やロゴは権利を確かめてから入れること。
