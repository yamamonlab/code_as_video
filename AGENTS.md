# rakugaki-video — エージェント向けの案内

しくみの解説や名言を、手描き風の図解とAI音声の動画にするリポジトリ。Claude Code、Codex、Antigravity など、どのエージェントも同じ手順で動かす。

## 動画を作るとき

`skills/rakugaki-video/SKILL.md` を読み、その手順に従う。同じものが `.agents/skills/` と `.claude/skills/` にもあり、対応するエージェントは自動で見つける。

## 命令

```bash
python3 -m rakugaki doctor                    # 道具の版が、固定した版と同じか
python3 -m rakugaki new    <フォルダ>          # 合格した見本を写して始める
python3 -m rakugaki check  <フォルダ> --strict # 台本の誤りと、合格の基準（密度・重なり・収まり）
python3 -m rakugaki script <フォルダ>          # 人が読む台本 script.md
python3 -m rakugaki all    <フォルダ>          # 判定、声、組み立て、書き出し、コマの取り出しまで
npm test                                      # テストとゴールデン比較（声と書き出しは使わない。数秒）
```

## 置き場所

| 場所 | 中身 |
|---|---|
| `rakugaki/` | 道具の本体。`scenes.py` が絵、`voice.py` が声、`assemble.py` が組み立て、`render.py` が書き出し |
| `design-system/` | 見た目の決まり。値は `tokens.json`、理由は `DESIGN.md`、動きは `rakugaki-video.css` |
| `examples/` | 見本（解説と名言） |
| `videos/` | 自分の動画を置く所 |
| `docs/` | `video-json.md`（書き方）、`recipes.md`（場面の型）、`reproducibility.md`（再現のしくみ）、`extending.md`（拡張） |
| `versions.lock.json` | 固定している書体・声・道具の版 |
| `tests/golden/` | 合格した見本の記録 |
| `skills/` | スキルの正本。直したら `python3 scripts/sync_skill.py` で写しをそろえる |

## 守ること

- 鍵、パスワード、個人の情報、社内の名前や場所を、コード、文書、`video.json`、コミットに入れない。鍵は環境変数から読む。
- `build/`、`.cache/`、`node_modules/` を Git に入れない。書体、声のモデル、動画は同梱しない。
- 色や大きさをコードに直に書かず、`design-system/tokens.json` から読む。
- コードを直したら `npm test` を通す。絵が変わるとゴールデン比較が落ちる。意図した変更なら、見本を書き出してコマを確かめてから `python3 scripts/update_golden.py`。
- 合格の基準の値、テスト、ゴールデンの記録を、通すためだけに書き換えない。
