# 第三者の成果物について

このリポジトリのコードと文書は MIT License（`LICENSE`）。下の成果物はこのリポジトリに**入っていない**。使う人の手元に、スクリプトまたはパッケージ管理が取ってくる。それぞれのライセンスに従って使うこと。

| 成果物 | 使い道 | ライセンス | 取り方 |
|---|---|---|---|
| Excalifont | 手書きの英数字 | SIL Open Font License 1.1 | `scripts/fetch_fonts.py`（npm の `@excalidraw/excalidraw` から） |
| Xiaolai（小赖字体） | 手書きの日本語・漢字 | SIL Open Font License 1.1 | `scripts/fetch_fonts.py`（npm の `@fontsource/xiaolai` から） |
| Shippori Mincho | rakugaki の引用した原文（活字）、fuda の札の字 | SIL Open Font License 1.1 | `scripts/fetch_fonts.py`（google/fonts から） |
| Zen Kaku Gothic New | fuda の見出しと太い字 | SIL Open Font License 1.1 | `scripts/fetch_fonts.py`（google/fonts から） |
| HyperFrames | HTML を MP4 に書き出す | Apache License 2.0 | `npm install` |
| Irodori-TTS v5 とそのモデル | 標準の声 | MIT（コード、モデルとも）。モデルの配布ページに、同意のない人の声をまねない、などの利用上の決まりがある | 各自で入れる（`docs/extending.md`）。モデルは初回に Hugging Face から |
| Semantic-DACVAE-Japanese-32dim、SilentCipher | Irodori が使う音の符号化と電子透かし。透かしのモデルがあると、録った声に聞こえない目印が入る | SilentCipher のコードは MIT。モデルのライセンスは各配布ページで確かめる | Irodori が初回に Hugging Face から |
| kokoro-onnx と Kokoro のモデル | 下書きの声（使うときだけ） | MIT（kokoro-onnx）、Apache License 2.0（モデル） | `pip install`、`scripts/fetch_kokoro.sh` |
| misaki | 日本語の読みを音に直す（kokoro を使うときだけ） | Apache License 2.0 | `pip install` |
| fontTools | 使う字だけの書体を作る | MIT | `pip install` |
| FFmpeg | 音声の整えと動画の組み立て | LGPL または GPL（入れ方による） | 各自で入れる |

ライセンスは、使う前に各配布元の最新の表記で確かめること。

## 書体と動画

書き出した動画には、書体の字の形が絵として入る。OFL は、書体で作った文書や映像の利用を制限しない。`build/video/fonts/` にできる woff2（使う字だけに絞ったもの）は OFL のままの派生物なので、それを配るときは OFL の条文と著作権表示を添え、書体だけを売らないこと。

## 見た目の手本

らくがき図解（`styles/rakugaki/`）は、オープンソースの作図ツール Excalidraw で描いた図の雰囲気（手書きの書体、淡い色の箱、細い線）を手本にしている。Excalidraw のコードや素材はこのリポジトリに入っていない。手描きの線は `styles/rakugaki/sketch.py` が自前で作る。

札ならべ図解（`styles/fuda/`）は、解説動画によくある「札を並べて組み替える」表現の型（並べ方、動きの間合い）を抜き出して作った。特定の動画の絵、ロゴ、キャラクター、固有の配色は使っていない。

## 名言・肖像・ロゴ

`styles/rakugaki/examples/` の名言は、著作権の保護期間が終わった人物の言葉。`styles/fuda/examples/asset-demo/` のロゴ・人物・論文は、見本のために自作した架空のもの。自分で作るときは、引用の出典、肖像写真の権利、会社のロゴの使用条件を、各自で確かめ、`assets.json` に出所と条件を書くこと（[docs/assets.md](docs/assets.md)）。このリポジトリは実在の肖像やロゴを同梱しない。
