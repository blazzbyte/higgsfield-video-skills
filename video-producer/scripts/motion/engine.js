/* Motion-graphics engine: a deterministic, frame-addressed DOM renderer (window.MG).
 *
 * Every visual property is a pure function of the time t (seconds). There are no CSS transitions, timers or
 * requestAnimationFrame, so rendering frame 417 always gives the same pixels, in any order, in any worker.
 * Spec: references/motion.md. Driven by motion_render.js (Playwright), which seeks frame by frame.
 */
(function () {
  'use strict';

  // ---------- maths ----------
  const EASE = {
    linear: t => t,
    inQuad: t => t * t, outQuad: t => 1 - (1 - t) * (1 - t),
    inOutQuad: t => (t < .5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2),
    inCubic: t => t * t * t, outCubic: t => 1 - Math.pow(1 - t, 3),
    inOutCubic: t => (t < .5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2),
    outQuart: t => 1 - Math.pow(1 - t, 4),
    inExpo: t => (t === 0 ? 0 : Math.pow(2, 10 * t - 10)),
    outExpo: t => (t === 1 ? 1 : 1 - Math.pow(2, -10 * t)),
    inOutSine: t => -(Math.cos(Math.PI * t) - 1) / 2,
    outBack: t => { const c1 = 1.70158, c3 = c1 + 1; return 1 + c3 * Math.pow(t - 1, 3) + c1 * Math.pow(t - 1, 2); },
    outElastic: t => (t === 0 || t === 1 ? t : Math.pow(2, -10 * t) * Math.sin((t * 10 - .75) * (2 * Math.PI / 3)) + 1),
  };
  const ease = n => EASE[n] || EASE.outCubic;
  const clamp = (x, a = 0, b = 1) => Math.max(a, Math.min(b, x));
  const lerp = (a, b, t) => a + (b - a) * t;
  const hash = s => { let h = 2166136261; for (const c of String(s)) { h ^= c.charCodeAt(0); h = Math.imul(h, 16777619); } return h >>> 0; };
  const rng = seed => { let s = (seed >>> 0) || 1; return () => { s ^= s << 13; s >>>= 0; s ^= s >> 17; s ^= s << 5; s >>>= 0; return s / 4294967296; }; };
  const norm = s => String(s).toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/[^a-z0-9]/g, '');
  const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
  const px = v => `${Math.round(v * 100) / 100}px`;

  // ---------- defaults ----------
  const THEME = {
    accent: '#FFD21F', danger: '#E8392F', ok: '#2FBF71', text: '#FFFFFF', muted: '#B9BCC6', ink: '#0B0C10',
    panel: '#16171C', paper: '#EEECE6', paper_ink: '#1B1C20', line: 'rgba(255,255,255,.14)', spot: '#2A2C35',
    label: 'rgba(255,255,255,.74)',
    fonts: { display: 'Anton', body: 'Barlow Condensed', caption: 'Oswald', ui: 'Inter' },
    shadow: '0 5px 0 rgba(0,0,0,.30), 0 12px 34px rgba(0,0,0,.60)',
  };
  // palettes on a dark ground; a spec picks one with theme.preset and may still override any key
  const PRESETS = {
    viral: {},
    neon: { accent: '#2EF2FF', danger: '#FF3D81', ok: '#9BFF5C', ink: '#07051A', panel: '#141033', muted: '#A9A6D6', line: 'rgba(46,242,255,.13)', spot: '#1E1850' },
    blueprint: { accent: '#FFC845', danger: '#FF5A4E', ok: '#5CE1A0', ink: '#0A2540', panel: '#0F3057', text: '#F2F8FF', muted: '#9EC3E6', line: 'rgba(160,210,255,.16)', spot: '#154070' },
    ember: { accent: '#FF8A3D', danger: '#FF4D4D', ok: '#7BD88F', ink: '#120C09', panel: '#1F1712', muted: '#C9B5A6', line: 'rgba(255,170,120,.12)', spot: '#3A2418' },
    acid: { accent: '#C8FF00', danger: '#FF4D4D', ok: '#C8FF00', ink: '#0A0A0A', panel: '#161616', muted: '#9A9A9A', line: 'rgba(200,255,0,.10)', spot: '#1F2410' },
  };
  const TEXT_STYLES = {
    headline: { font: 'display', size: 118, weight: 400, upper: true, lh: 1.0, tracking: .005, shadow: true },
    title: { font: 'display', size: 84, weight: 400, upper: true, lh: 1.02, tracking: .01, shadow: true },
    number: { font: 'display', size: 180, weight: 400, upper: true, lh: 1, tracking: .01, shadow: true },
    kicker: { font: 'body', size: 38, weight: 700, upper: true, lh: 1.1, tracking: .26, color: 'muted', shadow: true },
    note: { font: 'body', size: 46, weight: 700, upper: true, lh: 1.08, tracking: .02, shadow: true },
    body: { font: 'body', size: 50, weight: 600, upper: false, lh: 1.12, tracking: 0, shadow: true },
    label: { font: 'ui', size: 21, weight: 600, upper: true, lh: 1.2, tracking: .14, color: 'label', shadow: 'soft' },
    tag: { font: 'ui', size: 26, weight: 700, upper: true, lh: 1.1, tracking: .08, color: 'ink', bg: 'accent', shadow: false },
  };
  // where text may sit on a 9:16 social feed (fractions of the frame); the right rail holds the like/share buttons
  const SAFE = { x0: .05, y0: .085, x1: .95, y1: .845, rail: { x0: .885, y0: .42 } };

  let S = null;
  const ERR = [], WARN = [];

  // ---------- time anchors ----------
  function findPhrase(phrase, piece, n, after) {
    const toks = String(phrase).split(/\s+/).map(norm).filter(Boolean);
    if (!toks.length) return null;
    const W = S.words; let count = 0;
    for (let i = 0; i + toks.length <= W.length; i++) {
      let ok = true;
      for (let k = 0; k < toks.length; k++) {
        const w = W[i + k];
        if (norm(w.w) !== toks[k] || (piece && w.piece !== piece)) { ok = false; break; }
      }
      if (!ok) continue;
      if (after !== undefined && W[i].f0 / S.fps < after - 1e-6) continue;
      if (++count === (n || 1)) return [W[i], W[i + toks.length - 1]];
    }
    return null;
  }
  // a: number (seconds from ctx.base) | "start" | "end" | "phrase spoken" | {say|word, piece, n, end, offset}
  //    | {shot, end} | {scene, end} | {layer, end} | {t}
  function T(a, ctx, who) {
    if (a === undefined || a === null) return null;
    if (typeof a === 'number') return ctx.base + a;
    if (typeof a === 'string') {
      if (a === 'start') return ctx.start;
      if (a === 'end') return ctx.end;
      if (/^-?\d+(\.\d+)?$/.test(a)) return ctx.base + parseFloat(a);
      a = { say: a };
    }
    const off = a.offset || 0;
    let t = null;
    if (a.say !== undefined || a.word !== undefined) {
      const ph = a.say !== undefined ? a.say : a.word;
      // a phrase is searched from the scene start (an earlier occurrence in another scene is not this one)
      const from = a.after !== undefined ? T(a.after, ctx, who) : (a.anywhere ? undefined : ctx.start - .5);
      const m = findPhrase(ph, a.piece, a.n, from);
      if (!m) { ERR.push(`${who}: «${ph}» is not spoken${a.piece ? ' in piece ' + a.piece : ''}${a.n ? ' (occurrence ' + a.n + ')' : ''}`); return null; }
      t = a.end ? m[1].f1 / S.fps : m[0].f0 / S.fps;
    } else if (a.shot !== undefined) {
      const s = S.shots.find(x => x.id === a.shot);
      if (!s) { ERR.push(`${who}: shot ${a.shot} not in the timeline`); return null; }
      t = (a.end ? s.f1 : s.f0) / S.fps;
    } else if (a.scene !== undefined) {
      const sc = S.scenes.find(x => x.id === a.scene);
      if (!sc) { ERR.push(`${who}: scene ${a.scene} not found (scenes resolve in order)`); return null; }
      t = a.end ? sc.t1 : sc.t0;
    } else if (a.layer !== undefined) {
      const L = S.byId[a.layer];
      if (!L) { ERR.push(`${who}: layer ${a.layer} not found (refer to layers defined earlier)`); return null; }
      t = a.end ? L.t1 : L.t0;
    } else if (a.t !== undefined) t = a.t;
    else { ERR.push(`${who}: unknown time anchor ${JSON.stringify(a)}`); return null; }
    return t + off;
  }

  // ---------- text markup: *accent*  ~danger~  ^muted^  | = line break ----------
  function colorOf(c) {
    if (!c) return null;
    return typeof S.theme[c] === 'string' ? S.theme[c] : c;
  }
  function fontOf(f) { return (S.theme.fonts && S.theme.fonts[f]) || f; }
  function parseMarkup(text, upper) {
    const lines = String(text).split('|');
    return lines.map(line => {
      const out = []; let mode = null;
      const re = /([*~^])|([^*~^]+)/g; let m;
      while ((m = re.exec(line))) {
        if (m[1]) { mode = mode === m[1] ? null : m[1]; continue; }
        for (const w of m[2].split(/(\s+)/)) {
          if (!w) continue;
          if (/^\s+$/.test(w)) { out.push({ space: true }); continue; }
          out.push({ w: upper ? w.toUpperCase() : w, mode });
        }
      }
      return out;
    });
  }
  const MODE_COLOR = { '*': 'accent', '~': 'danger', '^': 'muted' };
  function textShadow(v) {
    if (v === false || v === 'none') return 'none';
    if (v === 'soft') return '0 2px 10px rgba(0,0,0,.65)';
    if (v === true || v === undefined) return S.theme.shadow;
    return v;
  }
  function styleText(el, P) {
    el.style.fontFamily = `"${fontOf(P.font)}"`;
    el.style.fontSize = px(P.size);
    el.style.fontWeight = P.weight;
    el.style.lineHeight = P.lh;
    el.style.letterSpacing = `${P.tracking}em`;
    el.style.color = colorOf(P.color) || S.theme.text;
    el.style.textShadow = textShadow(P.shadow);
    if (P.stroke) el.style.webkitTextStroke = `${P.stroke}px ${colorOf(P.stroke_color) || 'rgba(0,0,0,.85)'}`;
    if (P.bg) { el.style.background = colorOf(P.bg); el.style.padding = `${px(P.size * .18)} ${px(P.size * .4)}`; el.style.borderRadius = px(P.size * .18); }
  }
  function wordsHTML(lines, P) {
    let i = 0;
    return lines.map(l => '<div class="ln">' + l.map(t => t.space ? ' ' :
      `<span class="w" data-i="${i++}" style="${t.mode ? 'color:' + colorOf(MODE_COLOR[t.mode]) : ''}">${esc(t.w)}</span>`).join('') + '</div>').join('');
  }

  // ---------- presets: in / out ----------
  // each f(p, st, lay) mutates the state; p is already eased (0..1). dx, dy are fractions of the frame.
  const IN = {
    none: { dur: 0, f: () => {} },
    cut: { dur: 0, f: () => {} },
    fade: { dur: .28, ease: 'outQuad', f: (p, s) => { s.opacity *= p; } },
    pop: { dur: .4, ease: 'linear', f: (p, s) => { s.scale *= lerp(.35, 1, EASE.outBack(p)); s.opacity *= clamp(p * 4); } },
    rise: { dur: .45, ease: 'outCubic', f: (p, s) => { s.dy += (1 - p) * .04; s.opacity *= clamp(p * 2); } },
    drop: { dur: .45, ease: 'outCubic', f: (p, s) => { s.dy -= (1 - p) * .04; s.opacity *= clamp(p * 2); } },
    slide_left: { dur: .5, ease: 'outExpo', f: (p, s) => { s.dx += (1 - p) * .9; s.blur += (1 - p) * 10; } },
    slide_right: { dur: .5, ease: 'outExpo', f: (p, s) => { s.dx -= (1 - p) * .9; s.blur += (1 - p) * 10; } },
    slide_up: { dur: .5, ease: 'outExpo', f: (p, s) => { s.dy += (1 - p) * .5; s.blur += (1 - p) * 10; } },
    zoom: { dur: .5, ease: 'outExpo', f: (p, s) => { s.scale *= lerp(1.9, 1, p); s.opacity *= clamp(p * 2.5); s.blur += (1 - p) * 14; } },
    zoom_out: { dur: .5, ease: 'outExpo', f: (p, s) => { s.scale *= lerp(.55, 1, p); s.opacity *= clamp(p * 2.5); } },
    blur: { dur: .45, ease: 'outCubic', f: (p, s) => { s.blur += (1 - p) * 18; s.opacity *= p; s.scale *= lerp(1.08, 1, p); } },
    slam: { dur: .32, ease: 'linear', impact: .62, f: (p, s) => {
      const a = .62;
      if (p < a) s.scale *= lerp(2.7, .93, EASE.inQuad(p / a)); else s.scale *= lerp(.93, 1, EASE.outBack((p - a) / (1 - a)));
      s.opacity *= clamp(p * 5);
    } },
    wipe: { dur: .45, ease: 'inOutCubic', f: (p, s) => { s.clip = `inset(-20% ${((1 - p) * 100).toFixed(2)}% -20% -5%)`; } },
    wipe_up: { dur: .45, ease: 'inOutCubic', f: (p, s) => { s.clip = `inset(${((1 - p) * 100).toFixed(2)}% -5% -20% -5%)`; } },
    // handled by the component (per word / per char / counting / drawing); the layer itself only fades in fast
    words: { dur: .12, ease: 'linear', f: () => {} },
    type: { dur: 0, f: () => {} },
    count: { dur: .15, ease: 'linear', f: (p, s) => { s.opacity *= p; } },
    scramble: { dur: .1, ease: 'linear', f: (p, s) => { s.opacity *= p; } },
    draw: { dur: 0, f: () => {} },
    build: { dur: .45, ease: 'outCubic', f: (p, s) => { s.dy += (1 - p) * .03; s.opacity *= clamp(p * 2); } },
  };
  const OUT = {
    none: { dur: 0, f: () => {} },
    cut: { dur: 0, f: () => {} },
    fade: { dur: .25, ease: 'inQuad', f: (q, s) => { s.opacity *= 1 - q; } },
    pop: { dur: .25, ease: 'inQuad', f: (q, s) => { s.scale *= lerp(1, .6, q); s.opacity *= 1 - q; } },
    fall: { dur: .3, ease: 'inQuad', f: (q, s) => { s.dy += q * .05; s.opacity *= 1 - q; } },
    rise: { dur: .3, ease: 'inQuad', f: (q, s) => { s.dy -= q * .05; s.opacity *= 1 - q; } },
    zoom: { dur: .3, ease: 'inQuad', f: (q, s) => { s.scale *= lerp(1, 1.5, q); s.opacity *= 1 - q; s.blur += q * 12; } },
    blur: { dur: .3, ease: 'inQuad', f: (q, s) => { s.blur += q * 16; s.opacity *= 1 - q; } },
    wipe: { dur: .35, ease: 'inOutCubic', f: (q, s) => { s.clip = `inset(-20% -5% -20% ${(q * 100).toFixed(2)}%)`; } },
    slide_left: { dur: .4, ease: 'inExpo', f: (q, s) => { s.dx -= q * .9; s.blur += q * 10; } },
    slide_right: { dur: .4, ease: 'inExpo', f: (q, s) => { s.dx += q * .9; s.blur += q * 10; } },
  };
  function preset(v, table, dflt) {
    const o = typeof v === 'object' && v ? v : { type: v || dflt };
    const base = table[o.type];
    if (!base) { ERR.push(`unknown animation «${o.type}» (${Object.keys(table).join(', ')})`); return { type: 'none', ...table.none }; }
    return { ...base, ...o, dur: o.dur !== undefined ? o.dur : base.dur, ease: o.ease || base.ease };
  }

  // ---------- built-in shapes ----------
  const ICONS = {
    document: '<path d="M6 2h8l5 5v15H6z" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"/><path d="M14 2v5h5M9 12h7M9 15.5h7M9 19h4" stroke="currentColor" stroke-width="1.8" fill="none" stroke-linecap="round"/>',
    alert: '<path d="M12 3 2.5 20h19z" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linejoin="round"/><path d="M12 9.5v5" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/><circle cx="12" cy="17.3" r="1.2" fill="currentColor"/>',
    check: '<circle cx="12" cy="12" r="9.5" fill="none" stroke="currentColor" stroke-width="1.9"/><path d="m7.5 12.3 3 3 6-6.3" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>',
    cross: '<circle cx="12" cy="12" r="9.5" fill="none" stroke="currentColor" stroke-width="1.9"/><path d="m8.5 8.5 7 7m0-7-7 7" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/>',
    chat: '<path d="M4 5h16v11H9l-5 4z" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linejoin="round"/><path d="M8 9.5h8M8 12.5h5" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/>',
    pin: '<path d="M12 22s7-6.6 7-12a7 7 0 0 0-14 0c0 5.4 7 12 7 12z" fill="none" stroke="currentColor" stroke-width="1.9"/><circle cx="12" cy="10" r="2.6" fill="currentColor"/>',
    clock: '<circle cx="12" cy="12" r="9.5" fill="none" stroke="currentColor" stroke-width="1.9"/><path d="M12 6.5V12l3.8 2.4" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>',
    money: '<rect x="2.5" y="6" width="19" height="12" rx="2" fill="none" stroke="currentColor" stroke-width="1.9"/><circle cx="12" cy="12" r="2.8" fill="none" stroke="currentColor" stroke-width="1.8"/><path d="M6 9.5v5M18 9.5v5" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/>',
    key: '<circle cx="8" cy="12" r="4" fill="none" stroke="currentColor" stroke-width="1.9"/><path d="M12 12h9m-3 0v3m-3-3v2" stroke="currentColor" stroke-width="1.9" stroke-linecap="round"/>',
    phone: '<rect x="6.5" y="2.5" width="11" height="19" rx="2.2" fill="none" stroke="currentColor" stroke-width="1.9"/><path d="M10.5 18.5h3" stroke="currentColor" stroke-width="1.9" stroke-linecap="round"/>',
    search: '<circle cx="10.5" cy="10.5" r="6.5" fill="none" stroke="currentColor" stroke-width="2"/><path d="m15.5 15.5 5.5 5.5" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/>',
    lock: '<rect x="4.5" y="10.5" width="15" height="10.5" rx="2" fill="none" stroke="currentColor" stroke-width="1.9"/><path d="M8 10.5V7.5a4 4 0 0 1 8 0v3" fill="none" stroke="currentColor" stroke-width="1.9"/>',
    shield: '<path d="M12 2.8 4.5 5.8v5.6c0 4.6 3.1 8.3 7.5 9.8 4.4-1.5 7.5-5.2 7.5-9.8V5.8z" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linejoin="round"/>',
    user: '<circle cx="12" cy="8" r="4" fill="none" stroke="currentColor" stroke-width="1.9"/><path d="M4.5 21a7.5 7.5 0 0 1 15 0" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round"/>',
    heart: '<path d="M12 20.5s-8-4.9-8-10.6A4.4 4.4 0 0 1 12 7a4.4 4.4 0 0 1 8 2.9c0 5.7-8 10.6-8 10.6z" fill="currentColor"/>',
    star: '<path d="m12 2.8 2.8 5.9 6.4.8-4.7 4.4 1.2 6.4L12 17.2l-5.7 3.1 1.2-6.4-4.7-4.4 6.4-.8z" fill="currentColor"/>',
    calendar: '<rect x="3.5" y="5" width="17" height="16" rx="2" fill="none" stroke="currentColor" stroke-width="1.9"/><path d="M3.5 10h17M8 3v4m8-4v4" stroke="currentColor" stroke-width="1.9" stroke-linecap="round"/>',
    arrow_right: '<path d="M4 12h15m-6-6 6 6-6 6" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>',
    arrow_down: '<path d="M12 4v15m-6-6 6 6 6-6" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>',
    speedometer: '<path d="M3.5 17a8.5 8.5 0 1 1 17 0" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round"/><path d="m12 17 4.5-6" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/><circle cx="12" cy="17" r="1.6" fill="currentColor"/>',
  };
  function carSVG(color, opt = {}) {
    const c = color || '#9DA1A9', dark = opt.shade || 'rgba(0,0,0,.28)', glass = opt.glass || '#2B2F37';
    const wheel = x => `<circle cx="${x}" cy="152" r="41" fill="#0E0F12"/><circle cx="${x}" cy="152" r="35" fill="#1A1B1F"/>` +
      `<circle cx="${x}" cy="152" r="22" fill="#C9CCD2"/><circle cx="${x}" cy="152" r="22" fill="none" stroke="#8B9098" stroke-width="3"/>` +
      [0, 72, 144, 216, 288].map(a => `<path d="M${x} 152 L${x + 19 * Math.cos(a * Math.PI / 180)} ${152 + 19 * Math.sin(a * Math.PI / 180)}" stroke="#8B9098" stroke-width="5" stroke-linecap="round"/>`).join('') +
      `<circle cx="${x}" cy="152" r="6" fill="#6E737B"/>`;
    return `<svg viewBox="0 0 600 205" xmlns="http://www.w3.org/2000/svg">
<ellipse cx="300" cy="192" rx="272" ry="9" fill="rgba(0,0,0,.5)"/>
<path d="M28 150 L28 122 Q30 103 58 98 L150 90 Q196 50 246 44 L398 42 Q438 44 470 80 L542 92 Q576 99 580 120 L583 148 Q582 162 562 163 L40 163 Q28 162 28 150 Z" fill="${c}"/>
<path d="M28 136 L583 132 L583 148 Q582 162 562 163 L40 163 Q28 162 28 150 Z" fill="${dark}"/>
<path d="M168 90 Q203 58 246 52 L298 51 L298 90 Z" fill="${glass}"/>
<path d="M310 51 L396 50 Q428 53 452 86 L310 90 Z" fill="${glass}"/>
<path d="M44 114 L572 108" stroke="${dark}" stroke-width="3"/>
<path d="M304 92 L302 158 M178 96 L176 156 M436 92 L438 156" stroke="${dark}" stroke-width="3"/>
<rect x="248" y="104" width="26" height="6" rx="3" fill="${dark}"/><rect x="392" y="102" width="26" height="6" rx="3" fill="${dark}"/>
<path d="M552 104 L579 110 L578 121 L550 117 Z" fill="#F4F1E8"/>
<rect x="28" y="108" width="13" height="14" rx="2" fill="#B3261E"/>
<path d="M90 150 A50 50 0 0 1 190 150" fill="#0B0C0F"/><path d="M410 150 A50 50 0 0 1 510 150" fill="#0B0C0F"/>
${wheel(140)}${wheel(460)}</svg>`;
  }
  function iconSVG(name, color) {
    if (name === 'car' || name === 'car_sedan') return carSVG(color);
    if (!ICONS[name]) { ERR.push(`unknown icon «${name}» (${['car', ...Object.keys(ICONS)].join(', ')})`); return ''; }
    return `<svg viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg" style="color:${color || 'currentColor'}">${ICONS[name]}</svg>`;
  }

  // ---------- components ----------
  // build(lay, P, el): fills el.inner; may set lay.update(t, st) and lay.textual / lay.text
  const COMP = {};
  function textProps(L, dflt = 'headline') {
    const st = TEXT_STYLES[L.style || dflt] || TEXT_STYLES.headline;
    const P = { ...st, ...L };
    for (const k of ['font', 'size', 'weight', 'lh', 'tracking', 'upper', 'shadow', 'color', 'bg']) if (L[k] === undefined && st[k] !== undefined) P[k] = st[k];
    return P;
  }
  COMP.text = {
    in: 'pop',
    build(lay, L, el) {
      const P = textProps(L);
      const box = document.createElement('div'); box.className = 'tx';
      styleText(box, P);
      box.style.textAlign = L.align || 'center';
      box.style.maxWidth = px((L.w || .86) * S.W);
      const lines = parseMarkup(L.text || '', P.upper);
      box.innerHTML = wordsHTML(lines, P);
      el.appendChild(box);
      lay.textual = true; lay.text = lines.flat().filter(t => !t.space).map(t => t.w).join(' ');
      lay.box = box; lay.size = P.size;
      lay.spans = [...box.querySelectorAll('.w')];
      lay.fit = L.fit !== false;
      const mode = lay.inP.type;
      if (mode === 'words') {
        const stag = lay.inP.stagger || .07;
        let cursor = lay.t0;
        lay.wordT = lay.spans.map((sp, i) => {
          if (lay.inP.sync) { // each word appears when the voice says it (searched from the layer start)
            const m = findPhrase(sp.textContent, null, 1, cursor - .35);
            if (m && m[0].f0 / S.fps < lay.t1) { cursor = m[0].f0 / S.fps; return cursor - .03; }
          }
          return lay.t0 + i * stag;
        });
      }
      if (mode === 'type') {
        const full = lines.map(l => l.map(t => t.space ? ' ' : t.w).join(''));
        lay.typeFull = full; lay.cps = lay.inP.cps || 26;
        lay.typeDur = full.join('').length / lay.cps;
        lay.cue('type', lay.t0, lay.typeDur);
      }
      lay.update = (t) => {
        if (mode === 'words') {
          lay.spans.forEach((sp, i) => {
            const p = clamp((t - lay.wordT[i]) / .22);
            sp.style.opacity = clamp(p * 4);
            sp.style.transform = `translateY(${px((1 - EASE.outBack(p)) * .25 * P.size)}) scale(${lerp(.6, 1, EASE.outBack(p))})`;
          });
        } else if (mode === 'type') {
          let n = Math.floor((t - lay.t0) * lay.cps);
          const caret = (t - lay.t0) < lay.typeDur + .6 && Math.floor((t - lay.t0) / .45) % 2 === 0;
          let html = '';
          lay.typeFull.forEach(line => {
            const k = clamp(n, 0, line.length); n -= line.length;
            html += `<div class="ln">${esc(line.slice(0, k))}<span style="opacity:0">${esc(line.slice(k))}</span></div>`;
          });
          box.innerHTML = html;
          if (caret) box.lastElementChild.insertAdjacentHTML('beforeend', `<span class="caret" style="background:${colorOf('accent')}"></span>`);
        }
      };
    },
  };
  COMP.number = {
    in: 'count',
    build(lay, L, el) {
      const P = textProps(L, 'number');
      const box = document.createElement('div'); box.className = 'tx num';
      styleText(box, P);
      el.appendChild(box);
      const f = L.format || {};
      const fmt = v => {
        const dec = f.dec || 0, sep = f.sep !== undefined ? f.sep : '.', dsep = f.dsep || ',';
        let [i, d] = Math.abs(v).toFixed(dec).split('.');
        i = i.replace(/\B(?=(\d{3})+(?!\d))/g, sep);
        return (v < 0 ? '-' : '') + (f.prefix || '') + i + (d ? dsep + d : '') + (f.suffix || '');
      };
      const unit = L.unit ? `<span class="unit" style="font-size:.36em;margin-left:.18em;letter-spacing:.04em;font-family:'${fontOf('body')}';font-weight:800">${esc(L.unit)}</span>` : '';
      const cells = s => [...s].map(ch => /\d|\?/.test(ch) ? `<span class="dg">${esc(ch)}</span>` : esc(ch)).join('');
      const mode = lay.inP.type;
      const target = L.text !== undefined ? String(L.text) : fmt(L.value || 0);
      const cdur = L.count_dur || 1.0;
      lay.textual = true; lay.text = target + (L.unit ? ' ' + L.unit : ''); lay.box = box; lay.size = P.size;
      if (mode === 'count' && L.value !== undefined) { lay.cue('count', lay.t0, cdur); lay.cue('ding', lay.t0 + cdur); }
      if (mode === 'scramble') lay.cue('count', lay.t0, cdur);
      let last = null;
      lay.update = (t) => {
        let s;
        const p = clamp((t - lay.t0) / cdur);
        if (mode === 'count' && L.value !== undefined) s = fmt(lerp(L.from || 0, L.value, EASE.outCubic(p)));
        else if (mode === 'scramble') {
          const r = rng(hash(lay.id) + Math.floor(t * 30));
          s = [...target].map((ch, i, a) => (p * (a.length + 1) > i + 1 || !/[\d?]/.test(ch)) ? ch : String(Math.floor(r() * 10))).join('');
        } else s = target;
        if (s !== last) { box.innerHTML = cells(s) + unit; last = s; }
      };
    },
  };
  COMP.card = {
    in: 'build',
    build(lay, L, el) {
      const paper = (L.theme || 'paper') === 'paper';
      const fg = paper ? S.theme.paper_ink : S.theme.text, bg = paper ? S.theme.paper : S.theme.panel;
      const W = (L.w || .78) * S.W, u = W / 860; // u: scale unit (designed at 860 px wide)
      const card = document.createElement('div'); card.className = 'card';
      Object.assign(card.style, { width: px(W), background: bg, color: fg, borderRadius: px(18 * u), overflow: 'hidden',
        boxShadow: `0 ${px(30 * u)} ${px(80 * u)} rgba(0,0,0,.55)${L.glow ? `, 0 0 ${px(70 * u)} ${colorOf(L.glow)}` : ''}`,
        fontFamily: `"${fontOf('ui')}"`, position: 'relative' });
      let h = '';
      if (L.header) h += `<div style="background:#1E1F24;color:#fff;padding:${px(22 * u)} ${px(30 * u)} ${px(18 * u)}">` +
        (L.header.small ? `<div style="font:600 ${px(19 * u)} '${fontOf('ui')}';letter-spacing:.08em;opacity:.8;text-transform:uppercase">${esc(L.header.small)}</div>` : '') +
        (L.header.title ? `<div style="font:400 ${px(40 * u)} '${fontOf('display')}';letter-spacing:.01em;text-transform:uppercase;margin-top:${px(4 * u)}">${esc(L.header.title)}</div>` : '') + '</div>';
      if (L.stripe) h += `<div style="background:${colorOf('accent')};color:#111;font:800 ${px(18 * u)} '${fontOf('ui')}';letter-spacing:.06em;text-transform:uppercase;padding:${px(9 * u)} ${px(30 * u)}">${esc(L.stripe)}</div>`;
      h += `<div class="rows" style="padding:${px(14 * u)} ${px(30 * u)} ${px(24 * u)}">`;
      (L.rows || []).forEach((r, i) => {
        const v = r.redact ? `<span style="display:inline-block;width:${px((r.redact === true ? 190 : r.redact) * u)};height:${px(24 * u)};background:#151515;vertical-align:middle"></span>` : esc(r.v || '');
        h += `<div class="row" data-i="${i}" style="display:flex;justify-content:space-between;align-items:center;padding:${px(13 * u)} 0;border-bottom:${px(1.5 * u)} solid ${paper ? 'rgba(0,0,0,.10)' : 'rgba(255,255,255,.10)'};font:500 ${px(27 * u)} '${fontOf('ui')}'">` +
          `<span style="opacity:.62">${esc(r.k || '')}</span><span style="font-weight:700">${v}</span></div>`;
      });
      if (L.section) h += `<div style="font:700 ${px(21 * u)} '${fontOf('ui')}';letter-spacing:.06em;opacity:.72;text-transform:uppercase;margin-top:${px(22 * u)}">${esc(L.section)}</div>`;
      if (L.box) h += `<div style="height:${px((L.box.h || 150) * u)};margin-top:${px(12 * u)};border:${px(2 * u)} dashed ${paper ? 'rgba(0,0,0,.18)' : 'rgba(255,255,255,.2)'};border-radius:${px(10 * u)}"></div>`;
      h += '</div>';
      if (L.watermark) h += `<div style="position:absolute;left:50%;top:52%;transform:translate(-50%,-50%) rotate(-24deg);font:400 ${px(88 * u)} '${fontOf('display')}';letter-spacing:.06em;text-transform:uppercase;color:${paper ? 'rgba(0,0,0,.07)' : 'rgba(255,255,255,.06)'};white-space:nowrap;pointer-events:none">${esc(L.watermark)}</div>`;
      card.innerHTML = h;
      el.appendChild(card);
      lay.textual = true; lay.box = card; lay.size = 27 * u; lay.solid = true;
      lay.text = [L.header && L.header.title, L.stripe, ...(L.rows || []).map(r => r.k)].filter(Boolean).join(' ');
      const rows = [...card.querySelectorAll('.row')], stag = L.rows_stagger !== undefined ? L.rows_stagger : .07;
      lay.update = (t) => {
        rows.forEach((r, i) => {
          const p = clamp((t - lay.t0 - .18 - i * stag) / .3);
          r.style.opacity = stag ? EASE.outQuad(p) : 1;
          r.style.transform = stag ? `translateX(${px((1 - EASE.outCubic(p)) * 24 * u)})` : '';
        });
      };
    },
  };
  COMP.stamp = {
    in: 'slam',
    build(lay, L, el) {
      const c = colorOf(L.color || 'danger'), size = L.size || 64;
      const st = document.createElement('div'); st.className = 'stamp';
      Object.assign(st.style, { color: c, border: `${px(size * .1)} solid ${c}`, borderRadius: px(size * .22),
        padding: `${px(size * .22)} ${px(size * .45)}`, font: `400 ${px(size)}/1.0 "${fontOf('display')}"`, letterSpacing: '.02em',
        textAlign: 'center', textTransform: 'uppercase', background: L.fill ? colorOf(L.fill) : 'rgba(255,255,255,.04)',
        boxShadow: L.glow === false ? 'none' : `0 0 ${px(size * .6)} ${c}66, inset 0 0 ${px(size * .3)} ${c}33`,
        textShadow: 'none' });
      st.innerHTML = String(L.text || '').split('|').map(esc).join('<br>');
      el.appendChild(st);
      lay.textual = true; lay.text = String(L.text || '').replace(/\|/g, ' '); lay.box = st; lay.size = size;
      if (L.rot === undefined) lay.baseRot = -8;
    },
  };
  COMP.pill = {
    in: 'rise',
    build(lay, L, el) {
      const W = (L.w || .78) * S.W, u = W / 860;
      const d = document.createElement('div'); d.className = 'pill';
      Object.assign(d.style, { width: px(W), display: 'flex', alignItems: 'center', gap: px(26 * u), padding: `${px(24 * u)} ${px(28 * u)}`,
        background: colorOf(L.bg) || `color-mix(in srgb, ${S.theme.panel} 92%, transparent)`, border: `${px(2 * u)} solid ${colorOf(L.border) || 'rgba(255,255,255,.12)'}`,
        borderRadius: px(22 * u), boxShadow: `0 ${px(18 * u)} ${px(50 * u)} rgba(0,0,0,.5)` });
      const ic = L.icon ? `<div style="flex:none;width:${px(84 * u)};height:${px(84 * u)};border-radius:${px(14 * u)};background:${colorOf(L.icon_bg) || '#EEECE6'};display:flex;align-items:center;justify-content:center;color:${colorOf(L.icon_color) || '#1B1C20'}"><div style="width:62%;height:62%">${iconSVG(L.icon)}</div></div>` : '';
      d.innerHTML = ic + `<div style="flex:1;min-width:0">` +
        `<div style="font:400 ${px((L.title_size || 44) * u)}/1.02 '${fontOf('display')}';color:${colorOf(L.color) || S.theme.text};text-transform:uppercase;letter-spacing:.01em">${esc(L.title || '')}</div>` +
        (L.sub ? `<div style="font:600 ${px(26 * u)} '${fontOf('ui')}';color:${colorOf(L.sub_color || 'accent')};margin-top:${px(8 * u)}">${esc(L.sub)}</div>` : '') + '</div>';
      el.appendChild(d);
      lay.textual = true; lay.text = `${L.title || ''} ${L.sub || ''}`.trim(); lay.box = d; lay.size = (L.sub ? 26 : (L.title_size || 44)) * u; lay.solid = true;
    },
  };
  COMP.badge = {
    in: 'pop',
    build(lay, L, el) {
      const s = L.size || 86;
      const d = document.createElement('div'); d.className = 'badge';
      Object.assign(d.style, { width: px(s), height: px(s), borderRadius: px(s * .2), background: colorOf(L.bg || 'accent'),
        color: colorOf(L.color || 'ink'), display: 'flex', alignItems: 'center', justifyContent: 'center',
        font: `400 ${px(s * .66)}/1 "${fontOf('display')}"`, boxShadow: '0 8px 24px rgba(0,0,0,.45)' });
      d.textContent = L.text || '';
      el.appendChild(d);
      lay.textual = true; lay.text = L.text || ''; lay.box = d; lay.size = s * .66;
    },
  };
  COMP.icon = {
    in: 'pop',
    build(lay, L, el) {
      const d = document.createElement('div'); d.className = 'icon';
      const w = (L.w || .2) * S.W;
      d.style.width = px(w);
      d.style.color = colorOf(L.color) || S.theme.text;
      d.style.filter = L.shadow === false ? '' : 'drop-shadow(0 10px 22px rgba(0,0,0,.5))';
      d.innerHTML = (L.name === 'car' || L.name === 'car_sedan') ? carSVG(colorOf(L.color), L) : iconSVG(L.name, colorOf(L.color));
      el.appendChild(d);
      lay.box = d; lay.solid = !!L.solid;
    },
  };
  COMP.image = {
    in: 'fade',
    build(lay, L, el) {
      const img = document.createElement('img');
      img.src = (S.assets[L.src] || L.src);
      if (!S.assets[L.src]) ERR.push(`${lay.id}: image «${L.src}» was not loaded`);
      Object.assign(img.style, { width: px((L.w || .5) * S.W), height: L.h ? px(L.h * S.H) : 'auto', objectFit: L.fit || 'contain',
        borderRadius: L.radius ? px(L.radius) : '0', display: 'block',
        filter: L.shadow ? 'drop-shadow(0 16px 30px rgba(0,0,0,.55))' : '' });
      el.appendChild(img);
      lay.box = img; lay.solid = !!L.solid;
    },
  };
  // ---------- drawn art: svg with tracks, and script layers ----------
  const dataText = url => {
    const b = atob(String(url).split(',')[1] || '');
    return new TextDecoder().decode(Uint8Array.from(b, c => c.charCodeAt(0)));
  };
  function sourceOf(lay, L, key) {
    if (L.src) {
      if (!S.assets[L.src]) { ERR.push(`${lay.id}: file «${L.src}» was not loaded`); return ''; }
      return dataText(S.assets[L.src]);
    }
    return L[key] || '';
  }
  // "{accent}" in art becomes the theme's colour, so a drawing follows the palette
  const themed = s => String(s).replace(/\{(\w+)\}/g, (m, k) => (typeof S.theme[k] === 'string' ? S.theme[k] : m));
  let cnv = null;
  function rgbaOf(c) {
    if (!cnv) cnv = document.createElement('canvas').getContext('2d');
    cnv.fillStyle = '#000'; cnv.fillStyle = colorOf(c) || c;
    const v = cnv.fillStyle;
    if (v[0] === '#') return [parseInt(v.slice(1, 3), 16), parseInt(v.slice(3, 5), 16), parseInt(v.slice(5, 7), 16), 1];
    const m = v.match(/[\d.]+/g) || [0, 0, 0, 1];
    return [+m[0], +m[1], +m[2], m[3] !== undefined ? +m[3] : 1];
  }
  const COLOR_PROPS = new Set(['fill', 'stroke', 'stop-color', 'color', 'flood-color']);
  const XF_PROPS = { tx: 0, ty: 0, rot: 0, scale: 1, sx: 1, sy: 1 };
  const NUM_RE = /-?\d*\.?\d+(?:e[-+]?\d+)?/gi;
  function mixValue(prop, a, b, p) {
    if (typeof a === 'number' && typeof b === 'number') return lerp(a, b, p);
    if (COLOR_PROPS.has(prop)) {
      const x = rgbaOf(a), y = rgbaOf(b);
      return `rgba(${x.slice(0, 3).map((v, i) => Math.round(lerp(v, y[i], p))).join(',')},${lerp(x[3], y[3], p).toFixed(3)})`;
    }
    const na = String(a).match(NUM_RE), nb = String(b).match(NUM_RE);
    if (na && nb && na.length === nb.length) { let i = 0; return String(b).replace(NUM_RE, () => { const v = lerp(+na[i], +nb[i], p); i++; return +v.toFixed(3); }); }
    return p < 1 ? a : b;
  }
  function readProp(e, prop) {
    if (prop in XF_PROPS) return XF_PROPS[prop];
    if (prop === 'draw') return 1;
    if (prop === 'count') return parseFloat(String(e.textContent).replace(/[^\d.-]/g, '')) || 0;
    if (prop === 'text') return e.textContent;
    if (prop === 'opacity') return e.hasAttribute('opacity') ? +e.getAttribute('opacity') : 1;
    const v = e.getAttribute(prop);
    if (v !== null) return /^-?[\d.]+$/.test(v) ? +v : v;
    return COLOR_PROPS.has(prop) ? getComputedStyle(e).getPropertyValue(prop) : 0;
  }
  COMP.svg = {
    in: 'pop',
    build(lay, L, el, ctx) {
      const d = document.createElement('div'); d.className = 'art';
      d.style.width = px((L.w || .6) * S.W);
      if (L.shadow) d.style.filter = 'drop-shadow(0 14px 28px rgba(0,0,0,.5))';
      d.innerHTML = themed(sourceOf(lay, L, 'svg'));
      el.appendChild(d);
      lay.box = d; lay.solid = !!L.solid;
      const svg = d.querySelector('svg');
      if (!svg) { ERR.push(`${lay.id}: no <svg> element (give "svg" markup or a .svg "src")`); return; }
      svg.setAttribute('width', '100%'); svg.removeAttribute('height');
      Object.assign(svg.style, { display: 'block', overflow: 'visible' });
      lay.text = [...svg.querySelectorAll('text')].map(x => x.textContent.trim()).filter(Boolean).join(' ');
      const fmtOf = f => v => { f = f || {}; const s = Math.abs(v).toFixed(f.dec || 0).replace(/\B(?=(\d{3})+(?!\d))/g, f.sep !== undefined ? f.sep : '.'); return (v < 0 ? '-' : '') + (f.prefix || '') + s + (f.suffix || ''); };
      // per element: the value of each animated property over time (segments run one after another)
      const items = new Map();
      const item = e => { if (!items.has(e)) items.set(e, { e, segs: {}, base: {}, loops: [] }); return items.get(e); };
      const tracks = (L.tracks || []).map((tr, i) => ({ tr, i, t: T(tr.at, ctx, `${lay.id}.tracks[${i}]`) }))
        .map(o => ({ ...o, t: o.t === null ? lay.t0 : o.t })).sort((a, b) => a.t - b.t || a.i - b.i);
      for (const { tr, i, t } of tracks) {
        const who = `${lay.id}.tracks[${i}]`;
        let els = [];
        try { els = [...svg.querySelectorAll(tr.sel)]; } catch (e) { ERR.push(`${who}: bad selector «${tr.sel}»`); continue; }
        if (!els.length) { ERR.push(`${who}: «${tr.sel}» matches nothing in the svg`); continue; }
        const dur = tr.dur !== undefined ? tr.dur : .6, stag = tr.stagger || 0, until = T(tr.until, ctx, who);
        if (tr.sfx) lay.cue(tr.sfx, t, dur + stag * (els.length - 1));
        els.forEach((e, k) => {
          const it = item(e), t0 = t + k * stag;
          if ((tr.to && Object.keys(tr.to).some(p => p in XF_PROPS)) || (tr.loop && ['rot', 'scale', 'tx', 'ty'].some(p => p in tr.loop))) {
            if (e.hasAttribute('transform')) ERR.push(`${who}: «${tr.sel}» has a transform attribute; wrap it in a <g> and move that instead`);
            e.style.transformBox = 'fill-box'; e.style.transformOrigin = tr.origin || e.style.transformOrigin || 'center';
          }
          for (const [p, v0] of Object.entries(tr.to || {})) {
            if (p === 'draw' && typeof e.getTotalLength !== 'function') { ERR.push(`${who}: draw needs a shape (path, line, circle, rect, polyline)`); continue; }
            const val = x => (typeof x === 'string' ? (COLOR_PROPS.has(p) ? colorOf(themed(x)) : themed(x)) : x);
            const given = tr.from && tr.from[p] !== undefined ? val(Array.isArray(tr.from[p]) ? tr.from[p][k % tr.from[p].length] : tr.from[p]) : undefined;
            if (!it.segs[p]) { it.segs[p] = []; it.base[p] = given !== undefined ? given : readProp(e, p); }
            const segs = it.segs[p], prev = segs.length ? segs[segs.length - 1].to : it.base[p];
            const from = segs.length && given !== undefined ? given : prev;
            const to = val(Array.isArray(v0) ? v0[k % v0.length] : v0);
            segs.push({ t: t0, dur, ease: tr.ease || 'inOutCubic', from, to });
          }
          if (tr.loop) it.loops.push({ t0, t1: until === null ? Infinity : until, period: tr.loop.period || 1.2, phase: k * (tr.loop.phase || 0), ...tr.loop });
          if (tr.format) it.fmt = fmtOf(tr.format);
        });
      }
      for (const it of items.values()) {
        if (it.segs.draw) { it.len = it.e.getTotalLength(); it.e.style.strokeDasharray = `${it.len} ${it.len}`; }
        if (it.segs.count && !it.fmt) it.fmt = fmtOf();
      }
      lay.update = t => {
        for (const it of items.values()) {
          const v = {};
          for (const [p, segs] of Object.entries(it.segs)) {
            let val = it.base[p];
            for (const s of segs) { if (t < s.t) break; val = mixValue(p, s.from, s.to, ease(s.ease)(clamp((t - s.t) / Math.max(1e-3, s.dur)))); }
            v[p] = val;
          }
          for (const lp of it.loops) {
            if (t < lp.t0 || t >= lp.t1) continue;
            const u = (t - lp.t0) / lp.period + lp.phase, w = Math.sin(u * Math.PI * 2);
            if (lp.rot !== undefined) v.rot = (v.rot !== undefined ? v.rot : 0) + lp.rot * u;
            if (lp.scale !== undefined) v.scale = (v.scale !== undefined ? v.scale : 1) * (1 + lp.scale * w);
            if (lp.tx !== undefined) v.tx = (v.tx || 0) + lp.tx * w;
            if (lp.ty !== undefined) v.ty = (v.ty || 0) + lp.ty * w;
            if (lp.opacity !== undefined) v.opacity = (v.opacity !== undefined ? v.opacity : 1) * (1 - lp.opacity * (.5 + .5 * w));
            if (lp.dash !== undefined) it.e.style.strokeDashoffset = px(-lp.dash * u);
          }
          const e = it.e;
          if (['tx', 'ty', 'rot', 'scale', 'sx', 'sy'].some(p => v[p] !== undefined)) {
            const sc = v.scale !== undefined ? v.scale : 1;
            e.style.transform = `translate(${px(v.tx || 0)}, ${px(v.ty || 0)}) rotate(${(v.rot || 0).toFixed(3)}deg) scale(${(sc * (v.sx !== undefined ? v.sx : 1)).toFixed(4)}, ${(sc * (v.sy !== undefined ? v.sy : 1)).toFixed(4)})`;
          }
          for (const [p, val] of Object.entries(v)) {
            if (p in XF_PROPS) continue;
            if (p === 'draw') { e.style.strokeDashoffset = px(it.len * (1 - clamp(val))); e.style.visibility = val <= .001 ? 'hidden' : ''; }
            else if (p === 'count') e.textContent = it.fmt(val);
            else if (p === 'text') e.textContent = val;
            else if (p === 'opacity') e.style.opacity = clamp(val);
            else if (COLOR_PROPS.has(p)) e.style.setProperty(p, val);
            else e.setAttribute(p, typeof val === 'number' ? +val.toFixed(3) : val);
          }
        }
      };
    },
  };
  // free code: the file defines frame(t, root, api) and optionally build(root, api); t = seconds since the layer starts
  const NO_RANDOM = Object.assign(Object.create(Math), { random() { throw new Error('Math.random is not frame-exact: use api.rng(seed)'); } });
  const NO_CLOCK = function () { throw new Error('Date is not frame-exact: use t'); };
  COMP.script = {
    in: 'fade',
    build(lay, L, el, ctx) {
      const W = (L.w || .8) * S.W, H = (L.h || .4) * S.H;
      const root = document.createElement('div'); root.className = 'art';
      Object.assign(root.style, { position: 'relative', width: px(W), height: px(H) });
      el.appendChild(root);
      lay.box = root; lay.solid = !!L.solid;
      let mod = null;
      try {
        mod = new Function('api', 'Math', 'Date', 'setTimeout', 'setInterval', 'requestAnimationFrame', 'performance', '"use strict";\n' + sourceOf(lay, L, 'code') +
          '\n;return { build: typeof build === "function" ? build : null, frame: typeof frame === "function" ? frame : null };')(null, NO_RANDOM, NO_CLOCK);
      } catch (e) { ERR.push(`${lay.id}: script does not compile: ${e.message}`); return; }
      if (!mod.frame) { ERR.push(`${lay.id}: script defines no frame(t, root, api)`); return; }
      const at = {};
      for (const [k, a] of Object.entries(L.marks || {})) { const v = T(a, ctx, `${lay.id}.marks.${k}`); at[k] = v === null ? 0 : v - lay.t0; }
      const api = {
        W, H, theme: S.theme, params: L.params || {}, at, fps: S.fps, dur: lay.t1 - lay.t0,
        color: c => colorOf(c) || c, font: f => fontOf(f), ease: n => ease(n), clamp, lerp, esc, themed,
        rng: seed => rng(hash(lay.id + ':' + seed)),
        // eased progress 0..1 of a move that starts at `start` (seconds or a mark name) and lasts `dur`
        p: (t, start, dur = .6, e = 'inOutCubic') => ease(e)(clamp((t - (typeof start === 'string' ? at[start] : start)) / Math.max(1e-3, dur))),
        cue: (kind, t, dur) => lay.cue(kind, lay.t0 + t, dur),
      };
      lay.api = api;
      try { if (mod.build) mod.build(root, api); } catch (e) { ERR.push(`${lay.id}: build() failed: ${e.message}`); return; }
      // run a few frames now so an exception is an ERROR in --check, not a blank layer in the render
      for (const q of [0, .5, 1]) {
        try { mod.frame(q * Math.max(0, lay.t1 - lay.t0 - 1e-3), root, api); } catch (e) { ERR.push(`${lay.id}: frame() failed at ${(q * (lay.t1 - lay.t0)).toFixed(2)} s: ${e.message}`); return; }
      }
      lay.update = t => { try { mod.frame(t - lay.t0, root, api); } catch (e) { /* reported by the build check */ } };
    },
  };
  COMP.brackets = {
    in: 'draw',
    build(lay, L, el) {
      // full-frame layer; corners around box [x0,y0,x1,y1]
      lay.fullframe = true;
      const [x0, y0, x1, y1] = L.box || [.1, .4, .9, .6];
      const c = colorOf(L.color || 'accent'), th = L.thick || 7, len = (L.len || .055) * S.W;
      const mk = (x, y, bx, by) => {
        const d = document.createElement('div');
        Object.assign(d.style, { position: 'absolute', width: px(len), height: px(len),
          [by]: '0', [bx]: '0', borderColor: c, borderStyle: 'solid', borderWidth: 0,
          filter: `drop-shadow(0 0 8px ${c}88)` });
        d.style[`border${by === 'top' ? 'Top' : 'Bottom'}Width`] = px(th);
        d.style[`border${bx === 'left' ? 'Left' : 'Right'}Width`] = px(th);
        return d;
      };
      const frame = document.createElement('div');
      Object.assign(frame.style, { position: 'absolute', left: px(x0 * S.W), top: px(y0 * S.H), width: px((x1 - x0) * S.W), height: px((y1 - y0) * S.H) });
      const cs = [mk(0, 0, 'left', 'top'), mk(1, 0, 'right', 'top'), mk(0, 1, 'left', 'bottom'), mk(1, 1, 'right', 'bottom')];
      cs.forEach(d => frame.appendChild(d));
      el.appendChild(frame);
      lay.box = frame;
      lay.cue('lock', lay.t0 + .28);
      lay.update = (t) => {
        const p = EASE.outBack(clamp((t - lay.t0) / .45));
        const breathe = L.pulse === false ? 0 : Math.sin((t - lay.t0) * Math.PI * 2 / 1.4) * 5;
        const off = (1 - p) * 60 + breathe;
        cs[0].style.transform = `translate(${px(-off)},${px(-off)})`; cs[1].style.transform = `translate(${px(off)},${px(-off)})`;
        cs[2].style.transform = `translate(${px(-off)},${px(off)})`; cs[3].style.transform = `translate(${px(off)},${px(off)})`;
        frame.style.opacity = clamp((t - lay.t0) / .15);
      };
    },
  };
  COMP.line = {
    in: 'draw',
    build(lay, L, el) {
      lay.fullframe = true;
      const [ax, ay] = L.from || [.2, .5], [bx, by] = L.to || [.8, .5];
      const c = colorOf(L.color || 'accent'), w = L.width || 8;
      const x1 = ax * S.W, y1 = ay * S.H, x2 = bx * S.W, y2 = by * S.H, len = Math.hypot(x2 - x1, y2 - y1);
      const ang = Math.atan2(y2 - y1, x2 - x1), hl = w * 3.2;
      const head = L.arrow === false ? '' : `<path d="M${x2} ${y2} L${x2 - hl * Math.cos(ang - .5)} ${y2 - hl * Math.sin(ang - .5)} M${x2} ${y2} L${x2 - hl * Math.cos(ang + .5)} ${y2 - hl * Math.sin(ang + .5)}" stroke="${c}" stroke-width="${w}" stroke-linecap="round" fill="none" class="hd"/>`;
      el.innerHTML = `<svg width="${S.W}" height="${S.H}" style="position:absolute;left:0;top:0;overflow:visible"><path d="M${x1} ${y1} L${x2} ${y2}" stroke="${c}" stroke-width="${w}" stroke-linecap="round" stroke-dasharray="${len}" class="ln"/>${head}</svg>`;
      const ln = el.querySelector('.ln'), hd = el.querySelector('.hd');
      lay.update = (t) => {
        const p = EASE.inOutCubic(clamp((t - lay.t0) / (L.draw_dur || .5)));
        ln.setAttribute('stroke-dashoffset', String(len * (1 - p)));
        if (hd) hd.style.opacity = p > .95 ? 1 : 0;
      };
    },
  };
  COMP.bars = {
    in: 'fade',
    build(lay, L, el) {
      const W = (L.w || .8) * S.W, u = W / 860, items = L.items || [];
      const max = L.max || Math.max(...items.map(i => i.value), 1);
      const d = document.createElement('div'); d.style.width = px(W);
      d.innerHTML = items.map((it, i) => `<div style="margin:${px(18 * u)} 0">` +
        `<div style="display:flex;justify-content:space-between;font:700 ${px(34 * u)} '${fontOf('body')}';color:#fff;text-transform:uppercase;text-shadow:${S.theme.shadow}"><span>${esc(it.label)}</span><span class="v" data-i="${i}"></span></div>` +
        `<div style="height:${px(30 * u)};background:rgba(255,255,255,.12);border-radius:${px(15 * u)};overflow:hidden;margin-top:${px(8 * u)}"><div class="b" data-i="${i}" style="height:100%;width:0;background:${colorOf(it.color || 'accent')};border-radius:${px(15 * u)}"></div></div></div>`).join('');
      el.appendChild(d);
      lay.textual = true; lay.text = items.map(i => i.label).join(' '); lay.box = d; lay.size = 34 * u; lay.solid = true;
      const bars = [...d.querySelectorAll('.b')], vals = [...d.querySelectorAll('.v')], f = L.format || {};
      lay.cue('count', lay.t0 + .1, .9);
      lay.update = (t) => items.forEach((it, i) => {
        const p = EASE.outCubic(clamp((t - lay.t0 - .1 - i * .15) / .9));
        bars[i].style.width = `${(100 * p * it.value / max).toFixed(2)}%`;
        vals[i].textContent = (f.prefix || '') + (it.value * p).toFixed(f.dec || 0).replace(/\B(?=(\d{3})+(?!\d))/g, f.sep || '.') + (f.suffix || '');
      });
    },
  };
  COMP.form = {
    in: 'build',
    build(lay, L, el, ctx) {
      const W = (L.w || .8) * S.W, u = W / 860, fields = L.fields || [];
      const d = document.createElement('div');
      Object.assign(d.style, { width: px(W), background: `color-mix(in srgb, ${S.theme.panel} 94%, transparent)`, border: `${px(2 * u)} solid rgba(255,255,255,.12)`,
        borderRadius: px(26 * u), padding: px(34 * u), boxShadow: `0 ${px(24 * u)} ${px(70 * u)} rgba(0,0,0,.55)`, fontFamily: `"${fontOf('ui')}"` });
      d.innerHTML = (L.title ? `<div style="font:400 ${px(46 * u)} '${fontOf('display')}';color:#fff;text-transform:uppercase;margin-bottom:${px(18 * u)}">${esc(L.title)}</div>` : '') +
        fields.map((f, i) => `<div style="margin-top:${px(18 * u)}"><div style="font:700 ${px(26 * u)} '${fontOf('ui')}';color:${S.theme.muted};letter-spacing:.06em;text-transform:uppercase">${esc(f.label)}</div>` +
          `<div class="fv" data-i="${i}" style="margin-top:${px(8 * u)};height:${px(70 * u)};display:flex;align-items:center;padding:0 ${px(22 * u)};background:rgba(255,255,255,.06);border:${px(2 * u)} solid rgba(255,255,255,.14);border-radius:${px(14 * u)};font:600 ${px(36 * u)} '${fontOf('ui')}';color:#fff;white-space:nowrap;overflow:hidden"></div></div>`).join('') +
        (L.button ? `<div class="btn" style="margin-top:${px(28 * u)};height:${px(84 * u)};border-radius:${px(16 * u)};background:${colorOf('accent')};color:#111;display:flex;align-items:center;justify-content:center;font:400 ${px(40 * u)} '${fontOf('display')}';text-transform:uppercase;letter-spacing:.02em">${esc(L.button)}</div>` : '');
      el.appendChild(d);
      lay.textual = true; lay.text = [L.title, ...fields.map(f => f.label)].filter(Boolean).join(' '); lay.box = d; lay.size = 26 * u; lay.solid = true;
      const fv = [...d.querySelectorAll('.fv')], btn = d.querySelector('.btn'), cps = L.cps || 18;
      let cur = lay.t0 + .5;
      const ft = fields.map((f, i) => {
        const t0 = f.at !== undefined ? T(f.at, ctx, `${lay.id}.fields[${i}]`) : cur;
        const dur = String(f.value || '').length / cps;
        cur = (t0 || cur) + dur + .35;
        lay.cue('type', t0, dur);
        return [t0 || cur, dur];
      });
      const press = L.press_at !== undefined ? T(L.press_at, ctx, `${lay.id}.press_at`) : cur;
      if (btn) lay.cue('click', press);
      lay.update = (t) => {
        fields.forEach((f, i) => {
          const [t0, dur] = ft[i], v = String(f.value || '');
          const n = clamp(Math.floor((t - t0) * cps), 0, v.length);
          const active = t >= t0 && t < t0 + dur + .5;
          fv[i].innerHTML = esc(v.slice(0, n)) + (active && Math.floor((t - t0) / .4) % 2 === 0 ? `<span class="caret" style="background:${colorOf('accent')}"></span>` : '');
          fv[i].style.borderColor = active ? colorOf('accent') : 'rgba(255,255,255,.14)';
        });
        if (btn) { const q = clamp((t - press) / .25); btn.style.transform = `scale(${q > 0 && q < 1 ? 1 - .06 * Math.sin(q * Math.PI) : 1})`; }
      };
    },
  };
  COMP.comment = {
    in: 'rise',
    build(lay, L, el) {
      const W = (L.w || .82) * S.W, u = W / 860;
      const d = document.createElement('div');
      const dark = L.theme === 'dark';
      Object.assign(d.style, { width: px(W), display: 'flex', gap: px(22 * u), alignItems: 'flex-start',
        background: dark ? `color-mix(in srgb, ${S.theme.panel} 94%, transparent)` : 'rgba(255,255,255,.96)', color: dark ? '#fff' : '#111',
        border: dark ? `${px(2 * u)} solid rgba(255,255,255,.12)` : 'none',
        borderRadius: px(26 * u), padding: px(26 * u), boxShadow: `0 ${px(20 * u)} ${px(60 * u)} rgba(0,0,0,.5)`, fontFamily: `"${fontOf('ui')}"` });
      d.innerHTML = `<div style="flex:none;width:${px(76 * u)};height:${px(76 * u)};border-radius:50%;background:${colorOf(L.avatar || 'accent')};display:flex;align-items:center;justify-content:center;font:800 ${px(32 * u)} '${fontOf('ui')}'">${esc((L.name || '?')[0].toUpperCase())}</div>` +
        `<div style="flex:1"><div style="font:700 ${px((L.name_size || 26) * u)} '${fontOf('ui')}';opacity:.7">${esc(L.name || '')}</div><div class="ct" style="font:600 ${px((L.text_size || 34) * u)}/1.25 '${fontOf('ui')}';margin-top:${px(6 * u)}"></div></div>`;
      el.appendChild(d);
      const ct = d.querySelector('.ct'), txt = String(L.text || ''), cps = L.cps || 30;
      const delay = L.delay !== undefined ? L.delay : .3, caret = L.caret !== false;
      lay.textual = true; lay.text = `${L.name || ''} ${txt}`; lay.box = d; lay.size = (L.name_size || 26) * u; lay.solid = true;
      if (L.sfx !== false) lay.cue('type', lay.t0 + delay, Math.min(txt.length / cps, 2.5));
      lay.update = (t) => {
        const n = clamp(Math.floor((t - lay.t0 - delay) * cps), 0, txt.length);
        const on = caret && n < txt.length && Math.floor((t - lay.t0) / .4) % 2 === 0;
        ct.innerHTML = esc(txt.slice(0, n)) + (on ? `<span class="caret" style="background:${colorOf('accent')}"></span>` : '');
        ct.style.minHeight = px((L.text_size || 34) * 1.25 * u);
      };
    },
  };
  COMP.scrim = {
    in: 'fade',
    build(lay, L, el) {
      lay.fullframe = true;
      const k = L.strength !== undefined ? L.strength : .75, where = L.where || 'both';
      const g = where === 'top' ? `linear-gradient(180deg, rgba(0,0,0,${k}) 0%, rgba(0,0,0,0) 45%)`
        : where === 'bottom' ? `linear-gradient(0deg, rgba(0,0,0,${k}) 0%, rgba(0,0,0,0) 50%)`
          : where === 'full' ? `rgba(0,0,0,${k})`
            : `linear-gradient(180deg, rgba(0,0,0,${k}) 0%, rgba(0,0,0,${k * .2}) 38%, rgba(0,0,0,${k * .2}) 55%, rgba(0,0,0,${k}) 100%)`;
      Object.assign(el.style, { width: px(S.W), height: px(S.H), background: g });
    },
  };
  COMP.group = { in: 'none', build(lay) { lay.fullframe = true; } };

  // ---------- backgrounds ----------
  function buildBg(sc, B, host) {
    if (!B || B.type === 'none' || B.type === 'video') return null;
    const el = document.createElement('div'); el.className = 'bg';
    host.appendChild(el);
    const th = S.theme, r = rng(hash(sc.id + (B.seed || '')));
    const upd = [];
    const c0 = colorOf(B.color) || th.ink;
    if (B.type === 'solid') el.style.background = c0;
    else if (B.type === 'gradient') el.style.background = `linear-gradient(${B.angle || 180}deg, ${(B.colors || ['#15161C', '#07080B']).map(colorOf).join(',')})`;
    else if (B.type === 'spot') el.style.background = `radial-gradient(circle at ${(B.at || [.5, .38]).map(v => v * 100 + '%').join(' ')}, ${colorOf(B.light) || th.spot} 0%, ${c0} 68%)`;
    else if (B.type === 'grid') {
      el.style.background = c0;
      const g = document.createElement('div');
      Object.assign(g.style, { position: 'absolute', inset: '-200px', backgroundImage: `linear-gradient(${th.line} 2px, transparent 2px), linear-gradient(90deg, ${th.line} 2px, transparent 2px)`, backgroundSize: '90px 90px' });
      el.appendChild(g);
      upd.push(t => { g.style.transform = `translate(${px(-(t * 14) % 90)}, ${px(-(t * 22) % 90)})`; });
    } else if (B.type === 'night_city' || B.type === 'bokeh') {
      el.style.background = `linear-gradient(180deg, #06070A 0%, ${c0} 45%, #101118 100%)`;
      const n = B.lights || 30, dots = [];
      for (let i = 0; i < n; i++) {
        const d = document.createElement('div'), s = 30 + r() * 120;
        const col = ['255,196,110', '255,232,190', '255,170,90', '200,215,255', '255,120,80'][Math.floor(r() * 5)];
        Object.assign(d.style, { position: 'absolute', width: px(s), height: px(s), borderRadius: '50%',
          background: `radial-gradient(circle, rgba(${col},${(.18 + r() * .35).toFixed(2)}) 0%, rgba(${col},0) 70%)`, filter: `blur(${(2 + r() * 8).toFixed(1)}px)` });
        dots.push({ d, x: r() * 1.2 - .1, y: B.type === 'night_city' ? .18 + r() * .5 : r(), v: (r() - .5) * .012, s });
        el.appendChild(d);
      }
      upd.push(t => dots.forEach(o => {
        const x = ((o.x + o.v * t) % 1.2 + 1.2) % 1.2 - .1;
        o.d.style.transform = `translate(${px(x * S.W - o.s / 2)}, ${px(o.y * S.H - o.s / 2)})`;
      }));
      if (B.type === 'night_city') {
        const sk = document.createElement('div');
        let svg = `<svg viewBox="0 0 1080 700" width="${S.W}" height="${S.W * 700 / 1080}" style="display:block">`;
        let x = -10;
        while (x < 1090) {
          const w = 50 + r() * 110, h = 140 + r() * 420;
          svg += `<rect x="${x.toFixed(0)}" y="${(700 - h).toFixed(0)}" width="${w.toFixed(0)}" height="${h.toFixed(0)}" fill="#0C0D12"/>`;
          for (let wy = 700 - h + 18; wy < 690; wy += 26) for (let wx = x + 10; wx < x + w - 12; wx += 22)
            if (r() < .16) svg += `<rect x="${wx.toFixed(0)}" y="${wy.toFixed(0)}" width="9" height="12" fill="rgba(255,205,120,${(.25 + r() * .5).toFixed(2)})"/>`;
          x += w + 4;
        }
        sk.innerHTML = svg + '</svg>';
        Object.assign(sk.style, { position: 'absolute', left: 0, bottom: px(S.H * (B.horizon || .30)), width: px(S.W), opacity: B.skyline_opacity || .9, filter: 'blur(1.5px)' });
        el.appendChild(sk);
        const ground = document.createElement('div');
        Object.assign(ground.style, { position: 'absolute', left: 0, right: 0, bottom: 0, height: px(S.H * (B.horizon || .30) + 2), background: 'linear-gradient(180deg,#0B0C11,#050608)' });
        el.appendChild(ground);
      }
    } else if (B.type === 'image') {
      const img = document.createElement('img');
      img.src = S.assets[B.src] || B.src;
      if (!S.assets[B.src]) ERR.push(`scene ${sc.id}: background image «${B.src}» was not loaded`);
      Object.assign(img.style, { position: 'absolute', inset: 0, width: '100%', height: '100%', objectFit: 'cover' });
      el.appendChild(img);
      const [z0, z1] = B.kenburns || [1, 1.08];
      upd.push(t => { img.style.transform = `scale(${lerp(z0, z1, clamp((t - sc.t0) / Math.max(.01, sc.t1 - sc.t0))).toFixed(5)})`; });
      if (B.dim) { const dm = document.createElement('div'); Object.assign(dm.style, { position: 'absolute', inset: 0, background: `rgba(0,0,0,${B.dim})` }); el.appendChild(dm); }
    } else ERR.push(`scene ${sc.id}: unknown background «${B.type}» (solid, gradient, spot, grid, night_city, bokeh, image, none)`);
    if (B.vignette !== 0) {
      const v = document.createElement('div');
      Object.assign(v.style, { position: 'absolute', inset: 0, background: `radial-gradient(ellipse at 50% 45%, rgba(0,0,0,0) 45%, rgba(0,0,0,${B.vignette || .55}) 100%)` });
      el.appendChild(v);
    }
    if (B.grain) {
      const cv = document.createElement('canvas'); cv.width = 270; cv.height = 480;
      Object.assign(cv.style, { position: 'absolute', inset: 0, width: '100%', height: '100%', opacity: B.grain, mixBlendMode: 'overlay', imageRendering: 'pixelated' });
      el.appendChild(cv);
      const cx = cv.getContext('2d'), im = cx.createImageData(270, 480);
      upd.push(t => {
        const g = rng(Math.floor(t * S.fps) + 7);
        for (let i = 0; i < im.data.length; i += 4) { const v = g() * 255; im.data[i] = im.data[i + 1] = im.data[i + 2] = v; im.data[i + 3] = 255; }
        cx.putImageData(im, 0, 0);
      });
    }
    return { el, update: t => upd.forEach(f => f(t)) };
  }

  // ---------- layers ----------
  let autoId = 0;
  function buildLayer(L, host, ctx, sc, parent) {
    const type = L.type || 'text', comp = COMP[type];
    const id = L.id || `${sc ? sc.id : 'G'}.${type}${++autoId}`;
    if (!comp) { ERR.push(`${id}: unknown layer type «${type}» (${Object.keys(COMP).join(', ')})`); return null; }
    const el = document.createElement('div'); el.className = 'L L-' + type; el.dataset.id = id;
    host.appendChild(el);
    const lay = { id, type, spec: L, el, sc, parent, cues: [], kids: [] };
    lay.cue = (kind, t, dur) => { if (t !== null && t !== undefined && !isNaN(t)) lay.cues.push({ kind, t, dur: dur || 0, id }); };
    lay.t0 = T(L.at, ctx, id); if (lay.t0 === null) lay.t0 = parent ? parent.t0 : ctx.start;
    lay.t1 = T(L.until, ctx, id); if (lay.t1 === null) lay.t1 = parent ? parent.t1 : ctx.end;
    if (L.hold !== undefined) lay.t1 = Math.min(lay.t1, lay.t0 + L.hold);
    if (lay.t1 <= lay.t0) WARN.push(`${id}: ends before it starts (${lay.t0.toFixed(2)}-${lay.t1.toFixed(2)} s)`);
    if (sc && (lay.t0 < sc.t0 - 1e-3 || lay.t0 >= sc.t1)) WARN.push(`${id}: starts at ${lay.t0.toFixed(2)} s, outside its scene ${sc.id} (${sc.t0.toFixed(2)}-${sc.t1.toFixed(2)} s): its entrance is never seen`);
    lay.inP = preset(L.in, IN, comp.in);
    lay.outP = preset(L.out, OUT, 'none');
    S.byId[id] = lay;
    S.layers.push(lay);
    comp.build(lay, L, el, ctx);
    if (lay.fullframe) Object.assign(el.style, { left: 0, top: 0, width: px(S.W), height: px(S.H) });
    const A = { center: [-50, -50], left: [0, -50], right: [-100, -50], top: [-50, 0], bottom: [-50, -100], 'top-left': [0, 0], 'top-right': [-100, 0], 'bottom-left': [0, -100], 'bottom-right': [-100, -100] };
    lay.anchor = A[L.anchor || 'center'] || A.center;
    // keyframes (sequential): from = state after the previous key
    const base = { x: L.x !== undefined ? L.x : .5, y: L.y !== undefined ? L.y : .5, dx: 0, dy: 0, scale: L.scale !== undefined ? L.scale : 1, rot: L.rot !== undefined ? L.rot : (lay.baseRot || 0), opacity: L.opacity !== undefined ? L.opacity : 1, blur: 0 };
    lay.base = base;
    let cur = { ...base };
    lay.keys = (L.keys || []).map((k, i) => {
      const t = T(k.at, ctx, `${id}.keys[${i}]`);
      const to = {}; for (const p of Object.keys(base)) if (k[p] !== undefined) to[p] = k[p];
      const key = { t: t === null ? lay.t0 : t, dur: k.dur !== undefined ? k.dur : .6, ease: k.ease || 'inOutCubic', from: { ...cur }, to };
      cur = { ...cur, ...to };
      if (k.sfx !== false && (to.scale !== undefined || to.x !== undefined || to.y !== undefined || to.dx !== undefined || to.dy !== undefined)) lay.cue(k.sfx || 'whoosh', key.t, key.dur);
      return key;
    });
    lay.punch = (L.punch || []).map((a, i) => T(a, ctx, `${id}.punch[${i}]`)).filter(v => v !== null);
    lay.punch.forEach(t => lay.cue('pop', t));
    // sound cues from the entrance
    const big = (lay.size || 0) >= 80 || ['stamp', 'card', 'pill', 'form', 'icon', 'image', 'badge', 'svg', 'script'].includes(type);
    if (L.sfx !== false) {
      if (L.sfx) lay.cue(L.sfx, lay.t0);
      else if (lay.inP.impact) lay.cue('impact', lay.t0 + lay.inP.dur * lay.inP.impact);
      else if (['slide_left', 'slide_right', 'slide_up', 'zoom', 'wipe', 'wipe_up', 'build'].includes(lay.inP.type) && big) lay.cue('whoosh', lay.t0, lay.inP.dur);
      else if (['pop', 'words', 'rise', 'drop', 'zoom_out', 'blur'].includes(lay.inP.type) && big) lay.cue('pop', lay.t0);
    }
    if (lay.inP.impact && L.shake !== false && sc) sc.shakes.push({ t: lay.t0 + lay.inP.dur * lay.inP.impact, amp: L.shake_amp || 16, dur: .32 });
    if (type === 'group') (L.children || []).forEach(ch => { const k = buildLayer(ch, el, ctx, sc, lay); if (k) lay.kids.push(k); });
    return lay;
  }

  function layerState(lay, t) {
    const L = lay.spec, st = { ...lay.base };
    for (const k of lay.keys) {
      if (t < k.t) break;
      const p = ease(k.ease)(clamp((t - k.t) / Math.max(1e-3, k.dur)));
      for (const pr of Object.keys(k.to)) st[pr] = lerp(k.from[pr], k.to[pr], p);
    }
    const ip = lay.inP;
    if (ip.dur > 0 && t < lay.t0 + ip.dur) ip.f(ease(ip.ease)(clamp((t - lay.t0) / ip.dur)), st, lay);
    const op = lay.outP;
    if (op.dur > 0 && t > lay.t1 - op.dur) op.f(ease(op.ease)(clamp((t - (lay.t1 - op.dur)) / op.dur)), st, lay);
    const lp = L.loop, tl = t - lay.t0;
    if (lp === 'pulse') st.scale *= 1 + .025 * Math.sin(tl * Math.PI * 2 / 1.6);
    else if (lp === 'float') st.dy += .004 * Math.sin(tl * Math.PI * 2 / 2.4);
    else if (lp === 'drift') st.scale *= 1 + .03 * clamp(tl / Math.max(.1, lay.t1 - lay.t0));
    for (const pt of lay.punch) { const q = (t - pt) / .24; if (q >= 0 && q < 1) st.scale *= 1 + .09 * Math.sin(q * Math.PI); }
    return st;
  }
  function applyLayer(lay, t) {
    const el = lay.el;
    if (t < lay.t0 || t >= lay.t1) { if (el.style.display !== 'none') el.style.display = 'none'; lay.vis = 0; return; }
    el.style.display = '';
    const st = layerState(lay, t);
    if (lay.type === 'group') {
      const o = lay.spec.origin || [.5, .5];
      el.style.transformOrigin = `${px(o[0] * S.W)} ${px(o[1] * S.H)}`;
      el.style.transform = `translate(${px(st.dx * S.W)}, ${px(st.dy * S.H)}) rotate(${st.rot}deg) scale(${st.scale})`;
    } else if (lay.fullframe) {
      el.style.transform = `translate(${px(st.dx * S.W)}, ${px(st.dy * S.H)}) scale(${st.scale})`;
    } else {
      el.style.left = px(st.x * S.W); el.style.top = px(st.y * S.H);
      el.style.transform = `translate(${lay.anchor[0]}%, ${lay.anchor[1]}%) translate(${px(st.dx * S.W)}, ${px(st.dy * S.H)}) rotate(${st.rot}deg) scale(${st.scale})`;
    }
    el.style.opacity = clamp(st.opacity);
    el.style.filter = st.blur > .2 ? `blur(${st.blur.toFixed(1)}px)` : '';
    el.style.clipPath = st.clip || '';
    lay.vis = clamp(st.opacity) * (lay.parent ? lay.parent.vis : 1);
    if (lay.update) lay.update(t, st);
  }

  // ---------- captions (word by word, from the voice timings) ----------
  function buildCaptions() {
    const C = S.spec.captions;
    if (!C || C.enabled === false) return;
    const st = { font: 'caption', size: 64, weight: 700, upper: true, tracking: .03, lh: 1.12, color: 'text', current: 'accent', ...C.style };
    const fam = fontOf(st.font), maxW = (C.w || .78) * S.W, maxLines = C.max_lines || 2;
    const cv = document.createElement('canvas').getContext('2d');
    cv.font = `${st.weight} ${st.size}px "${fam}"`;
    const meas = s => cv.measureText(s).width * (1 + st.tracking * .9);
    const words = S.words.map(w => ({ ...w, txt: st.upper ? w.w.toUpperCase() : w.w, t0: w.f0 / S.fps, t1: w.f1 / S.fps }));
    const kw = new Set((C.keywords || []).map(norm));
    const groups = []; let g = null;
    const flush = () => { if (g && g.words.length) groups.push(g); g = null; };
    words.forEach((w, i) => {
      const prev = words[i - 1];
      if (g && (prev.piece !== w.piece || /[.!?…]$/.test(prev.w) || (C.max_words && g.words.length >= C.max_words))) flush();
      if (!g) g = { words: [], lines: [[]] };
      const line = g.lines[g.lines.length - 1];
      const test = [...line.map(x => x.txt), w.txt].join(' ');
      if (line.length && meas(test) > maxW) {
        if (g.lines.length >= maxLines) { flush(); g = { words: [], lines: [[]] }; }
        else g.lines.push([]);
      }
      g.lines[g.lines.length - 1].push(w); g.words.push(w);
    });
    flush();
    const lead = C.lead !== undefined ? C.lead : .04, hold = C.hold !== undefined ? C.hold : .35;
    groups.forEach((g, i) => {
      g.t0 = g.words[0].t0 - lead;
      g.t1 = g.words[g.words.length - 1].t1 + hold;
      if (groups[i + 1]) g.t1 = Math.min(g.t1, groups[i + 1].words[0].t0 - lead);
      const d = document.createElement('div'); d.className = 'cap';
      Object.assign(d.style, { position: 'absolute', left: px((C.x || .5) * S.W), width: px(maxW + 40), marginLeft: px(-(maxW + 40) / 2), textAlign: 'center' });
      const box = document.createElement('div'); box.style.display = 'inline-block';
      styleText(box, { ...st, color: st.color, shadow: st.shadow !== undefined ? st.shadow : '0 4px 0 rgba(0,0,0,.55), 0 0 18px rgba(0,0,0,.65)', stroke: st.stroke });
      box.innerHTML = g.lines.filter(l => l.length).map(l => '<div class="ln">' + l.map(w => `<span class="w">${esc(w.txt)}</span>`).join(' ') + '</div>').join('');
      d.appendChild(box);
      S.capHost.appendChild(d);
      g.el = d; g.box = box; g.spans = [...box.querySelectorAll('.w')];
      g.text = g.words.map(w => w.txt).join(' ');
      g.kw = g.words.map(w => kw.has(norm(w.w)));
    });
    S.caps = { C, st, groups, yDefault: C.y !== undefined ? C.y : .70 };
  }
  function sceneAt(t) { return S.scenes.find(s => t >= s.t0 && t < s.t1); }
  function applyCaptions(t) {
    if (!S.caps) return;
    const { C, st, groups } = S.caps;
    const sc = sceneAt(t);
    const off = sc && sc.spec.captions === false;
    const mode = C.mode || 'accumulate';
    for (const g of groups) {
      const on = !off && t >= g.t0 && t < g.t1;
      g.el.style.display = on ? '' : 'none';
      g.vis = on ? 1 : 0;
      if (!on) continue;
      const y = (sc && sc.spec.captions_y !== undefined) ? sc.spec.captions_y : (g.y !== undefined ? g.y : S.caps.yDefault);
      g.el.style.top = px(y * S.H); g.el.style.transform = 'translateY(-50%)';
      let curI = -1;
      g.words.forEach((w, i) => { if (t >= w.t0 - .02) curI = i; });
      g.spans.forEach((sp, i) => {
        const w = g.words[i];
        const said = t >= w.t0 - .02;
        const p = clamp((t - (w.t0 - .02)) / .14);
        sp.style.display = 'inline-block';
        if (mode === 'accumulate') {
          sp.style.opacity = said ? 1 : 0;
          sp.style.transform = said && C.pop !== false ? `scale(${lerp(.72, 1, EASE.outBack(p)).toFixed(4)})` : '';
        } else sp.style.opacity = 1;
        const isCur = i === curI && (C.current !== false);
        sp.style.color = isCur ? colorOf(st.current) : (g.kw[i] && said ? colorOf(C.keyword_color || 'accent') : colorOf(st.color));
      });
    }
  }
  function placeCaptions() {
    if (!S.caps) return;
    const C = S.caps.C;
    if (C.avoid === false) return;
    const opts = C.y_options || [S.caps.yDefault, .76, .62, .30, .22];
    for (const g of S.caps.groups) {  // measure every group once, visible, with all words shown
      g.el.style.display = ''; g.el.style.top = '0px';
      const r = g.box.getBoundingClientRect(); g.wh = [r.width / S.VW, r.height / S.VH];
      g.el.style.display = 'none';
    }
    for (const g of S.caps.groups) {
      const sc = sceneAt(g.t0 + .01);
      if (sc && (sc.spec.captions === false || sc.spec.captions_y !== undefined)) continue;
      const ts = [g.t0 + .02, (g.t0 + g.t1) / 2, g.t1 - .03];
      const obstacles = [];
      for (const t of ts) { render(t, true); obstacles.push(...collect().filter(b => b.kind !== 'caption' && b.vis > .3)); }
      for (const fr of S.faces) if (fr.t >= g.t0 - .1 && fr.t <= g.t1 + .1) for (const b of fr.faces) obstacles.push({ x0: b[0], y0: b[1], x1: b[2], y1: b[3] });
      const hw = g.wh[0] / 2, hh = g.wh[1] / 2;
      const cx = C.x || .5;
      const fits = y => {
        const b = { x0: cx - hw, y0: y - hh, x1: cx + hw, y1: y + hh };
        if (b.y0 < SAFE.y0 || b.y1 > SAFE.y1) return false;
        return !obstacles.some(o => o.x0 < b.x1 + .01 && o.x1 > b.x0 - .01 && o.y0 < b.y1 + .008 && o.y1 > b.y0 - .008);
      };
      g.y = opts.find(fits);
      if (g.y === undefined) { g.y = S.caps.yDefault; g.blocked = true; }
    }
  }

  // ---------- scenes ----------
  function sceneTransform(sc, t) {
    let s = 1, dx = 0, dy = 0, blur = 0, op = 1, flash = 0;
    const cam = sc.spec.camera;
    if (cam && cam.zoom) s *= lerp(cam.zoom[0], cam.zoom[1], ease(cam.ease || 'linear')(clamp((t - sc.t0) / Math.max(.01, sc.t1 - sc.t0))));
    const en = sc.enter, ex = sc.exit;
    if (en.type !== 'cut' && t < sc.t0 + en.dur) {
      const p = EASE.outExpo(clamp((t - sc.t0) / en.dur));
      if (en.type === 'zoom') { s *= lerp(1.25, 1, p); blur += (1 - p) * 16; }
      else if (en.type === 'slide_up') { dy += (1 - p); }
      else if (en.type === 'whip_left') { dx += (1 - p); blur += (1 - p) * 24; }
      else if (en.type === 'whip_right') { dx -= (1 - p); blur += (1 - p) * 24; }
      else if (en.type === 'fade') { op *= clamp((t - sc.t0) / en.dur); }
      else if (en.type === 'flash') { flash = 1 - clamp((t - sc.t0) / en.dur); }
      else if (en.type === 'blur') { blur += (1 - p) * 22; s *= lerp(1.06, 1, p); }
    }
    if (ex.type !== 'cut' && t > sc.t1 - ex.dur) {
      const q = EASE.inExpo(clamp((t - (sc.t1 - ex.dur)) / ex.dur));
      if (ex.type === 'zoom') { s *= lerp(1, 1.3, q); blur += q * 16; }
      else if (ex.type === 'whip_left') { dx -= q; blur += q * 24; }
      else if (ex.type === 'whip_right') { dx += q; blur += q * 24; }
      else if (ex.type === 'fade') op *= 1 - clamp((t - (sc.t1 - ex.dur)) / ex.dur);
      else if (ex.type === 'blur') blur += q * 22;
    }
    for (const sh of sc.shakes) {
      const q = (t - sh.t) / sh.dur;
      if (q >= 0 && q < 1) { const a = sh.amp * (1 - q); dx += a * Math.sin(q * 47) / S.W; dy += a * Math.cos(q * 61) / S.H; }
    }
    return { s, dx, dy, blur, op, flash };
  }
  // how much of the frame the visible scenes cover at t (QC: a transition must not leave the screen empty)
  function coverage(t) {
    let best = -1;  // -1: no scene with its own background is on screen (a generated shot shows through)
    for (const sc of S.scenes) {
      if (t < sc.t0 || t >= sc.t1 || !sc.bg) continue;
      const x = sceneTransform(sc, t);
      const w = x.s, h = x.s, cx = .5 + x.dx, cy = .5 + x.dy;
      const ix = Math.max(0, Math.min(1, cx + w / 2) - Math.max(0, cx - w / 2)), iy = Math.max(0, Math.min(1, cy + h / 2) - Math.max(0, cy - h / 2));
      best = Math.max(best, ix * iy);  // geometry only: a fade from black is a choice, a picture pushed out is not
    }
    return best;
  }
  function render(t, noCaps) {
    for (const sc of S.scenes) {
      const on = t >= sc.t0 && t < sc.t1;
      sc.el.style.display = on ? '' : 'none';
      if (!on) { for (const l of sc.all) l.vis = 0; continue; }
      const x = sceneTransform(sc, t);
      sc.cam.style.transform = `translate(${px(x.dx * S.W)}, ${px(x.dy * S.H)}) scale(${x.s.toFixed(5)})`;
      sc.cam.style.filter = x.blur > .2 ? `blur(${x.blur.toFixed(1)}px)` : '';
      sc.el.style.opacity = x.op;
      sc.flash.style.opacity = x.flash;
      if (sc.bg) sc.bg.update(t);
      for (const l of sc.all) applyLayer(l, t);
    }
    for (const l of S.globals) applyLayer(l, t);
    if (!noCaps) applyCaptions(t); else if (S.caps) S.caps.groups.forEach(g => { g.el.style.display = 'none'; g.vis = 0; });
  }

  // ---------- measuring (QC) ----------
  function rectOf(el) {
    const r = el.getBoundingClientRect();
    return { x0: r.left / S.VW, y0: r.top / S.VH, x1: r.right / S.VW, y1: r.bottom / S.VH };
  }
  function collect() {
    const out = [];
    for (const l of S.layers) {
      if (!l.vis || l.vis < .02 || !l.box || l.type === 'group' || l.type === 'scrim') continue;
      const anc = l.sc ? l.sc.el.style.display !== 'none' : true;
      if (!anc) continue;
      out.push({ id: l.id, kind: l.type, text: l.text || '', textual: !!l.textual, solid: !!l.solid, vis: +(l.vis * (l.sc ? +l.sc.el.style.opacity || 1 : 1)).toFixed(3),
        overlap_ok: !!l.spec.overlap_ok, group: l.parent ? l.parent.id : null, size: l.size || 0, ...rectOf(l.box) });
    }
    if (S.caps) for (const g of S.caps.groups) if (g.vis) out.push({ id: 'captions', kind: 'caption', text: g.text, textual: true, vis: 1, size: S.caps.st.size, ...rectOf(g.box) });
    return out.map(b => ({ ...b, x0: +b.x0.toFixed(4), y0: +b.y0.toFixed(4), x1: +b.x1.toFixed(4), y1: +b.y1.toFixed(4) }));
  }

  // ---------- public API ----------
  async function setup(data) {
    ERR.length = 0; WARN.length = 0; autoId = 0;
    const spec = data.spec, tl = data.timeline;
    // layout always happens on a 1080-wide design canvas; the stage is scaled to the real frame size
    const VW = tl.width || 1080, VH = tl.height || 1920;
    S = { spec, fps: tl.fps, VW, VH, W: 1080, H: Math.round(1080 * VH / VW), words: tl.words || [], shots: tl.shots || [],
      theme: { ...THEME, ...(PRESETS[(spec.theme || {}).preset] || {}), ...(spec.theme || {}), fonts: { ...THEME.fonts, ...((spec.theme || {}).fonts || {}) } },
      assets: data.assets || {}, byId: {}, layers: [], scenes: [], globals: [], total: tl.total_frames,
      faces: (data.faces && data.faces.frames) || [] };
    if ((spec.theme || {}).preset && !PRESETS[spec.theme.preset]) ERR.push(`unknown theme preset «${spec.theme.preset}» (${Object.keys(PRESETS).join(', ')})`);
    // fonts
    for (const f of data.fonts || []) {
      try { const ff = new FontFace(f.family, `url(${f.url})`, { weight: String(f.weight || 400), style: f.style || 'normal' }); await ff.load(); document.fonts.add(ff); }
      catch (e) { ERR.push(`font ${f.family} ${f.weight}: ${e.message}`); }
    }
    await document.fonts.ready;
    const root = document.getElementById('stage');
    root.style.width = px(S.W); root.style.height = px(S.H);
    root.style.transformOrigin = '0 0'; root.style.transform = `scale(${S.VW / S.W})`;
    root.innerHTML = '';
    // scenes
    for (const [i, scs] of (spec.scenes || []).entries()) {
      const id = scs.id || `S${i + 1}`;
      const ids = scs.shots || (scs.shot ? [scs.shot] : null);
      let t0, t1;
      const ctx0 = { base: 0, start: 0, end: S.total / S.fps };
      if (ids) {
        const ss = ids.map(x => S.shots.find(s => s.id === x));
        if (ss.some(x => !x)) { ERR.push(`scene ${id}: shot(s) ${ids.join(',')} not all in the timeline`); continue; }
        t0 = ss[0].f0 / S.fps; t1 = ss[ss.length - 1].f1 / S.fps;
      } else { t0 = T(scs.from, ctx0, id); t1 = T(scs.to, ctx0, id); }
      if (t0 === null || t1 === null) { ERR.push(`scene ${id}: no time span (give shot, shots or from/to)`); continue; }
      const el = document.createElement('div'); el.className = 'scene'; el.dataset.id = id;
      const cam = document.createElement('div'); cam.className = 'cam';
      const flash = document.createElement('div'); flash.className = 'flash';
      el.appendChild(cam); el.appendChild(flash); root.appendChild(el);
      const sc = { id, spec: scs, t0, t1, el, cam, flash, shakes: [], all: [],
        enter: preset(scs.enter, { cut: { dur: 0 }, zoom: { dur: .4 }, slide_up: { dur: .45 }, whip_left: { dur: .3 }, whip_right: { dur: .3 }, fade: { dur: .3 }, flash: { dur: .18 }, blur: { dur: .35 } }, 'cut'),
        exit: preset(scs.exit, { cut: { dur: 0 }, zoom: { dur: .3 }, whip_left: { dur: .25 }, whip_right: { dur: .25 }, fade: { dur: .3 }, blur: { dur: .3 } }, 'cut') };
      S.scenes.push(sc);
      sc.bg = buildBg(sc, scs.bg, cam);
      const ctx = { base: t0, start: t0, end: t1 };
      for (const L of scs.layers || []) buildLayer(L, cam, ctx, sc, null);
      sc.all = S.layers.filter(l => l.sc === sc);
      sc.cues = [];
      if (sc.enter.type !== 'cut' && sc.enter.type !== 'fade' && scs.sfx !== false) sc.cues.push({ kind: sc.enter.type === 'flash' ? 'impact' : 'whoosh', t: t0, dur: sc.enter.dur, id });
    }
    // global layers (on top of every scene: brand bug, "illustrative case" label...)
    const gh = document.createElement('div'); gh.className = 'globals'; root.appendChild(gh);
    const gctx = { base: 0, start: 0, end: S.total / S.fps };
    for (const L of spec.global_layers || []) { const l = buildLayer(L, gh, gctx, null, null); if (l) S.globals.push(l, ...collectKids(l)); }
    S.capHost = document.createElement('div'); S.capHost.className = 'caps'; root.appendChild(S.capHost);
    buildCaptions();
    // text fit: a headline never runs wider than its box
    for (const l of S.layers) {
      if (!l.textual || l.type !== 'text' || !l.fit) continue;
      const maxW = (l.spec.w || .86) * S.W;
      let fs = parseFloat(l.box.style.fontSize), guard = 0;
      l.el.style.display = ''; l.el.style.transform = 'none';
      while (l.box.scrollWidth > maxW + 1 && guard++ < 40) { fs *= .96; l.box.style.fontSize = px(fs); }
      if (guard) { WARN.push(`${l.id}: text shrunk to ${Math.round(fs)} px to fit its width`); l.size = fs; }
    }
    // overlapping scenes
    const sorted = [...S.scenes].sort((a, b) => a.t0 - b.t0);
    for (let i = 1; i < sorted.length; i++) if (sorted[i].t0 < sorted[i - 1].t1 - 1e-6) WARN.push(`scenes ${sorted[i - 1].id} and ${sorted[i].id} overlap in time`);
    placeCaptions();
    render(0);
    return { errors: [...ERR], warnings: [...WARN], scenes: S.scenes.map(s => ({ id: s.id, t0: s.t0, t1: s.t1 })), layers: S.layers.length,
      caption_groups: S.caps ? S.caps.groups.length : 0, blocked_captions: S.caps ? S.caps.groups.filter(g => g.blocked).map(g => g.text) : [] };
  }
  function collectKids(l) { return l.kids.flatMap(k => [k, ...collectKids(k)]); }
  function info() {
    return {
      layers: S.layers.map(l => ({ id: l.id, type: l.type, scene: l.sc ? l.sc.id : null, t0: l.t0, t1: l.t1, textual: !!l.textual, text: l.text || '',
        in: l.inP.type, in_dur: l.inP.dur, out_dur: l.outP.dur, size: (l.size || 0) * (l.spec.scale || 1), overlap_ok: !!l.spec.overlap_ok, group: l.parent ? l.parent.id : null })),
      cues: [...S.scenes.flatMap(s => s.cues), ...S.layers.filter(l => !l.sc || (l.t0 >= l.sc.t0 - 1e-6 && l.t0 < l.sc.t1)).flatMap(l => l.cues)].sort((a, b) => a.t - b.t),
      safe: SAFE,
    };
  }
  window.MG = {
    setup,
    seek: f => { render(f / S.fps); return true; },
    boxes: () => collect(),
    coverage: f => coverage(f / S.fps),
    info,
  };
})();
