// 組んだ画面（build/video/index.html）をブラウザで開き、指定の時刻の絵と、画面に出ている字・箱の位置を取り出す。
// look.py から呼ぶ。足りないものは入れない（Node 22 の WebSocket で、手元の Chrome と直接話す）。
//   入力（標準入力の JSON）: {browser, profile, slow, dir, out, width, height, scenes: [{id, start, shown}], shots: [{file, time, scale}], recheck: [番号], sheets}
//   出力（標準出力の JSON）: {frames: [{texts, boxes, hash}], errors: [...], outside: [...], changed: [番号], stopped: 途中でやめたか}
import { spawn } from 'node:child_process';
import { createHash } from 'node:crypto';
import { createServer } from 'node:http';
import { readFileSync, realpathSync, rmSync, statSync, writeFileSync } from 'node:fs';
import { extname, join, sep } from 'node:path';

const job = JSON.parse(readFileSync(0, 'utf8'));
const SLOW = job.slow;
const MIME = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.mjs': 'text/javascript', '.css': 'text/css', '.json': 'application/json',
  '.svg': 'image/svg+xml', '.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.webp': 'image/webp', '.woff2': 'font/woff2', '.wasm': 'application/wasm' };

// ---- ページの中で動く測り手（ページのスクリプトより先に入る） ----
function probe() {
  const P = CanvasRenderingContext2D.prototype;
  let log = [];
  const paths = new WeakMap();   // いまのパスが四角1つなら、その四角
  const put = (g, kind, x, y, w, h, extra) => {
    if (!g.canvas.isConnected || g.globalAlpha < .35 || g.globalCompositeOperation !== 'source-over') return;
    const m = g.getTransform(), r = g.canvas.getBoundingClientRect(), kx = r.width / g.canvas.width, ky = r.height / g.canvas.height;
    const c = m.transformPoint({ x: x + w / 2, y: y + h / 2 });
    log.push({ kind, canvas: true, cv: g.canvas, x: r.x + c.x * kx, y: r.y + c.y * ky, w: Math.abs(w) * Math.hypot(m.a, m.b) * kx,
      h: Math.abs(h) * Math.hypot(m.c, m.d) * ky, angle: Math.atan2(m.b, m.a), ...extra });
  };
  const alpha = s => typeof s === 'string' ? parseFloat(/^rgba\(.*,\s*([\d.]+)\)$/.exec(s)?.[1] ?? 1) : 1;
  const solid = s => alpha(s) === 1;
  const wrap = (name, f) => { const old = P[name]; P[name] = function (...a) { f.call(this, a); return old.apply(this, a); }; };
  wrap('beginPath', function () { paths.set(this, []); });
  for (const n of ['rect', 'roundRect']) wrap(n, function (a) { paths.get(this)?.push(a.slice(0, 4)); });
  for (const n of ['moveTo', 'arc', 'ellipse', 'arcTo']) wrap(n, function () { paths.get(this)?.push(null); });
  wrap('fill', function () { const p = paths.get(this); if (p?.length === 1 && p[0] && solid(this.fillStyle)) put(this, 'box', ...p[0]); });
  wrap('fillRect', function (a) {
    const c = this.canvas, m = this.getTransform(), p = m.transformPoint({ x: a[0], y: a[1] }), q = m.transformPoint({ x: a[0] + a[2], y: a[1] + a[3] });
    const all = p.x <= 0 && p.y <= 0 && q.x >= c.width && q.y >= c.height && this.globalCompositeOperation === 'source-over';
    // 全面を塗った（空の色、背景を暗くする幕）。その下の字は、もう読ませる字ではない
    if (all && alpha(this.fillStyle) * this.globalAlpha >= .35) log = log.filter(e => e.cv !== c);
    else if (solid(this.fillStyle)) put(this, 'box', ...a);
  });
  wrap('clearRect', function (a) { if (a[2] >= this.canvas.width && a[3] >= this.canvas.height) log = log.filter(e => e.cv !== this.canvas); });
  wrap('fillText', function (a) {
    const s = String(a[0]);
    if (!s.trim()) return;
    const m = this.measureText(s), l = m.actualBoundingBoxLeft, up = m.actualBoundingBoxAscent;
    const size = parseFloat(/([\d.]+)px/.exec(this.font)?.[1] ?? 0), t = this.getTransform();
    put(this, 'text', a[1] - l, a[2] - up, l + m.actualBoundingBoxRight, up + m.actualBoundingBoxDescent,
      { text: s, size: size * Math.hypot(t.c, t.d) * this.canvas.getBoundingClientRect().height / this.canvas.height });
  });

  const seen = el => {   // 祖先までの不透明度。見えていなければ 0
    let o = 1;
    for (let e = el; e instanceof Element; e = e.parentElement) {
      const c = getComputedStyle(e);
      if (c.display === 'none' || c.visibility === 'hidden') return 0;
      o *= parseFloat(c.opacity);
      if (o < .35) return 0;
    }
    return o;
  };
  const dom = root => {
    const out = [], groups = new Map(), boxes = new Map();   // boxes: 地や枠のある要素 → out の番号
    const walk = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    for (let n = walk.nextNode(); n; n = walk.nextNode()) {
      const p = n.parentElement;
      if (!n.data.trim() || p.closest('script, style, defs, title, desc') || !seen(p)) continue;
      const r = document.createRange();
      r.selectNodeContents(n);
      const b = r.getBoundingClientRect();
      if (!b.width || !b.height) continue;
      const line = r.getClientRects()[0].height;   // 書体が決める行の高さ。字そのものは、これより低い
      let block = p;
      while (getComputedStyle(block).display === 'inline' && !block.closest('svg') && block.parentElement !== root) block = block.parentElement;
      const cs = getComputedStyle(p), k = p.offsetHeight ? p.getBoundingClientRect().height / p.offsetHeight : (p.getScreenCTM?.()?.d ?? 1);
      const trim = Math.max(0, line - parseFloat(cs.fontSize) * k) / 2;
      const g = groups.get(block) ?? { text: '', x0: 1e9, y0: 1e9, x1: -1e9, y1: -1e9, size: 0 };
      g.text += n.data.trim();
      g.x0 = Math.min(g.x0, b.left); g.y0 = Math.min(g.y0, b.top + trim); g.x1 = Math.max(g.x1, b.right); g.y1 = Math.max(g.y1, b.bottom - trim);
      g.size = Math.max(g.size, parseFloat(cs.fontSize) * k);
      groups.set(block, g);
      for (let e = p; e && e !== root; e = e.parentElement) {
        const c = getComputedStyle(e);
        if (!/^rgba\(.*, 0\)$|^transparent$/.test(c.backgroundColor) || parseFloat(c.borderTopWidth) > 0 && c.borderTopStyle !== 'none') { if (!boxes.has(e)) boxes.set(e, boxes.size); g.holder = boxes.get(e); break; }
      }
    }
    for (const e of boxes.keys()) { const b = e.getBoundingClientRect(); out.push({ kind: 'box', x: b.x + b.width / 2, y: b.y + b.height / 2, w: b.width, h: b.height, angle: 0 }); }
    for (const g of groups.values()) out.push({ kind: 'text', text: g.text, size: g.size, holder: g.holder ?? -1, x: (g.x0 + g.x1) / 2, y: (g.y0 + g.y1) / 2, w: g.x1 - g.x0, h: g.y1 - g.y0, angle: 0 });
    return out;
  };

  const anims = new Set();   // 終わって一覧から消えたものも、前の時刻へ戻せるよう覚えておく
  window.__look = {
    hold() { for (const a of document.getAnimations()) if (!anims.has(a)) { anims.add(a); a.pause(); } },
    async seek(time, scenes) {
      log = [];
      for (const s of scenes) {
        const on = time >= s.start && time < s.start + s.shown;
        document.getElementById(s.id).style.visibility = on ? '' : 'hidden';
      }
      this.hold();
      anims.forEach(a => { a.currentTime = time * 1000; });
      window.__hfThreeTime = time;
      window.dispatchEvent(new CustomEvent('hf-seek', { detail: { time } }));
      await new Promise(ok => requestAnimationFrame(() => ok()));
      const now = scenes.find(s => time >= s.start && time < s.start + s.shown);
      const page = now ? dom(document.getElementById(now.id)) : [];
      const all = [...page, ...log];   // 先頭に、地や枠のある要素が holder の番号の順にならぶ
      return all.map(({ cv, ...e }, i) => Object.fromEntries(Object.entries({ ...e, order: i }).map(([k, v]) => [k, typeof v === 'number' && k !== 'angle' ? Math.round(v * 10) / 10 : v])));
    },
  };
  document.addEventListener('DOMContentLoaded', () => window.__look.hold());
}

// ---- 手元のフォルダだけを配る ----
const root = realpathSync(job.dir);
const server = createServer((req, res) => {
  try {
    const f = realpathSync(join(root, decodeURIComponent(new URL(req.url, 'http://x').pathname)));
    if (!f.startsWith(root + sep) || !statSync(f).isFile()) throw 0;
    res.writeHead(200, { 'content-type': MIME[extname(f)] ?? 'application/octet-stream' });
    res.end(readFileSync(f));
  } catch { res.writeHead(404); res.end(); }
});
await new Promise(ok => server.listen(0, '127.0.0.1', ok));
const home = `http://127.0.0.1:${server.address().port}`;

const flags = ['--headless=new', '--remote-debugging-port=0', `--user-data-dir=${job.profile}`, '--hide-scrollbars', '--mute-audio', '--no-first-run',
  '--no-default-browser-check', '--force-device-scale-factor=1', '--force-color-profile=srgb', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'];
if (process.getuid?.() === 0) flags.push('--no-sandbox');   // コンテナの root では、サンドボックスが使えない
const chrome = spawn(job.browser, [...flags, 'about:blank'], { stdio: ['ignore', 'ignore', 'pipe'] });
let ws;
// 起動の台本（シェル）を通して動くブラウザもあるので、まずブラウザ自身に終わるよう頼む
const close = async () => {
  const gone = new Promise(ok => { if (!chrome.pid || chrome.exitCode !== null || chrome.signalCode !== null) ok(); else chrome.on('exit', ok); });
  if (ws?.readyState === 1) ws.send(JSON.stringify({ id: 0, method: 'Browser.close' })); else chrome.kill();
  const timer = setTimeout(() => chrome.kill('SIGKILL'), 3000);
  await Promise.race([gone, new Promise(ok => setTimeout(ok, 5000))]);
  clearTimeout(timer);
};
const parent = process.ppid;
let quitting = false;
const quit = async () => {
  if (quitting) return;
  quitting = true;
  await close();
  await new Promise(ok => setTimeout(ok, 500));   // 子のプロセスが書き終わるのを待つ
  try { rmSync(job.profile, { recursive: true, force: true, maxRetries: 3 }); } catch { /* 片付けられなくても、結果は変わらない */ }
  process.exit(1);
};
for (const s of ['SIGTERM', 'SIGINT', 'SIGHUP']) process.on(s, quit);
for (const out of [process.stdout, process.stderr]) out.on('error', () => {});   // 受け取る側がもう無くても、片付けまで進む
setInterval(() => { if (process.ppid !== parent) quit(); }, 1000).unref();   // 呼んだ側が先に終わっても、ブラウザを残さない

const frames = [], pictures = [], changed = [], errors = [], outside = new Set();
const answer = more => new Promise(ok => process.stdout.write(JSON.stringify({ frames, errors: [...new Set(errors)], outside: [...outside], changed, ...more }), ok));
let code = 0, now = '画面の読み込み';
try {
  const url = await new Promise((ok, ng) => {
    let text = '';
    chrome.stderr.on('data', d => { text += d; const m = /DevTools listening on (ws:\S+)/.exec(text); if (m) ok(m[1]); });
    chrome.on('exit', () => ng(new Error('ブラウザが起動しない: ' + text.slice(-400))));
    chrome.on('error', ng);
    setTimeout(() => ng(new Error('ブラウザが 30 秒たっても起動しない')), 30000).unref();
  });
  ws = new WebSocket(url);
  await new Promise((ok, ng) => { ws.onopen = ok; ws.onerror = () => ng(new Error('ブラウザにつながらない')); });
  let id = 0, open = true;
  const wait = new Map(), on = {};
  ws.onmessage = e => {
    const m = JSON.parse(e.data);
    if (m.id) { const [ok, ng] = wait.get(m.id) ?? []; m.error ? ng?.(new Error(m.error.message)) : ok?.(m.result); } else on[m.method]?.(m.params);
  };
  const GONE = 'ブラウザが途中で終わった';
  ws.onclose = () => { open = false; for (const [, ng] of [...wait.values()]) ng(new Error(GONE)); };
  const reply = key => new Promise((ok, ng) => {
    if (!open) throw new Error(GONE);
    const end = f => v => { clearTimeout(timer); wait.delete(key); f(v); };
    const timer = setTimeout(() => end(ng)(Object.assign(new Error('slow'), { slow: true })), SLOW * 1000);
    wait.set(key, [end(ok), end(ng)]);
  });
  const send = (method, params = {}, sessionId) => { const r = reply(++id); ws.send(JSON.stringify({ id, method, params, sessionId })); return r; };
  const { targetId } = await send('Target.createTarget', { url: 'about:blank' });
  const { sessionId } = await send('Target.attachToTarget', { targetId, flatten: true });
  const S = (m, p) => send(m, p, sessionId);
  const run = async (expression) => {
    const r = await S('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true });
    if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description ?? r.exceptionDetails.text);
    return r.result.value;
  };

  on['Runtime.exceptionThrown'] = p => errors.push((p.exceptionDetails.exception?.description ?? p.exceptionDetails.text).split('\n').slice(0, 2).join(' ').replaceAll(home, ''));
  on['Fetch.requestPaused'] = p => {
    const own = p.request.url.startsWith(home + '/');
    if (!own) outside.add(p.request.url.slice(0, 200));
    S(own ? 'Fetch.continueRequest' : 'Fetch.failRequest', own ? { requestId: p.requestId } : { requestId: p.requestId, errorReason: 'BlockedByClient' }).catch(() => {});
  };
  on['Network.responseReceived'] = p => { if (p.response.status === 404 && !p.response.url.endsWith('/favicon.ico')) errors.push(`読み込めないファイル: ${p.response.url.replace(home, '')}`); };
  await Promise.all([S('Page.enable'), S('Runtime.enable'), S('Network.enable'), S('Fetch.enable', { patterns: [{ urlPattern: '*' }] }),
    S('Emulation.setDeviceMetricsOverride', { width: job.width, height: job.height, deviceScaleFactor: 1, mobile: false }),
    S('Page.addScriptToEvaluateOnNewDocument', { source: `(${probe})()` })]);
  on['Page.loadEventFired'] = () => wait.get('load')?.[0]();
  await Promise.all([reply('load'), S('Page.navigate', { url: home + '/index.html' })]);
  // 待つあいだに、読み込みを待つ場面が増えることがある
  await run('(async () => { for (let r; r !== window.cav?.ready;) await (r = window.cav?.ready); await document.fonts.ready; return 0; })()').catch(e => errors.push(e.message.split('\n')[0]));

  const scenes = JSON.stringify(job.scenes);
  const shoot = async shot => {
    now = `${shot.scene} ${shot.t}秒の絵`;
    const items = await run(`__look.seek(${shot.time}, ${scenes})`);
    const png = shot.file.endsWith('.png');
    const { data } = await S('Page.captureScreenshot', { format: png ? 'png' : 'jpeg', ...(png ? {} : { quality: 82 }), optimizeForSpeed: true,
      clip: { x: 0, y: 0, width: job.width, height: job.height, scale: shot.scale ?? 1 } });
    return { items, data, hash: createHash('sha1').update(data).digest('hex') };
  };
  for (const shot of job.shots) {
    const { items, data, hash } = await shoot(shot);
    writeFileSync(join(job.out, shot.file), Buffer.from(data, 'base64'));
    pictures.push(data);
    frames.push({ texts: items.filter(e => e.kind === 'text'), boxes: items.filter(e => e.kind === 'box'), hash });
  }
  // 逆の順にもう一度描いて、同じ絵になるか（書き出しは、どのコマにも飛ぶ）
  for (const i of [...(job.recheck ?? [])].reverse()) if ((await shoot(job.shots[i])).hash !== frames[i].hash) changed.push(i);

  await S('Fetch.disable');
  for (const sheet of job.sheets ?? []) {
    const cells = sheet.cells.map(c => `<figure><img src="data:image/jpeg;base64,${pictures[c.shot]}"><figcaption>${c.label}</figcaption></figure>`).join('');
    const w = sheet.width * sheet.cols + 8 * (sheet.cols + 1), rowH = Math.round(sheet.width * job.height / job.width) + 34;
    const h = rowH * Math.ceil(sheet.cells.length / sheet.cols) + 16;
    await S('Emulation.setDeviceMetricsOverride', { width: w, height: h, deviceScaleFactor: 1, mobile: false });
    const { frameTree } = await S('Page.getFrameTree');
    await S('Page.setDocumentContent', { frameId: frameTree.frame.id, html: `<style>body{margin:8px;display:grid;grid-template-columns:repeat(${sheet.cols},${sheet.width}px);gap:8px;background:#fff;font:18px sans-serif}
      figure{margin:0}img{width:100%;display:block;outline:1px solid #ccc}figcaption{height:26px;line-height:26px}</style>${cells}` });
    await run('Promise.all([...document.images].map(i => i.decode())).then(() => 0)');
    const { data } = await S('Page.captureScreenshot', { format: 'png', clip: { x: 0, y: 0, width: w, height: h, scale: 1 } });
    writeFileSync(join(job.out, sheet.file), Buffer.from(data, 'base64'));
  }
  await answer();
} catch (e) {
  if (e.slow) { errors.push(`${now}が、${SLOW} 秒たっても終わらない`); await answer({ stopped: true }); } else { process.stderr.write(e.message + '\n'); code = 1; }
}
await close();
if (!quitting) process.exit(code);   // やめる途中なら、quit が片付けてから終わる
