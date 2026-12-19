# 同じ水準を再現するしくみ

誰が、どのエージェントで作っても、合格した見本と同じ水準になるようにしてある。効いているのは4つ。

## 1. 合格の基準を機械が判定する

```bash
python3 -m code_as_video check <フォルダ> --strict
```

| 基準 | 値 | 根拠 |
|---|---|---|
| 10秒あたりに出る・変わる要素 | 15 個以上（どの場面も） | 手本の動画で、図を組み始める場面が約 16 個 |
| いちばん濃い場面の要素 | 40 個以上 | 手本の動画の濃い場面が 40〜50 個 |
| 部品どうし、部品と矢印の字、バーと群れの字、見出しの重なり | なし | 絵の中の細かい線どうしは見ていない。コマで確かめる |
| 矢印が、つないでいない部品や字の上を通ること | なし | |
| 図の広がり | 箱の字が 28px 以上で画面に収まること | |

`all` は、声を録る前（見積もり）と録った後（実測）の2回これを判定し、届かなければ止まる。下書きとして先へ進めたいときだけ `--draft` を付ける。

要素の数え方は、箱とその字を別に数える（手本の動画を数えたときと同じ）。値は `styles/rakugaki/check.py` の `DENSE` と `BIG`。

機械が見ないものもある。字の誤り、事実の誤り、図として分かりやすいか、色の役が合っているか。これは `frames` で取り出したコマを人が見て確かめる。

## 2. 声の時刻を記録する

図が出る時刻は、声の長さで決まる。声を録るたびに長さが変わると、絵も変わる。そこで、録った時刻を `voice.lock.json` に書いて Git に入れる。

- `voice` は、録り直した長さを記録と比べ、0.3 秒より大きく違う場面を知らせる
- 記録には、台本の指紋（場面の id と、句の文・役・読ませ方の sha256）を入れる。台本を直すと指紋が合わなくなる。合わない記録と、時刻のつじつまが合わない記録（句より短い場面、読めない速さ）は使わない。直したら `voice --update-lock`
- 声の道具を入れていない人や CI は、この記録を使って点検とゴールデン比較ができる

## 3. 道具の版を固定する

`versions.lock.json` に、書体、声のモデル、Python のパッケージ、HyperFrames の版と sha256 を書いてある。

- `scripts/fetch_fonts.py` と `scripts/fetch_kokoro.sh` は、取ってきたものを sha256 で照合し、違えば止まる
- Irodori-TTS は、コードの commit とモデルの revision を固定している。声は、説明文と種から最初に作った参照の声（`.cache/irodori-voice/`）で全部の句を読む。機種が違うと、同じ種でも声が少し変わる。そろえたいときは参照の WAV を渡して `--tts-opt ref=声.wav`
- `requirements.txt` と `package-lock.json` は同じ版に固定してある（`npm ci`、`pip install -r requirements.txt`）
- `python3 -m code_as_video doctor` が、手元の版と固定した版を比べて一覧にする

固定していないもの：Irodori が初回に自分で取る2つのモデル（音の符号化の `Semantic-DACVAE-Japanese-32dim` と、電子透かしの SilentCipher）の版。変わると声がわずかに変わることがある。

FFmpeg とブラウザの版も固定していない。音量の整えと絵の描画に使うので、版が違うと音と画素がわずかに変わる。図の内容と時刻は変わらない。

## 4. ゴールデン比較

`tests/golden/golden.json` に、らくがき図解の合格した見本3本の「場面の HTML の sha256」と「場面ごとの要素の数」、それに `styles/rakugaki/` の値と動きの sha256 を記録してある。`npm test` が、いまのコードから同じものが出るかを比べる。札ならべ図解（`styles/fuda/`）には、まだゴールデン比較と合格の基準がない。いまは台本の点検（型、時刻、実際に組めるか）と、コマを目で見る確かめだけ。

絵を意図して変えたとき：

1. 見本を書き出す（`python3 -m code_as_video all styles/rakugaki/examples/<名前>`）
2. `build/frames/sheet.png` を目で見て確かめる
3. `python3 scripts/update_golden.py` で記録を更新し、変えた理由を PR に書く

## CI

`.github/workflows/ci.yml` が、PR ごとに `npm test` と同じテストと、どのスタイルの見本にも `check --strict` を実行する。声・書体・書き出しは使わないので、数秒で終わる。必須チェックにするには、GitHub の Settings、Branches で `main` に保護ルールを作り、`quality` を必須に選ぶ。

## 新しい動画が同じ水準になる流れ

```
new → 台本を書く → check --strict → script（人が読む）→ all（判定つき）→ frames（人が見る）
```

型は `docs/recipes.md`、手順は `skills/code-as-video/SKILL.md`。
