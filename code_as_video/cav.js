/* 自由に描く場面（type: free）の時計。
 *
 *   <canvas width="1920" height="1080"></canvas>
 *   <script>
 *   cav.scene(({root, W, H, at}) => {
 *     const g = root.querySelector('canvas').getContext('2d');
 *     const knock = at(2, 'ルート');            // 3つめの句で「ルート」と言う時刻（場面の頭からの秒）
 *     return t => { g.clearRect(0, 0, W, H); … t 秒の絵を描く … };
 *   });
 *   </script>
 *
 * 返した関数は、書き出しのコマごとに、そのコマの時刻で呼ばれる。順番どおりとは限らないので、
 * 絵は t だけから決める（前のコマの結果や、実際の時計に頼らない）。
 */
(() => {
  const scenes = [];
  let last = 0;
  const WAIT = 40;   // 秒。HyperFrames が待つ上限（45 秒）より短くする
  const clamp = (x, a = 0, b = 1) => Math.max(a, Math.min(b, x));

  function draw(s) {
    const t = last - s.start;
    if (!s.paint || t < -1e-3 || t > s.length + 1e-3 || s.drawn === t) return;   // 同じ時刻の合図は、2度来ることがある
    s.paint(Math.max(0, t));
    s.drawn = t;
  }
  function seek(time) {
    last = time;
    scenes.forEach(draw);
  }

  /** 読み込みが済むまで、書き出しを待たせる。
   * HyperFrames は、data-composition-id のある要素に絵の準備ができるまで、最初のコマを撮らない。待つあいだだけ、その要素を置く。 */
  function hold(id, work) {
    const mark = document.createElement('i');
    mark.dataset.compositionId = `${id}_loading`;
    mark.hidden = true;
    document.body.append(mark);
    let timer;
    const late = new Promise((_, ng) => { timer = setTimeout(() => ng(new Error(`${id}: 読み込みが ${WAIT} 秒たっても終わらない`)), WAIT * 1000); });
    return Promise.race([work, late]).finally(() => { clearTimeout(timer); mark.remove(); });
  }

  /** setup は1回だけ呼ばれ、描く関数を返す。module の中では cav.scene('s02', setup) と id を書く。 */
  function scene(id, setup) {
    if (typeof id === 'function') { setup = id; id = null; }
    const root = id ? document.getElementById(id) : document.currentScript?.closest('section');
    if (!root) throw new Error(`cav.scene: 場面が見つからない（${id ?? 'module の中では cav.scene("場面の id", …) と書く'}）`);
    const d = JSON.parse(root.querySelector('.cav-data').textContent);
    const s = { start: parseFloat(root.dataset.start), length: parseFloat(root.dataset.duration), paint: null, drawn: null };
    /** 句 i の中で word を言う時刻。word が無ければ句の頭、'$' なら句の終わり。 */
    const at = (i, word, shift = 0) => {
      const p = d.phrases.at(i);
      if (!p) throw new Error(`${d.id}: 句の番号 ${i} がない（句は ${d.phrases.length} 個）`);
      if (word == null) return p.start + shift;
      if (word === '$') return p.end + shift;
      const k = p.text.indexOf(word);
      if (k < 0) throw new Error(`${d.id}: 語「${word}」が句「${p.text}」にない`);
      return p.start + (p.end - p.start) * [...p.text.slice(0, k)].length / [...p.text].length + shift;
    };
    const kit = {
      root, at, clamp, ...d,
      /** 0〜1 の決まった乱数。同じ n からは、いつも同じ値。 */
      rnd: n => { const x = Math.sin(n * 127.1 + 31.7) * 43758.5453; return x - Math.floor(x); },
      /** t が a から b へ進むあいだに、0 から 1 へなめらかに進む値。 */
      ease: (t, a, b) => { const x = clamp((t - a) / (b - a)); return x * x * (3 - 2 * x); },
    };
    scenes.push(s);
    const done = paint => { s.paint = paint; draw(s); };
    const made = setup(kit);
    if (made?.then) cav.ready = Promise.all([cav.ready, hold(d.id, made).then(done)]); else done(made);
  }

  // module が最後まで動いたか（free.py が、終わりに passed を足す）
  const ran = new Set(), waiting = new Map();
  const passed = name => { ran.add(name); waiting.get(name)?.(); };
  document.addEventListener('DOMContentLoaded', () => {
    for (const e of document.querySelectorAll('.cav-data')) {
      for (const name of JSON.parse(e.textContent).modules) {
        if (!ran.has(name)) cav.ready = Promise.all([cav.ready, hold(name, new Promise(ok => waiting.set(name, ok)))]);
      }
    }
  });

  window.cav = { scene, seek, passed, ready: Promise.resolve() };
  window.addEventListener('hf-seek', e => seek(e.detail.time));   // HyperFrames と look が、コマごとに送る
  // Canvas の字は、書体を先に読んでおかないと別の書体で描かれる
  const fonts = () => Promise.all([...document.fonts].map(f => f.load())).then(() => { for (const s of scenes) s.drawn = null; seek(last); });
  cav.ready = document.readyState === 'loading'
    ? new Promise(ok => document.addEventListener('DOMContentLoaded', () => ok(fonts()))) : fonts();
})();
