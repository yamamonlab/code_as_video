# 自由に描く場面

`"type": "free"` の場面は、台本と声だけを土台にまかせ、絵を1から描く。HTML、CSS、SVG、Canvas、WebGL のどれを使ってもよい。色、書体、構図、カメラ、登場人物、画面の切り替え方に決まりはない。

スタイルの部品（箱、矢印、札）で言いたいことが伝わるなら、部品を使うほうが早い。部品に合わせて話を変えそうになったら、この型を使う。1本の中で、スタイルの場面と混ぜてもよい。

```bash
python3 -m code_as_video new videos/<名前> --style free               # 白紙から
python3 -m code_as_video new videos/<名前> --style free --like town   # 町の配達員で DNS を説明する見本
```

見本の `town` は「ここまでできる」という例で、まねる手本ではない。題材が変われば、絵も運びも変える。

## 書くもの

```
videos/<名前>/
  video.json          台本。場面ごとの句と、画面で何が起きるか
  scenes/s01.html     場面の絵。<body> の中身だけを書く
  scenes/*.js, *.css  場面どうしで使い回すもの（あれば）
  sound.py            音楽と効果音（あれば）
  assets.json         持ってきた素材の出所と条件（あれば）
```

```json
{
  "id": "s02", "type": "free",
  "shows": "配達員が3つの建物を順にたずね、朝から夕方になる",
  "phrases": [{"text": "まず、ルートに聞きます。"}, {"text": "次に、ドットコムの担当です。"}],
  "cues": {"arrive": [1, "ドットコム", 0.2]}
}
```

| 項目 | 中身 |
|---|---|
| `shows`（要る） | 画面で何が起きるか。声を録る前に、台本を読む人が絵を思い浮かべるために使う。画面には出ない |
| `phrases`（要る） | 読み上げる句。ほかの場面と同じ |
| `cues` | 声に合わせる時刻に名前を付ける。`[句の番号, "語", ずらす秒]` |
| `images` | 使う画像。`{"logo": {"asset": "assets.json の名前"}}` |
| `file` | 絵のファイル。書かなければ `scenes/<id>.html` |
| `headline` | 場面の題（あれば）。画面に出すかは自分で決める |

全部の場面が `free` なら、`video.json` の一番上に `"canvas": {"width": 1080, "height": 1920, "fps": 30}` と書いて、縦長や正方形にできる。

## 時刻の受け取り方

秒数は書かない。声を録り直しても絵がついてくるよう、時刻は句と語から受け取る。

**CSS で動かすとき。** 場面の要素に、次の変数が入っている。

```html
<h1 style="animation: rise .6s both; animation-delay: calc(var(--scene-start) + var(--cue-arrive))">ドットコム</h1>
```

`--scene-start` は動画の頭から、`--p0`、`--p1`…（各句の始まり）と `--cue-<名前>` は場面の頭からの秒。`--scene-dur` は場面の長さ。

**JavaScript で描くとき。** `cav.scene` に、「時刻 t の絵を描く関数」を返す関数を渡す。

```html
<canvas width="1920" height="1080"></canvas>
<script>
cav.scene(({ root, W, H, at, ease }) => {
  const g = root.querySelector('canvas').getContext('2d');
  const knock = at(0, 'ルート');            // 1つめの句で「ルート」と言う時刻
  return t => {
    g.clearRect(0, 0, W, H);
    g.fillRect(200 + 900 * ease(t, knock, knock + .6), 480, 120, 120);
  };
});
</script>
```

| 渡されるもの | 中身 |
|---|---|
| `root`、`W`、`H`、`fps`、`duration` | 場面の要素、画面の大きさ、コマ数、場面の長さ |
| `phrases` | 句の `text`、`start`、`end`。字幕を自分で描くときに使う |
| `at(句, "語", ずらす秒)` | その語を言う時刻。語を書かなければ句の頭、`"$"` なら句の終わり |
| `cues`、`images` | 台本に書いた時刻と画像 |
| `ease(t, a, b)`、`clamp(x)` | a から b のあいだに 0 から 1 へなめらかに進む値、0〜1 に収めた値 |
| `rnd(n)` | 決まった乱数。同じ n なら、いつも同じ値 |

`<script type="module">` の中では `cav.scene('s02', …)` と場面の id を書く。

画像やデータの読み込みを待つときは、`async` の関数を渡すか、module の最上位で `await` する。済むまで、書き出しは最初のコマを撮らずに待つ。40 秒たっても終わらなければ誤りとして止まる。

`<script>` の中で作った名前は、その `<script>` の中だけで使える。ほかの `<script>` や場面と分け合うものは、`scenes/*.js` に置いて `<script src="./scenes/pen.js"></script>` で読む。

## 守ること

書き出しが壊れるものだけを、`check`、`look`、`render` が止める。

- **絵は t だけから決める。** 書き出しは、コマごとに時刻を飛ばして描く。`Date.now`、`Math.random`、`setTimeout`、`requestAnimationFrame` のくり返し、CSS の `transition`、前のコマに足していく描き方は、描くたびに絵が変わる。粒子や物理の動きは、t の式で書くか、`cav.scene` の始めに全コマ分を計算しておく。
- **外から読み込まない。** ライブラリ、書体、画像は `assets/` に置き、`assets.json` に出所と条件を書く。`assets/` に置いたものは、使い方が字から読み取れないこともあるので、全部を一覧に書く（ライブラリや連番の画像は、`"file": "assets/three"` のようにフォルダごと1行でよい）。`scenes/` に置くのは、自分で書いた絵のコードと字のファイルだけ。
- **場面の中身だけを書く。** `html`、`head`、`body`、`section` は土台が付ける。id は動画全体で1つなので、`{{ID}}-title` のように場面の id を付ける。

書体は `Excalifont`、`Xiaolai`（手書き）、`Shippori Mincho`（明朝）、`Zen Kaku Gothic New`（太いゴシック）が、どのスタイルと混ぜてもそのまま使える。`video.json` と `scenes/` の中の字だけを取り出して入れるので、プログラムで作る字があれば、どこかに書いておく。

Canvas で画面いっぱいの重ね塗りをするときは、`getContext('2d', { willReadFrequently: true })` にすると、GPU の無い機械では何倍も速くなる。紙の質感などを先に描いておく `OffscreenCanvas` にも同じ指定を付ける。

## 音楽と効果音

`sound.py` を置くと、`build` が声の下に敷く。スタイルの動画でも使える。

```python
def sound(bed, film):
    for i in range(int(film.total / .4)):
        bed.note(i * .4, [60, 64, 67, 72][i % 4], volume=.1)     # はじく音。60 が真ん中のド
    bed.thud(film.at('s02', 0, 'ルート'))                          # 声の時刻に合わせた効果音
    bed.file(0, 'bgm', volume=.3)                                # 用意した曲（assets.json の kind は sound）
```

`note`、`noise`、`thud` は手早く使うための音。`bed.put(秒, 数の並び)` で、48kHz の好きな波形を置ける。声が鳴っているあいだは自動で下がり、声と足しても割れない大きさになる。

`sound.py` は、`build` のときに Python としてそのまま動く。人から受け取った動画のフォルダは、中を読んでから `build` する。

## 見る

```bash
python3 -m code_as_video look <フォルダ>                      # 全体を 0.5 秒ごとに見る（書き出しより速い）
python3 -m code_as_video look <フォルダ> --at s02:12.5        # その時刻だけを、実寸で見る
```

`build/look/sheet.png` に場面の流れが並ぶ。「見る所」には、字の切れ、はみ出し、重なり、隠れ、小ささと、4秒以上止まっている所が、時刻とコマ付きで出る。測った結果の知らせで、書き出しは止まらない。わざとそうしたなら、そのままでよい。

測れるのは字と箱の位置だけ。話が伝わるか、目がどこへ行くか、きれいかは、コマを見て決める。

## 描く前に考えること

決まりではなく、迷ったときの問い。

- この話を、箱と矢印を使わずに見せるなら、何が動くか。だれが、何を持って、どこへ行くか
- 目に見えない違い（速さ、量、待ち時間、近さ）を、画面の何で感じさせるか
- 声が言っていることを、字で繰り返していないか。声が言わないことを絵が言えているか
- 場面の終わりの絵を、次の場面の始まりに使えないか
