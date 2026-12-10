#!/usr/bin/env node
/* Render a motion.json (web motion graphics) on the voice timeline with headless Chromium, frame by frame.

  node motion_render.js motion.json --timeline timeline.json [options]

  --check                    resolve every anchor, lay out every frame and run the QC; no video (fast)
  --out overlay.mov          transparent layer (PNG-in-MOV, RGBA) for ffmpeg or any editor
  --composite picture.mp4    draw straight over --base base.mp4 (or over black when no base) in one pass
  --base base.mp4            the assembled picture (assemble.py) under the graphics
  --stills 0,90,s12.5        review frames (a number is a frame, s12.5 is seconds); PNGs in --stills-dir
  --frames A-B               render only this frame range (inclusive)
  --scale 0.5                draft resolution (0.5 = 540x960)
  --workers 3                parallel browser pages
  --qc-step 2                QC sampling (every Nth frame)
  --report motion_qc.json    where to write the QC report (default: next to the output)
  --crf 14                   H.264 quality for --composite
  --faces faces.json         face boxes of the generated shots (face_tools.py boxes base.mp4): captions move off faces

Writes, next to the output (or the report): *.cues.json (sound cues the graphics imply: whoosh, pop, impact,
type, count, ding, lock, click) and *.boxes.json (every text box per sampled frame).
Exit 1 when an anchor does not resolve, an asset is missing, text leaves the safe zone, two texts overlap, or a
caption sits on another element. Needs: node, the `playwright` package with Chromium, ffmpeg.
*/
const fs = require('fs');
const path = require('path');
const { spawn, spawnSync } = require('child_process');
let chromium;
try { ({ chromium } = require('playwright')); } catch (e) { console.error('playwright is not installed: in the video-producer folder run npm i playwright && npx playwright install chromium'); process.exit(2); }

function args() {
  const a = { _: [] }, v = process.argv.slice(2);
  for (let i = 0; i < v.length; i++) {
    if (v[i].startsWith('--')) {
      const k = v[i].slice(2);
      if (['check'].includes(k)) a[k] = true; else a[k] = v[++i];
    } else a._.push(v[i]);
  }
  return a;
}
const A = args();
if (!A._[0] || !A.timeline) { console.error('usage: motion_render.js motion.json --timeline timeline.json [--check|--out|--composite] …'); process.exit(2); }
const specPath = path.resolve(A._[0]), specDir = path.dirname(specPath);
const spec = JSON.parse(fs.readFileSync(specPath, 'utf8'));
const tl = JSON.parse(fs.readFileSync(path.resolve(A.timeline), 'utf8'));
const FPS = tl.fps, W = tl.width || 1080, H = tl.height || 1920, TOTAL = tl.total_frames;
const faces = A.faces ? JSON.parse(fs.readFileSync(path.resolve(A.faces), 'utf8')) : null;  // face_tools.py boxes: captions keep off faces
// never leave an older render where the new one should be: a stopped run must not look like a finished one
for (const o of [A.out, A.composite]) if (o && fs.existsSync(o)) fs.unlinkSync(o);
const scale = parseFloat(A.scale || '1'), workers = parseInt(A.workers || '3'), qcStep = parseInt(A['qc-step'] || '2');
const MIME = { '.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.webp': 'image/webp', '.svg': 'image/svg+xml', '.gif': 'image/gif',
  '.woff2': 'font/woff2', '.woff': 'font/woff', '.ttf': 'font/ttf', '.otf': 'font/otf' };
const dataURL = p => `data:${MIME[path.extname(p).toLowerCase()] || 'application/octet-stream'};base64,${fs.readFileSync(p).toString('base64')}`;

// ---------- fonts: bundled (OFL) + the project's own ----------
const FONT_DIR = path.resolve(__dirname, '..', '..', 'assets', 'fonts');
const BUNDLED = [['Anton', 'Anton', [400]], ['Barlow Condensed', 'BarlowCondensed', [600, 700, 800]],
  ['Oswald', 'Oswald', [700]], ['Inter', 'Inter', [500, 600, 700, 800]]];
const fonts = [];
for (const [family, file, weights] of BUNDLED) for (const w of weights) {
  const p = path.join(FONT_DIR, `${file}-${w}.woff2`);
  if (fs.existsSync(p)) fonts.push({ family, weight: w, url: dataURL(p) });
}
for (const f of spec.fonts || []) {
  const p = path.resolve(specDir, f.src);
  if (!fs.existsSync(p)) { console.error(`font not found: ${f.src}`); process.exit(1); }
  fonts.push({ family: f.family, weight: f.weight || 400, style: f.style, url: dataURL(p) });
}
// ---------- assets: every "src" in the spec ----------
const assets = {};
(function walk(o) {
  if (Array.isArray(o)) return o.forEach(walk);
  if (o && typeof o === 'object') for (const [k, v] of Object.entries(o)) {
    if (k === 'src' && typeof v === 'string' && !v.startsWith('data:')) {
      const p = path.resolve(specDir, v);
      if (fs.existsSync(p)) assets[v] = dataURL(p);
    } else walk(v);
  }
})(spec.scenes || []);
(function walk(o) { if (o && typeof o === 'object') for (const [k, v] of Object.entries(o)) { if (k === 'src' && typeof v === 'string' && fs.existsSync(path.resolve(specDir, v))) assets[v] = dataURL(path.resolve(specDir, v)); else walk(v); } })(spec.global_layers || []);

// ---------- QC ----------
function analyse(samples, info, setupRes) {
  const E = [...setupRes.errors], Wn = [...setupRes.warnings];
  const safe = info.safe, frameS = qcStep / FPS;
  const out = {}, rail = {}, ov = {}, dense = [];
  const textLayers = Object.fromEntries(info.layers.map(l => [l.id, l]));
  for (const { f, boxes } of samples) {
    const t = f / FPS;
    const txt = boxes.filter(b => b.textual && b.vis >= .5);
    for (const b of txt) {
      const L = textLayers[b.id];
      const settling = L && (t < L.t0 + L.in_dur + .05 || t > L.t1 - L.out_dur - .05);
      if (settling) continue;
      if (b.x0 < safe.x0 - .002 || b.x1 > safe.x1 + .002 || b.y0 < safe.y0 - .002 || b.y1 > safe.y1 + .002) {
        const k = b.id + '|' + b.text; (out[k] = out[k] || { id: b.id, text: b.text, t, n: 0, box: [b.x0, b.y0, b.x1, b.y1] }).n++;
      } else if (b.x1 > safe.rail.x0 && b.y1 > safe.rail.y0) {
        const k = b.id; (rail[k] = rail[k] || { id: b.id, text: b.text, t, n: 0, box: [b.x0, b.y0, b.x1, b.y1] }).n++;
      }
    }
    for (let i = 0; i < boxes.length; i++) for (let j = i + 1; j < boxes.length; j++) {
      const a = boxes[i], b = boxes[j];
      if (a.vis < .5 || b.vis < .5 || a.overlap_ok || b.overlap_ok) continue;
      const cap = a.kind === 'caption' || b.kind === 'caption';
      if (!cap && !(a.textual && b.textual)) continue;
      if (a.group && (a.group === b.group || a.group === b.id)) continue;
      if (b.group && b.group === a.id) continue;
      const ix = Math.max(0, Math.min(a.x1, b.x1) - Math.max(a.x0, b.x0)), iy = Math.max(0, Math.min(a.y1, b.y1) - Math.max(a.y0, b.y0));
      const inter = ix * iy, small = Math.min((a.x1 - a.x0) * (a.y1 - a.y0), (b.x1 - b.x0) * (b.y1 - b.y0));
      if (small > 0 && inter / small > .03) {
        const k = [a.id, b.id].sort().join(' × ') + (cap ? ` («${(a.kind === 'caption' ? a : b).text}»)` : '');
        (ov[k] = ov[k] || { t, n: 0, caption: cap }).n++;
      }
    }
    const words = txt.filter(b => !['caption', 'card', 'form', 'comment'].includes(b.kind) && b.size >= 26).reduce((s, b) => s + (b.text ? b.text.split(/\s+/).length : 0), 0);
    if (words > 18) dense.push({ t, words });
  }
  for (const v of Object.values(out)) if (v.n * frameS >= .3) E.push(`text outside the safe zone for ${(v.n * frameS).toFixed(1)} s from ${v.t.toFixed(2)} s: ${v.id} «${v.text.slice(0, 40)}» box ${v.box.map(x => x.toFixed(3))}`);
  for (const v of Object.values(rail)) if (v.n * frameS >= .3) Wn.push(`text under the right-hand buttons (x > ${safe.rail.x0}) for ${(v.n * frameS).toFixed(1)} s from ${v.t.toFixed(2)} s: ${v.id} «${v.text.slice(0, 40)}»`);
  for (const [k, v] of Object.entries(ov)) if (v.n * frameS >= .2) E.push(`${v.caption ? 'caption covers' : 'texts overlap'}: ${k} for ${(v.n * frameS).toFixed(1)} s from ${v.t.toFixed(2)} s`);
  // a scene that leaves part of the frame empty (a transition pushed it out): black or stale picture on screen
  let gap = null;
  for (const s of samples.concat([{ f: TOTAL, cover: 1 }])) {
    if (s.cover >= 0 && s.cover < .85) { gap = gap || { f0: s.f, n: 0 }; gap.n++; }
    else if (gap) {
      const d = gap.n * frameS, msg = `the screen is partly empty for ${d.toFixed(2)} s from ${(gap.f0 / FPS).toFixed(2)} s (a scene transition moves the picture out of frame)`;
      if (d >= .4) E.push(msg); else if (d >= .2) Wn.push(msg);
      gap = null;
    }
  }
  if (dense.length) Wn.push(`${dense.length * qcStep} frames with > 18 words of graphics on screen (first at ${dense[0].t.toFixed(2)} s, ${dense[0].words} words): one idea per screen`);
  for (const l of info.layers) {
    if (!l.textual) continue;
    const n = l.text.split(/\s+/).filter(Boolean).length, shown = l.t1 - l.t0 - l.in_dur - l.out_dur, need = Math.max(.8, .35 + .2 * n);
    if (shown < need) Wn.push(`${l.id}: ${n} words on screen ${shown.toFixed(2)} s (readable needs ~${need.toFixed(1)} s): anchor it to an earlier word, e.g. the first mention`);
    if (l.size && l.size < 23.5) Wn.push(`${l.id}: text ${Math.round(l.size)} px is too small for a phone (≥ 24 px at 1080 wide)`);
  }
  for (const c of setupRes.blocked_captions || []) Wn.push(`caption «${c}» found no free position: it stays at the default height`);
  return { errors: E, warnings: Wn };
}

// ---------- browser ----------
async function openPage(browser) {
  const page = await browser.newPage({ viewport: { width: W, height: H }, deviceScaleFactor: scale });
  await page.goto('file://' + path.join(__dirname, 'engine.html'));
  const res = await page.evaluate(d => window.MG.setup(d), { spec, timeline: tl, fonts, assets, faces });
  const cdp = await page.context().newCDPSession(page);
  await cdp.send('Emulation.setDefaultBackgroundColorOverride', { color: { r: 0, g: 0, b: 0, a: 0 } });
  const shot = async () => Buffer.from((await cdp.send('Page.captureScreenshot', { format: 'png', optimizeForSpeed: true, fromSurface: true })).data, 'base64');
  return { page, res, shot };
}
const parseFrames = s => { if (!s) return [0, TOTAL - 1]; const [a, b] = s.split('-').map(Number); return [a, Math.min(b, TOTAL - 1)]; };
const outBase = p => p.replace(/\.(mov|mp4|json)$/i, '');

(async () => {
  const browser = await chromium.launch(process.env.PW_CHROMIUM ? {executablePath: process.env.PW_CHROMIUM} : {});
  const w0 = await openPage(browser);
  const info = await w0.page.evaluate(() => window.MG.info());
  // QC sampling
  const samples = [];
  for (let f = 0; f < TOTAL; f += qcStep) {
    await w0.page.evaluate(f => window.MG.seek(f), f);
    samples.push({ f, boxes: await w0.page.evaluate(() => window.MG.boxes()), cover: await w0.page.evaluate(f => window.MG.coverage(f), f) });
  }
  const q = analyse(samples, info, w0.res);
  const target = A.report || A.out || A.composite || path.join(specDir, 'motion');
  const base = outBase(target);
  fs.mkdirSync(path.dirname(path.resolve(base)), { recursive: true });
  fs.writeFileSync(base + '.cues.json', JSON.stringify({ fps: FPS, cues: info.cues }, null, 1));
  fs.writeFileSync(base + '.boxes.json', JSON.stringify({ width: W, height: H, fps: FPS, safe: info.safe, samples }, null, 0));
  const report = { scenes: w0.res.scenes, layers: info.layers.length, caption_groups: w0.res.caption_groups, cues: info.cues.length, ...q };
  fs.writeFileSync(base + '.qc.json', JSON.stringify(report, null, 1));
  for (const e of q.errors) console.log('ERROR', e);
  for (const w of q.warnings) console.log('WARN ', w);
  console.log(`${w0.res.scenes.length} scenes, ${info.layers.length} layers, ${w0.res.caption_groups} caption groups, ${info.cues.length} sound cues → ${base}.cues.json`);

  // stills
  if (A.stills) {
    const dir = A['stills-dir'] || path.join(specDir, 'stills'); fs.mkdirSync(dir, { recursive: true });
    for (const tok of A.stills.split(',')) {
      const f = tok.startsWith('s') ? Math.round(parseFloat(tok.slice(1)) * FPS) : parseInt(tok);
      await w0.page.evaluate(f => window.MG.seek(f), f);
      const png = await w0.shot(), op = path.join(dir, `f${String(f).padStart(5, '0')}.png`);
      const ov = path.join(dir, `.ov_${f}.png`); fs.writeFileSync(ov, png);
      const under = A.base ? ['-ss', (f / FPS).toFixed(4), '-i', A.base] : ['-f', 'lavfi', '-i', `color=c=0x202024:s=${W}x${H}`];
      const r = spawnSync('ffmpeg', ['-y', '-v', 'error', ...under, '-i', ov, '-filter_complex', `[1:v]scale=${W}:${H}[o];[0:v][o]overlay=0:0:format=auto`, '-frames:v', '1', op]);
      fs.unlinkSync(ov);
      if (r.status !== 0) console.error(r.stderr.toString());
      console.log('still', op);
    }
  }
  if (A.check || (!A.out && !A.composite)) { await browser.close(); process.exit(q.errors.length ? 1 : 0); }
  if (q.errors.length && !A.force) { console.log('Fix the errors first (or pass --force 1 for a draft).'); await browser.close(); process.exit(1); }

  // render
  const [fa, fb] = parseFrames(A.frames), n = fb - fa + 1;
  const pages = [w0]; for (let i = 1; i < Math.max(1, workers); i++) pages.push(await openPage(browser));
  const finalOut = A.composite || A.out, tmpOut = path.join(path.dirname(path.resolve(finalOut)), '.partial_' + path.basename(finalOut));
  let ff;
  if (A.composite) {
    const under = A.base ? ['-ss', (fa / FPS).toFixed(4), '-i', A.base] : ['-f', 'lavfi', '-i', `color=c=black:s=${W}x${H}:r=${FPS}`];
    ff = spawn('ffmpeg', ['-y', '-v', 'error', ...under, '-f', 'image2pipe', '-framerate', String(FPS), '-c:v', 'png', '-i', '-',
      '-filter_complex', `[1:v]scale=${W}:${H}:flags=lanczos[o];[0:v][o]overlay=0:0:format=auto:eof_action=pass,format=yuv420p[v]`,
      '-map', '[v]', '-frames:v', String(n), '-c:v', 'libx264', '-crf', A.crf || '14', '-preset', 'medium', '-r', String(FPS), '-movflags', '+faststart', tmpOut],
    { stdio: ['pipe', 'inherit', 'inherit'] });
  } else {
    ff = spawn('ffmpeg', ['-y', '-v', 'error', '-f', 'image2pipe', '-framerate', String(FPS), '-c:v', 'png', '-i', '-', '-c:v', 'png', '-pix_fmt', 'rgba', tmpOut],
      { stdio: ['pipe', 'inherit', 'inherit'] });
  }
  const done = new Map(); let next = 0, written = 0; const t0 = Date.now();
  const write = async () => {
    while (done.has(written)) {
      const buf = done.get(written); done.delete(written); written++;
      if (!ff.stdin.write(buf)) await new Promise(r => ff.stdin.once('drain', r));
      if (written % 150 === 0) console.log(`  ${written}/${n} frames (${((Date.now() - t0) / 1000).toFixed(0)} s)`);
    }
  };
  let writing = Promise.resolve();
  await Promise.all(pages.map(async p => {
    for (;;) {
      const i = next++; if (i >= n) return;
      while (i - written > 60) await new Promise(r => setTimeout(r, 5));
      await p.page.evaluate(f => window.MG.seek(f), fa + i);
      done.set(i, await p.shot());
      writing = writing.then(write);
    }
  }));
  await writing; await write();
  ff.stdin.end();
  const code = await new Promise(r => ff.on('close', r));
  await browser.close();
  if (code !== 0) { console.error('ffmpeg failed'); if (fs.existsSync(tmpOut)) fs.unlinkSync(tmpOut); process.exit(1); }
  const cnt = spawnSync('ffprobe', ['-v', 'error', '-count_frames', '-select_streams', 'v:0', '-show_entries', 'stream=nb_read_frames', '-of', 'csv=p=0', tmpOut]).stdout.toString().trim();
  if (parseInt(cnt) !== n) { console.error(`${cnt} frames written, ${n} expected: output discarded`); fs.unlinkSync(tmpOut); process.exit(1); }
  fs.renameSync(tmpOut, finalOut);
  console.log(`→ ${finalOut}: ${cnt} frames in ${((Date.now() - t0) / 1000).toFixed(0)} s`);
  process.exit(0);
})().catch(e => { console.error(e); process.exit(1); });
