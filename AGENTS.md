# code-as-video — エージェント向けの案内

1つの JSON（台本と図の指示）から、声に合わせて図が動く解説動画（MP4）を作るリポジトリ。見た目はスタイルとして選べる（いまは `rakugaki` と `fuda`）。Claude Code、Codex、Antigravity など、どのエージェントも同じ手順で動かす。

## 動画を作るとき

`skills/code-as-video/SKILL.md` を読み、その手順に従う。同じものが `.agents/skills/` と `.claude/skills/` にもあり、対応するエージェントは自動で見つける。

複数の見た目を比べる場合は共通台本を使う。工程は `new videos/duo --like process`、引用と関係図は `new videos/duo --like relations`、循環と段を飛び越す矢印は `new videos/duo --like feedback`、交差の削減と自動分割は `new videos/duo --like network`、分岐や合流の多い図は `new videos/duo --like junction`、密集した総当たりの図は `new videos/duo --like dense`、大きな図の関係表は `new videos/duo --like weather` で始める。略称・言い換えを読み上げ順に追う見本は `new videos/duo --like sequence`。説明中の項目・矢印の強調は `new videos/duo --like highlights`、表のマスの強調は `python3 scripts/large_graph.py guided` を試す。全4,096本で異なるラベルを使う場合の見本は `python3 scripts/large_graph.py dispatch` で生成できる。分割後の読み順、予告と再掲、読み上げのない続きは `script.md` で確認する。書式は [docs/video-json.md](docs/video-json.md#共通台本)。`check --strict` と `all` に `--style rakugaki --style fuda` を付ける。音声を共有し、成果物は `build/<スタイル>/` ごとに確認する。

## 命令

```bash
python3 -m code_as_video doctor                         # 道具の版が、固定した版と同じか
python3 -m code_as_video styles                         # 使えるスタイルと見本の型
python3 -m code_as_video new    <フォルダ> [--style 名前] # 合格した見本を写して始める
python3 -m code_as_video check  <フォルダ> --strict      # 台本の誤りと、合格の基準（基準のあるスタイルだけ）
python3 -m code_as_video assets <フォルダ>               # 使う画像の一覧と、入れると伝わりやすそうな所
python3 -m code_as_video script <フォルダ>               # 人が読む台本 script.md
python3 -m code_as_video all    <フォルダ>               # 判定、声、組み立て、書き出し、コマの取り出しまで
npm test                                                # テストとゴールデン比較（声と書き出しは使わない。数秒）
```

## 置き場所

| 場所 | 中身 |
|---|---|
| `code_as_video/` | 土台。`check.py` が共通の点検、`voice.py` が声（句の間は `voice.json`）、`assets.py` が画像、`assemble.py` が組み立て、`render.py` が書き出し、`styles.py` がスタイルの読み込み |
| `styles/rakugaki/` | らくがき図解。`scenes.py` が絵、`check.py` が点検と合格の基準、値は `tokens.json`、動きは `rakugaki.css`、理由は `DESIGN.md`、見本は `examples/` |
| `styles/fuda/` | 札ならべ図解。時刻、画面内の配置、重なり、文字サイズを点検 |
| `videos/` | 自分の動画を置く所 |
| `docs/` | `video-json.md`（書き方）、`recipes.md`（場面の型）、`assets.md`（本物の画像の取り込み）、`reproducibility.md`（再現のしくみ）、`extending.md`（スタイルや部品の足し方） |
| `versions.lock.json` | 固定している書体・声・道具の版 |
| `tests/golden/` | 両スタイルの合格した見本の記録 |
| `skills/` | スキルの正本。直したら `python3 scripts/sync_skill.py` で写しをそろえる |

## 守ること

- 鍵、パスワード、個人の情報、社内の名前や場所を、コード、文書、`video.json`、`assets.json`、コミットに入れない。鍵は環境変数から読む。
- `build/`、`.cache/`、`node_modules/`、`videos/*/assets/` を Git に入れない。書体、声のモデル、動画、他社のロゴや写真は同梱しない。
- 色や大きさをコードに直に書かず、そのスタイルの `tokens.json` から読む。
- HTML に入る字は必ず置き換える。数を入れる所は、そのスタイルの `check.py` で数だと確かめる。
- コードを直したら `npm test` を通す。絵が変わるとゴールデン比較が落ちる。意図した変更なら、見本を書き出してコマを確かめてから `python3 scripts/update_golden.py`（札ならべは `--fuda` を付ける）。
- 合格の基準の値、テスト、ゴールデンの記録を、通すためだけに書き換えない。
