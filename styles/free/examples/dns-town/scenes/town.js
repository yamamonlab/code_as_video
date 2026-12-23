/* DNS の町。3つの場面で使う登場人物と建物を、Canvas に描く。
 *
 * どの関数も、時刻と状態を受け取って1コマを描くだけ（前のコマを覚えない）。
 * 話の運び（いつ、だれが、何をするか）は s01〜s03 の HTML が決める。
 */
function Town({ root, W, H, phrases, rnd, ease, clamp }) {
  const g = root.querySelector('canvas').getContext('2d', { willReadFrequently: true });   // GPU の無い機械では、このほうがずっと速い
  const INK = '#2b2622', PAPER = '#fffdf6', GY = 800;
  const FONT = '"Excalifont", "Xiaolai", sans-serif';
  const X = { pc: 330, post: 1000, tree: 2700, com: 4150, exa: 5600 };   // 町の住所（横の位置）
  const mix = (a, b, k) => a + (b - a) * k;
  const pop = (t, at, len = .35) => { const x = clamp((t - at) / len); return x <= 0 ? 0 : 1 + 2.2 * (x - 1) ** 3 + 1.2 * (x - 1) ** 2; };
  const rgb = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16));
  const hex = v => '#' + v.map(n => Math.round(n).toString(16).padStart(2, '0')).join('');
  const blend = (a, b, k) => hex(rgb(a).map((v, i) => mix(v, rgb(b)[i], clamp(k))));
  /** [[時刻, 値], …] のあいだを、なめらかにつなぐ。値は数か、同じ長さの数の並び。 */
  const track = (t, keys) => {
    let i = 0;
    while (i < keys.length - 2 && t >= keys[i + 1][0]) i++;
    const [[a, p], [b, q]] = [keys[i], keys[i + 1]], k = ease(t, a, b);
    return Array.isArray(p) ? p.map((v, n) => mix(v, q[n], k)) : mix(p, q, k);
  };

  // ---- 筆 ----
  const shape = (path, fill, line = 5, ink = INK) => {
    g.beginPath(); path();
    if (fill) { g.fillStyle = fill; g.fill(); }
    if (line) { g.lineWidth = line; g.strokeStyle = ink; g.stroke(); }
  };
  const box = (x, y, w, h, r, fill, line, ink) => shape(() => g.roundRect(x, y, w, h, r), fill, line, ink);
  const oval = (x, y, a, b, fill, line = 5, ink) => shape(() => g.ellipse(x, y, a, b, 0, 0, 7), fill, line, ink);
  const poly = (pts, fill, line, ink) => shape(() => { pts.forEach(([x, y], i) => i ? g.lineTo(x, y) : g.moveTo(x, y)); g.closePath(); }, fill, line, ink);
  const lines = (pts, line, ink) => shape(() => pts.forEach(([x, y], i) => i % 2 ? g.lineTo(x, y) : g.moveTo(x, y)), 0, line, ink);
  const put = (x, y, scale, draw, turn = 0) => { if (scale <= 0) return; g.save(); g.translate(x, y); g.rotate(turn); g.scale(scale, scale); draw(); g.restore(); };
  const text = (s, x, y, size, color = INK, align = 'center', halo = 0) => {
    if (size * g.getTransform().a < 24) return;   // 遠くの看板の字は、読めない大きさなら描かない
    g.font = `${size}px ${FONT}`; g.textAlign = align; g.textBaseline = 'middle';
    if (halo) { g.lineWidth = halo; g.strokeStyle = PAPER; g.strokeText(s, x, y); }
    g.fillStyle = color; g.fillText(s, x, y);
  };
  const wide = (s, size) => { g.font = `${size}px ${FONT}`; return g.measureText(s).width; };
  /** 字の幅に合わせた札。 */
  const plate = (s, x, y, fill, color = '#fff', size = 42) => { const w = wide(s, size) + size * 1.1; box(x - w / 2, y - size * .8, w, size * 1.6, 14, fill); text(s, x, y + 2, size, color); };

  // ---- 空と地面 ----
  /** hour: 0 朝、1 昼、2 夕方、3 夜。 */
  function sky(t, hour) {
    const at = list => { const i = Math.min(2, Math.floor(hour)); return blend(list[i], list[i + 1], hour - i); };
    const G = g.createLinearGradient(0, 0, 0, 800);
    G.addColorStop(0, at(['#8fd0ee', '#7fc3ea', '#f08a5d', '#1d2a57']));
    G.addColorStop(1, at(['#eaf6ec', '#fdf0cf', '#ffd38a', '#5a5f9c']));
    g.fillStyle = G; g.fillRect(0, 0, W, H);
    const night = clamp(hour - 2), dusk = clamp(hour - 1);
    for (let i = 0; night > 0 && i < 70; i++) {
      g.globalAlpha = night * (.45 + .55 * Math.sin(t * 2 + i * 3) ** 2);
      oval(rnd(i) * W, rnd(i + 99) * 520, 1.5 + rnd(i + 7) * 2.4, 1.5 + rnd(i + 7) * 2.4, '#fff6d5', 0);
    }
    g.globalAlpha = 1;
    oval(mix(1500, 1250, clamp(hour)), 250 + dusk * 330 + night * 420, 80, 80, blend('#fff3b8', '#ff6b4a', dusk), 0);
    if (night > 0) shape(() => { const y = mix(560, 230, night); g.arc(1560, y, 62, -1.9, 1.9); g.arc(1525, y, 66, 1.45, -1.45, true); }, '#fff1bd', 0);
  }
  function hills(cx, z) {
    for (const [far, y, color, tall, seed] of [[.12, 640, '#a9d3c3', 90, 1], [.28, 720, '#86c08f', 60, 2]])
      shape(() => {
        g.moveTo(-10, H);
        for (let x = -10; x <= W + 10; x += 20) { const u = (x + cx * far * z) / 330 + seed * 5; g.lineTo(x, y - tall * (Math.sin(u) * .6 + Math.sin(u * .53 + seed) * .6)); }
        g.lineTo(W + 10, H);
      }, color, 4, 'rgba(43,38,34,.35)');
    for (let i = 0; i < 14; i++) {
      const span = 14 * 620, x = ((i * 620 - cx * .07) % span + span) % span - 300, y = 190 + rnd(i + 3) * 170;
      shape(() => { g.ellipse(x, y, 70, 24, 0, 0, 7); g.ellipse(x + 45, y - 20, 46, 30, 0, 0, 7); g.ellipse(x + 90, y, 62, 22, 0, 0, 7); }, 'rgba(255,255,255,.72)', 0);
    }
  }
  function ground(left, right) {
    poly([[left, GY], [right, GY], [right, GY + 3000], [left, GY + 3000]], '#e9cf9a', 6);
    shape(() => g.rect(left, GY + 62, right - left, 3000), '#8cc27a', 5);
    for (let i = Math.floor(left / 90); i < right / 90; i++) {
      lines([[i * 90, GY + 32], [i * 90 + 38, GY + 32]], 5, 'rgba(120,85,40,.4)');
      const h = 16 + rnd(i) * 16;
      lines([[i * 90 + 20, GY + 100], [i * 90 + 14, GY + 100 - h], [i * 90 + 26, GY + 100], [i * 90 + 34, GY + 100 - h]], 5, '#4f9d63');
    }
  }
  function bush(x, scale, color) {
    put(x, GY, scale, () => {
      box(-8, -60, 16, 64, 4, '#8a5a3c', 4);
      shape(() => { g.moveTo(-58, -60); g.bezierCurveTo(-95, -120, -50, -160, -25, -150); g.bezierCurveTo(-10, -200, 50, -190, 45, -145); g.bezierCurveTo(95, -140, 85, -70, 50, -58); g.closePath(); }, color);
    });
  }

  // ---- 住人 ----
  function face(x, y, scale, t, { talk = false, sleep = false, seed = 0 } = {}) {
    put(x, y, scale, () => {
      const shut = sleep || (t * .37 + seed) % 1 < .035;
      for (const d of [-1, 1]) {
        if (shut) shape(() => g.arc(d * 30, 0, 10, .2, 2.94), 0);
        else { oval(d * 30, 0, 8, 12, INK, 0); oval(d * 30 + 3, -4, 3, 4, '#fff', 0); }
        oval(d * 52, 20, 12, 7, 'rgba(240,110,90,.45)', 0);
      }
      if (talk) oval(0, 26, 13, Math.abs(Math.sin(t * 11)) * 13 + 3, '#a33a35', 4);
      else shape(() => g.arc(0, 16, sleep ? 6 : 13, .3, 2.84), 0);
    });
  }
  const pane = (x, y, w, h, lit) => { box(x, y, w, h, 8, blend('#cfe9f2', '#ffd977', lit)); lines([[x + w / 2, y], [x + w / 2, y + h], [x, y + h / 2], [x + w, y + h / 2]], 4); };

  const people = {
    pc(t, { lit = 0, hop = 0, ...mood } = {}) {
      const x = X.pc;
      box(x - 210, GY - 350, 420, 350, 6, '#fbe3bd');
      poly([[x - 255, GY - 340], [x, GY - 520], [x + 255, GY - 340]], '#e2654e');
      box(x - 165, GY - 300, 330, 225, 14, blend('#fff7e6', '#ffe9a8', lit));
      box(x - 210, GY - 75, 420, 75, 0, '#d79a63');
      put(x, GY - 95 - Math.abs(Math.sin(t * 8)) * 14 * hop, 1, () => {
        box(-105, -168, 210, 142, 12, '#4b6f9c'); box(-92, -156, 184, 118, 6, '#e8f7ff');
        poly([[-125, -6], [-100, -26], [100, -26], [125, -6]], '#b9c8d8');
        face(0, -108, 1.05, t, mood);
      });
      plate('パソコン', x, GY - 36, '#4b6f9c');
    },
    post(t, { lit = 0 } = {}) {
      const x = X.post;
      box(x - 190, GY - 330, 380, 330, 6, '#f6d05e');
      poly([[x - 220, GY - 320], [x - 185, GY - 430], [x + 185, GY - 430], [x + 220, GY - 320]], '#3b7ea1');
      for (let i = 0; i < 6; i++) shape(() => g.arc(x - 220 + (i + .5) * 73.3, GY - 320, 36.6, 0, Math.PI), i % 2 ? '#fff8ea' : '#e2654e', 4);
      plate('リゾルバ', x, GY - 377, PAPER, INK);
      pane(x - 155, GY - 215, 120, 110, lit);
      box(x + 20, GY - 240, 130, 240, [60, 60, 0, 0], '#9b5a3c'); oval(x + 128, GY - 110, 8, 8, '#f6d05e');
    },
    tree(t, mood = {}) {
      const x = X.tree, sway = Math.sin(t * .9) * 5;
      shape(() => {
        g.moveTo(x - 250, GY + 6); g.bezierCurveTo(x - 120, GY - 30, x - 130, GY - 200, x - 105, GY - 420); g.lineTo(x + 105, GY - 420);
        g.bezierCurveTo(x + 130, GY - 200, x + 120, GY - 30, x + 260, GY + 6); g.bezierCurveTo(x + 160, GY - 20, x + 120, GY + 30, x + 60, GY + 8);
        g.bezierCurveTo(x, GY - 20, x - 40, GY + 34, x - 90, GY + 6); g.bezierCurveTo(x - 130, GY - 14, x - 180, GY + 24, x - 250, GY + 6);
      }, '#a8714a', 6);
      for (const [a, b, r, c] of [[-210, -480, 150, '#4f9d63'], [210, -490, 155, '#4f9d63'], [-90, -600, 165, '#5cb06f'], [110, -610, 165, '#5cb06f'], [0, -500, 170, '#6cc07c']])
        oval(x + a + sway, GY + b, r, r * .82, c, 6);
      for (let i = 0; i < 13; i++) oval(x + sway - 230 + rnd(i) * 460, GY - 670 + rnd(i + 40) * 230, 11, 11, '#f3c548', 4);
      face(x, GY - 235, 1.9, t, { seed: .3, ...mood });
      shape(() => { g.moveTo(x - 60, GY - 168); g.bezierCurveTo(x - 20, GY - 130, x - 10, GY - 100, x, GY - 60); g.bezierCurveTo(x + 10, GY - 100, x + 20, GY - 130, x + 60, GY - 168); g.bezierCurveTo(x + 20, GY - 150, x - 20, GY - 150, x - 60, GY - 168); }, '#f5efe0');
      plate('ルート', x, GY - 355, '#7a4a2c');
    },
    com(t, { lit = 0, ...mood } = {}) {
      const x = X.com;
      box(x - 190, GY - 620, 380, 620, 10, '#a99be0', 6); box(x - 205, GY - 640, 410, 34, 8, '#7562bf');
      for (let i = 0; i < 6; i++) pane(x - 150 + i % 3 * 108, GY - 520 + Math.floor(i / 3) * 95, 84, 72, mood.sleep ? 0 : lit);
      face(x, GY - 245 + Math.sin(t * 3) * 3, 1.9, t, { seed: .6, ...mood });
      poly([[x - 14, GY - 150], [x + 14, GY - 150], [x + 30, GY - 60], [x, GY - 30], [x - 30, GY - 60]], '#e2654e');
      put(x, GY - 690, 1, () => { box(-165, -52, 330, 104, 18, PAPER, 6); text('.com の担当', 0, 2, 48, '#5a47a8'); }, Math.sin(t * 2) * .012);
    },
    exa(t, { lit = 0, ...mood } = {}) {
      const x = X.exa;
      box(x - 230, GY - 330, 460, 330, 6, '#bfe5b5', 6);
      poly([[x - 285, GY - 318], [x - 100, GY - 500], [x + 100, GY - 500], [x + 285, GY - 318]], '#3f9a62', 6);
      box(x + 100, GY - 560, 54, 110, 4, '#c96c4d');
      for (let i = 0; i < 4; i++) { const k = (t * .35 + i / 4) % 1; g.globalAlpha = (1 - k) * .7; oval(x + 127 + Math.sin(k * 5) * 18, GY - 580 - k * 150, 14 + k * 24, 12 + k * 18, '#fff', 0); }
      g.globalAlpha = 1;
      for (const d of [-190, 100]) pane(x + d, GY - 280, 90, 80, mood.sleep ? 0 : lit);
      face(x, GY - 185, 1.7, t, { seed: .8, ...mood });
      plate('example.com の担当', x, GY - 62, '#2f7a4c', '#fff', 40);
    },
  };

  /** 配達員。x は足もと。run 走る、dir 向き（1 右、-1 左）、arms 腕（'reach' さし出す、'hold' 何かを持ち上げる）。 */
  function courier(t, { x, y = GY, run = false, dir = 1, arms = '', sad = false, scale = 1.12, coat = '#3f86b8' }) {
    const ph = t * 17 + x * .003, bob = run ? -Math.abs(Math.sin(ph)) * 20 : -Math.abs(Math.sin(t * 2.4)) * 3;
    oval(x, y + 14 * scale, 66 * scale + bob, 11, 'rgba(40,30,20,.22)', 0);
    for (let i = 1; run && i < 6; i++) {
      const k = (t * 5 + i / 5) % 1;
      g.globalAlpha = (1 - k) * .8;
      oval(x - dir * (55 + k * 110) * scale, y - 4 - k * 34 - rnd(i) * 10, 10 + k * 16, 9 + k * 13, '#fff6e2', 3, 'rgba(43,38,34,.4)');
    }
    g.globalAlpha = 1;
    g.save(); g.translate(x, y + bob); g.scale(dir * scale, scale); if (run) g.rotate(.13);
    g.lineCap = g.lineJoin = 'round';
    const limb = (pts, w, color) => { for (const [lw, c] of [[w + 9, INK], [w, color]]) shape(() => pts.forEach(([a, b], i) => i ? g.lineTo(a, b) : g.moveTo(a, b)), 0, lw, c); };
    const leg = (p, side) => {
      const a = run ? Math.sin(p) * .95 : .1 * side, b = run ? a - Math.max(0, Math.cos(p)) * 1.3 : a * .4, o = side * 9;
      const kx = Math.sin(a) * 40, ky = -78 + Math.cos(a) * 38, fx = kx + Math.sin(b) * 38, fy = ky + Math.cos(b) * 36;
      limb([[o, -78], [kx + o, ky], [fx + o, fy]], 16, '#2f5f86'); oval(fx + o + 8, fy + 4, 17, 9, '#8a4a34', 4);
    };
    const arm = (from, a, b) => {
      const ex = from + Math.sin(a) * 30, ey = -138 + Math.cos(a) * 30, hx = ex + Math.sin(b) * 30, hy = ey + Math.cos(b) * 30;
      limb([[from, -138], [ex, ey], [hx, hy]], 12, coat); oval(hx, hy, 10, 10, '#ffd9b5', 4);
    };
    const swing = run ? Math.sin(ph) * 1.1 : 0, busy = arms !== '';
    leg(ph + Math.PI, -1); arm(-6, busy ? .9 : -swing - .15, busy ? 2 : -swing + .2);
    box(-34, -160, 68, 94, 22, coat); lines([[-26, -152], [28, -92]], 9, '#8a4a34'); box(8, -104, 48, 40, 8, '#c98650');
    leg(ph, 1);
    put(4, -206, 1, () => {
      oval(0, 0, 50, 46, '#ffd9b5');
      for (const d of [8, 34]) (t * .41 + x * .01) % 1 < .04 ? lines([[d - 5, -2], [d + 5, -2]], 4) : oval(d, -2, 5, 8, INK, 0);
      oval(-4, 14, 9, 5, 'rgba(240,110,90,.5)', 0);
      shape(() => sad ? g.arc(22, 26, 8, 3.4, 6) : g.arc(22, 12, 9, .3, 2.8), 0, 4);
      shape(() => { g.moveTo(-52, -12); g.bezierCurveTo(-54, -66, 40, -68, 46, -20); g.closePath(); }, '#e2654e');
      poly([[26, -22], [76, -16], [46, -8]], '#b9462f'); oval(4, -37, 10, 10, '#f6d05e', 4);
    }, run ? -.06 : Math.sin(t * 2) * .03);
    arm(8, { reach: 1, hold: 1.1 }[arms] ?? swing + .1, { reach: 1.9, hold: 1.7 }[arms] ?? swing + .5);
    g.restore();
    return bob;
  }

  // ---- 小道具 ----
  function letter(x, y, s, { scale = 1, turn = 0, fill = PAPER, size = 34 } = {}) {
    put(x, y, scale, () => {
      const w = wide(s, size) + size * 1.5, h = size * 2;
      box(-w / 2, -h / 2, w, h, 8, fill);
      lines([[-w / 2, -h / 2], [-w / 2 + 22, -h / 2 + 20], [w / 2, -h / 2], [w / 2 - 22, -h / 2 + 20]], 4);
      text(s, 0, 3, size);
    }, turn);
  }
  /** 手紙が a 秒から b 秒に、弧を描いて飛ぶ。 */
  function flight(t, a, b, x0, x1, s, fill) {
    if (t < a || t > b) return;
    const k = ease(t, a, b);
    letter(mix(x0, x1, k), GY - 330 - Math.sin(k * Math.PI) * 190, s, { fill, scale: pop(t, a, .25), turn: Math.sin(k * 6.28) * .18 * Math.sign(x1 - x0) });
  }
  /** 吹き出し。rows は [字, 大きさ, 色]。箱は字に合わせて広がる。 */
  function bubble(x, y, rows, scale, fill = PAPER) {
    put(x, y, scale, () => {
      const w = Math.max(...rows.map(([s, size]) => wide(s, size))) + 80, h = rows.length * 62 + 46, tail = w * .3;
      box(-w / 2, -h / 2, w, h, 26, fill, 6);
      poly([[tail - 26, h / 2 - 3], [tail + 62, h / 2 + 42], [tail + 26, h / 2 - 3]], fill, 6);
      shape(() => { g.moveTo(tail - 23, h / 2 - 8); g.lineTo(tail + 23, h / 2 - 8); g.lineTo(tail + 23, h / 2); g.lineTo(tail - 23, h / 2); }, fill, 0);
      rows.forEach(([s, size, color], i) => text(s, 0, (i - (rows.length - 1) / 2) * 62 + 3, size, color));
    });
  }
  /** 開いた帳面。draw は左右のページ（幅 230）の中央を原点に描く。 */
  function book(x, y, scale, left, right, turn = -.03) {
    put(x, y, scale, () => {
      box(-256, -104, 512, 208, 14, '#c98650', 6); box(-242, -92, 238, 184, 6, PAPER, 4); box(4, -92, 238, 184, 6, PAPER, 4);
      put(-123, 0, 1, left); put(123, 0, 1, right);
    }, turn);
  }

  // ---- 1コマ ----
  let grain;
  function paper() {   // 紙の目。1度だけ作る
    grain = new OffscreenCanvas(W, H);
    const q = grain.getContext('2d', { willReadFrequently: true }), d = q.createImageData(W, H);
    let s = 7;
    for (let i = 0; i < d.data.length; i += 4) {
      s = (Math.imul(s, 1103515245) + 12345) & 0x7fffffff;
      const v = 236 + (s >> 16) % 20;
      d.data.set([v, v - 2, v - 8, 255], i);
    }
    q.putImageData(d, 0, 0);
  }
  /**
   * 町を1コマ描く。cam は [横, 縦, 倍率]、hour は 0 朝〜3 夜。
   * homes は住人の様子（null なら出さない）。back は建物の前（夜の色がかかる所）、front は夜でも明るいもの（人、手紙、吹き出し）。
   */
  function frame(t, { cam: [cx, cy, z], hour, homes = {}, back = () => {}, front = () => {}, over = () => {} }) {
    g.setTransform(1, 0, 0, 1, 0, 0); g.lineCap = g.lineJoin = 'round'; g.globalAlpha = 1;
    g.clearRect(0, 0, W, H);
    sky(t, hour); hills(cx, z);
    g.setTransform(z, 0, 0, z, W / 2 - cx * z, H / 2 - cy * z);
    const left = cx - W / 2 / z - 50, right = cx + W / 2 / z + 50, lit = clamp((hour - 1.6) / 1.2);
    ground(left, right);
    for (let i = -4; i < 30; i++) {
      const x = -300 + i * 255 + rnd(i) * 90;
      if (Object.values(X).every(q => Math.abs(q - x) > 330) && x > left - 200 && x < right + 200) bush(x, .75 + rnd(i + 5) * .6, ['#6cb87a', '#58a56b', '#8cc27a'][(i + 6) % 3]);
    }
    back(lit);
    for (const [name, draw] of Object.entries(people)) if (homes[name] !== null && X[name] > left - 300 && X[name] < right + 300) draw(t, { lit, ...homes[name] });
    if (lit > 0) {
      g.save(); g.setTransform(1, 0, 0, 1, 0, 0); g.globalCompositeOperation = 'multiply';
      g.fillStyle = blend('#ffffff', '#8d93cf', lit); g.fillRect(0, 0, W, H); g.restore();
      g.save(); g.globalCompositeOperation = 'lighter';
      for (const [name, r] of [['pc', 330], ['post', 380], ['com', 380], ['exa', 330]]) {
        if (homes[name] === null || homes[name]?.sleep) continue;
        const G = g.createRadialGradient(X[name], GY - 190, 0, X[name], GY - 190, r);
        G.addColorStop(0, `rgba(255,190,90,${.36 * lit})`); G.addColorStop(1, 'rgba(255,190,90,0)');
        g.fillStyle = G; g.fillRect(X[name] - r, GY - 190 - r, 2 * r, 2 * r);
      }
      g.restore();
    }
    front();
    g.setTransform(1, 0, 0, 1, 0, 0);
    over(); captions(t);
    if (!grain) paper();
    g.save(); g.globalCompositeOperation = 'multiply'; g.drawImage(grain, 0, 0); g.restore();
  }
  function captions(t) {
    const i = phrases.findLastIndex(p => t >= p.start - .05);
    if (i < 0) return;
    const a = clamp(((phrases[i + 1]?.start ?? phrases[i].end + .8) - .15 - t) / .15), w = wide(phrases[i].text, 44) + 80;
    if (a <= 0) return;
    g.globalAlpha = a; box(W / 2 - w / 2, 966, w, 80, 40, 'rgba(43,38,34,.86)', 0); text(phrases[i].text, W / 2, 1008, 44, PAPER); g.globalAlpha = 1;
  }
  function headline(t, n, s, color) {
    put(92, 84, pop(t, .05), () => { oval(0, 0, 38, 38, color); text(n, 0, 2, 44); });
    g.save(); g.beginPath(); g.rect(0, 0, 150 + ease(t, .1, .9) * (wide(s, 56) + 30), 170); g.clip(); text(s, 150, 86, 56, INK, 'left', 16); g.restore();
  }

  return { g, INK, PAPER, GY, X, mix, pop, blend, track, shape, box, oval, poly, lines, put, text, wide, plate, face, courier, letter, flight, bubble, book, frame, headline, pane };
}
