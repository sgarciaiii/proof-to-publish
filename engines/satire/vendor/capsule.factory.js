// Vendored, generated file: core.js (the seeded RNG, math, easing, palette and hand-drawn drawing kit) is from
// cth9191/animate at the commit in UPSTREAM-COMMIT, MIT (c) 2026 cth9191: see LICENSE-animate.txt beside this file.
// capsule.js (the capsule figures and stages) is original to this repo, MIT. Both are wrapped in one factory function.
// Drawing kit from cth9191/animate, MIT (c) 2026 cth9191: see LICENSE-animate.txt
(function () {
window.HouseDrawn = window.HouseDrawn || {};
window.HouseDrawn['capsule'] = function (canvas, opts) {
"use strict";
opts = opts || {};
const W = opts.W ?? canvas.width, H = opts.H ?? canvas.height, FPS = opts.FPS ?? 30;
const SAFE = opts.SAFE ?? { top: 60, bottom: 110, right: 60 };
const CX = opts.CX ?? (W - SAFE.right) / 2;
const HAND = opts.HAND ?? '"Gochi Hand", "Bradley Hand", cursive';
const ISO_DARK = !!opts.dark;
const TRANSPARENT = !!opts.transparent;
// ---- vendor/core.js
// =====================================================================
//  kit/core.js — seeded RNG, math, easing, palette, geometry, the hand-drawn drawing kit
//  (wobble on the boil, ink, paint, hatch, pencil, stipple, grain), cameras, mono text.
//  Needs from the piece head: FPS, W, H. Render state: ctx, F (frame), B (boil = floor(F/2)).
// =====================================================================

// ---------------------------------------------------------------------
//  seeded RNG
// ---------------------------------------------------------------------
function mulberry32(a) {
  return function () {
    a |= 0; a = (a + 0x6D2B79F5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
function hash(...xs) {
  let h = 2166136261 >>> 0;
  for (const x of xs) {
    const s = String(x);
    for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619); }
    h ^= 124; h = Math.imul(h, 16777619);
  }
  return h >>> 0;
}
function RNG(...xs) {
  const f = mulberry32(hash(...xs));
  return {
    f,
    r: (a, b) => a + (b - a) * f(),
    n: (amt) => (f() * 2 - 1) * amt,
    i: (a, b) => a + Math.floor(f() * (b - a + 1)),
    pick: (arr) => arr[Math.floor(f() * arr.length)],
  };
}

// ---------------------------------------------------------------------
//  math
// ---------------------------------------------------------------------
const TAU = Math.PI * 2, DEG = Math.PI / 180;
const clamp = (x, a = 0, b = 1) => (x < a ? a : x > b ? b : x);
const lerp = (a, b, t) => a + (b - a) * t;
const seg = (t, a, b) => clamp((t - a) / (b - a));
// has absolute time t reached cut time c? (cuts snap to the nearest frame, like shot boundaries)
const past = (t, c) => Math.round(t * FPS + 1e-6) >= Math.round(c * FPS);
const dist = (a, b) => Math.hypot(b[0] - a[0], b[1] - a[1]);
const EZ = {
  o2: (t) => 1 - (1 - clamp(t)) ** 2,
  o3: (t) => 1 - (1 - clamp(t)) ** 3,
  i2: (t) => clamp(t) ** 2,
  i3: (t) => clamp(t) ** 3,
  io: (t) => { t = clamp(t); return t < 0.5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2; },
  back: (t) => { t = clamp(t) - 1; return 1 + 2.70158 * t * t * t + 1.70158 * t * t; },
};

// ---------------------------------------------------------------------
//  render state
// ---------------------------------------------------------------------
let ctx = null;   // current 2d context
let F = 0;        // absolute frame index
let B = 0;        // boil index — reseeds every 2 frames (Math.floor(t*12))

const C = {
  ink: '#3a2417', cream: '#efe5cf', paper: '#f4ecd9', paperLine: 'rgba(90,130,190,0.32)',
  orange: '#e58a4e', orangeD: '#c3622e', orangeL: '#f4b27c', terra: '#d97757',
  rose: '#d98b8b', roseD: '#b0616a', roseL: '#efb9b0',
  wood: '#d6a466', woodD: '#a8773f', woodL: '#e9c48f',
  sky: '#9cc4d6', skyD: '#6f9fb8', skyL: '#c9e1ea',
  teal: '#3d9f96', tealL: '#86c9be',
  yellow: '#f0c55a', yellowL: '#f7dd92',
  green: '#5f9c5c', greenL: '#a3cf92',
  red: '#d4382c', redL: '#ea7a6c',
  skin: '#ebb68f', skinD: '#c7815d', skinL: '#f7d4b4',
  lav: 'rgba(104,112,214,0.7)', lavS: 'rgba(104,112,214,0.42)',
  navy: '#0c0d1c', navy2: '#15173a', peri: '#c8d0f0', periD: '#7c86c4', periS: 'rgba(150,164,230,0.20)',
  cyan: '#52d6c4', mag: '#e0368f', glow: '#5de37a', white: '#f4f6ff',
};
const RAINBOW = ['#f0d042', '#e050b8', '#46cde0', '#7ad866', '#a47ef0'];
const MONO = 'Consolas, "Cascadia Mono", Menlo, "DejaVu Sans Mono", "Courier New", monospace';   // Windows first, then macOS / Linux

// ---------------------------------------------------------------------
//  geometry
// ---------------------------------------------------------------------
function ellipsePts(cx, cy, rx, ry, rot = 0, n = 64, a0 = 0, a1 = TAU) {
  const P = [], c = Math.cos(rot), s = Math.sin(rot), full = Math.abs(a1 - a0 - TAU) < 1e-6;
  for (let i = 0; i < n; i++) {
    const a = a0 + (a1 - a0) * i / (full ? n : n - 1);
    const x = Math.cos(a) * rx, y = Math.sin(a) * ry;
    P.push([cx + x * c - y * s, cy + x * s + y * c]);
  }
  return P;
}
function rrectPts(x, y, w, h, r, n = 6) {
  r = Math.min(r, w / 2, h / 2);
  const P = [], cs = [[x + w - r, y + r, -Math.PI / 2], [x + w - r, y + h - r, 0], [x + r, y + h - r, Math.PI / 2], [x + r, y + r, Math.PI]];
  for (const [cx, cy, a0] of cs) for (let i = 0; i <= n; i++) { const a = a0 + (Math.PI / 2) * i / n; P.push([cx + Math.cos(a) * r, cy + Math.sin(a) * r]); }
  return P;
}
function arcPts(cx, cy, r, a0, a1, n = 18, sy = 1) {
  const P = [];
  for (let i = 0; i <= n; i++) { const a = a0 + (a1 - a0) * i / n; P.push([cx + Math.cos(a) * r, cy + Math.sin(a) * r * sy]); }
  return P;
}
function xform(P, tx, ty, rot = 0, sx = 1, sy = sx) {
  const c = Math.cos(rot), s = Math.sin(rot);
  return P.map(([x, y]) => [tx + x * sx * c - y * sy * s, ty + x * sx * s + y * sy * c]);
}
function bbox(P, pad = 0) {
  let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;
  for (const [x, y] of P) { if (x < x0) x0 = x; if (y < y0) y0 = y; if (x > x1) x1 = x; if (y > y1) y1 = y; }
  return { x0: x0 - pad, y0: y0 - pad, x1: x1 + pad, y1: y1 + pad };
}
function resample(P, closed, step) {
  const out = [], n = P.length, m = closed ? n : n - 1;
  for (let i = 0; i < m; i++) {
    const a = P[i], b = P[(i + 1) % n], k = Math.max(1, Math.ceil(dist(a, b) / step));
    for (let j = 0; j < k; j++) out.push([a[0] + (b[0] - a[0]) * j / k, a[1] + (b[1] - a[1]) * j / k]);
  }
  if (!closed) out.push(P[n - 1]);
  return out;
}
function pathLen(P) { let L = 0; for (let i = 1; i < P.length; i++) L += dist(P[i - 1], P[i]); return L; }
function subPath(P, frac) {
  let want = pathLen(P) * clamp(frac);
  const out = [P[0]];
  for (let i = 1; i < P.length; i++) {
    const d = dist(P[i - 1], P[i]);
    if (want >= d) { out.push(P[i]); want -= d; }
    else { const k = want / (d || 1); out.push([lerp(P[i - 1][0], P[i][0], k), lerp(P[i - 1][1], P[i][1], k)]); break; }
  }
  return out;
}
function pointAt(P, frac) { const S = subPath(P, frac); return S[S.length - 1]; }

// ---------------------------------------------------------------------
//  drawing kit — boil, sketchy lines, hatching, stipple, pencil, grain
// ---------------------------------------------------------------------
// smooth hand wobble along the normal; reseeded every boil step
function wobble(P, closed, amt, key, step = 7) {
  const Q = resample(P, closed, step), n = Q.length;
  const R = RNG('wob', key, B);
  const f1 = R.r(0.012, 0.03), f2 = R.r(0.05, 0.1), p1 = R.r(0, TAU), p2 = R.r(0, TAU);
  const sx = R.n(amt * 0.5), sy = R.n(amt * 0.5);
  const out = new Array(n); let s = 0;
  for (let i = 0; i < n; i++) {
    const a = Q[closed ? (i - 1 + n) % n : Math.max(0, i - 1)], b = Q[closed ? (i + 1) % n : Math.min(n - 1, i + 1)];
    const nx = a[1] - b[1], ny = b[0] - a[0], l = Math.hypot(nx, ny) || 1;
    if (i) s += dist(Q[i - 1], Q[i]);
    const o = amt * (0.75 * Math.sin(s * f1 + p1) + 0.35 * Math.sin(s * f2 + p2));
    out[i] = [Q[i][0] + nx / l * o + sx, Q[i][1] + ny / l * o + sy];
  }
  return out;
}
function trace(P, closed) {
  ctx.beginPath();
  const n = P.length; if (n < 2) return;
  if (closed) {
    ctx.moveTo((P[n - 1][0] + P[0][0]) / 2, (P[n - 1][1] + P[0][1]) / 2);
    for (let i = 0; i < n; i++) { const p = P[i], q = P[(i + 1) % n]; ctx.quadraticCurveTo(p[0], p[1], (p[0] + q[0]) / 2, (p[1] + q[1]) / 2); }
    ctx.closePath();
  } else {
    ctx.moveTo(P[0][0], P[0][1]);
    for (let i = 1; i < n - 1; i++) { const p = P[i], q = P[i + 1]; ctx.quadraticCurveTo(p[0], p[1], (p[0] + q[0]) / 2, (p[1] + q[1]) / 2); }
    ctx.lineTo(P[n - 1][0], P[n - 1][1]);
  }
}
// sketchy stroke. o: closed, color, w, amt, key, alpha, frac (write-on), double
function ink(P, o = {}) {
  const closed = !!o.closed, key = o.key ?? 'ink';
  let Q = o.raw ? P : wobble(P, closed, o.amt ?? 1.8, key);
  let cl = closed;
  if (o.frac != null && o.frac < 1) { if (o.frac <= 0) return Q; Q = subPath(closed ? [...Q, Q[0]] : Q, o.frac); cl = false; }
  ctx.strokeStyle = o.color || C.ink; ctx.lineWidth = o.w ?? 3; ctx.lineCap = 'round'; ctx.lineJoin = 'round';
  ctx.globalAlpha = o.alpha ?? 1;
  trace(Q, cl); ctx.stroke();
  if (o.double) {
    let Q2 = wobble(P, closed, (o.amt ?? 1.8) * 1.6 + 0.8, key + '~');
    if (!cl && closed) Q2 = subPath([...Q2, Q2[0]], o.frac ?? 1);
    ctx.lineWidth = (o.w ?? 3) * 0.4; ctx.globalAlpha = (o.alpha ?? 1) * 0.55; trace(Q2, cl); ctx.stroke();
  }
  ctx.globalAlpha = 1;
  return Q;
}
// filled shape + textures (clipped) + ink outline
function paint(P, o = {}) {
  const key = o.key || 'paint';
  const Q = o.raw ? P : wobble(P, true, o.amt ?? 1.6, key);
  ctx.save();
  trace(Q, true);
  if (o.fill) { ctx.globalAlpha = o.fillAl ?? 1; ctx.fillStyle = o.fill; ctx.fill(); ctx.globalAlpha = 1; }
  if (o.tex) { ctx.clip(); const bb = bbox(Q, 6); o.tex.forEach((t, i) => texture(bb, { key: key + ':' + i, ...t })); }
  ctx.restore();
  if (o.line !== false) {
    ctx.strokeStyle = o.line || C.ink; ctx.lineWidth = o.w ?? 3; ctx.lineJoin = 'round'; ctx.lineCap = 'round';
    ctx.globalAlpha = o.lineAl ?? 1; trace(Q, true); ctx.stroke(); ctx.globalAlpha = 1;
  }
  return Q;
}
function texture(bb, t) {
  if (t.k === 'hatch') hatch(bb, t);
  else if (t.k === 'cross') { hatch(bb, t); hatch(bb, { ...t, a: (t.a ?? 0.7) + (t.a2 ?? 1.25), key: t.key + 'x' }); }
  else if (t.k === 'pencil') pencil(bb, t);
  else if (t.k === 'stipple') stipple(bb, t);
  else if (t.k === 'fn') t.fn(bb);
}
// parallel hatching inside current clip. t: a angle, gap, c, w, al, dash [min,max], skip, dens(x,y)
function hatch(bb, t) {
  const a = t.a ?? 0.7, gap = t.gap ?? 7, S = RNG('hs', t.key), R = RNG('hj', t.key, B);
  const cx = (bb.x0 + bb.x1) / 2, cy = (bb.y0 + bb.y1) / 2, rad = Math.hypot(bb.x1 - bb.x0, bb.y1 - bb.y0) / 2 + 4;
  const ca = Math.cos(a), sa = Math.sin(a), dens = t.dens, jit = t.jit ?? 0.9, dash = t.dash;
  ctx.beginPath();
  for (let d = -rad; d <= rad; d += gap) {
    const dd = d + S.n(gap * 0.3);
    let u = -rad + (dash ? S.r(0, dash[1]) : 0);
    while (u < rad) {
      const len = dash ? S.r(dash[0], dash[1]) : rad * 2, u2 = Math.min(rad, u + len);
      const mu = (u + u2) / 2, mx = cx + ca * mu - sa * dd, my = cy + sa * mu + ca * dd, p = S.f();
      if (!dens || p < dens(mx, my)) {
        const e1 = R.n(jit), e2 = R.n(jit);
        ctx.moveTo(cx + ca * u - sa * (dd + e1), cy + sa * u + ca * (dd + e1));
        ctx.lineTo(cx + ca * u2 - sa * (dd + e2), cy + sa * u2 + ca * (dd + e2));
      }
      u = u2 + (dash ? S.r(t.skip?.[0] ?? 3, t.skip?.[1] ?? 12) : 0);
    }
  }
  ctx.strokeStyle = t.c || C.ink; ctx.lineWidth = t.w ?? 1.2; ctx.globalAlpha = t.al ?? 0.5; ctx.lineCap = 'round';
  ctx.stroke(); ctx.globalAlpha = 1;
}
// colored-pencil diagonal strokes
function pencil(bb, t) {
  const S = RNG('ps', t.key), R = RNG('pj', t.key, B);
  const area = (bb.x1 - bb.x0) * (bb.y1 - bb.y0);
  const n = Math.min(t.max ?? 6000, t.n ?? Math.floor(area / (t.per ?? 700)));
  const a = t.a ?? -0.95, L = t.len ?? 14, dens = t.dens;
  ctx.beginPath();
  for (let i = 0; i < n; i++) {
    const x = S.r(bb.x0, bb.x1), y = S.r(bb.y0, bb.y1), p = S.f(), aa = a + S.n(0.22), l = L * (0.5 + S.f() * 0.7);
    if (dens && p > dens(x, y)) continue;
    const jx = R.n(1.1), jy = R.n(1.1), dx = Math.cos(aa) * l / 2, dy = Math.sin(aa) * l / 2;
    ctx.moveTo(x - dx + jx, y - dy + jy); ctx.lineTo(x + dx + jx, y + dy + jy);
  }
  ctx.strokeStyle = t.c; ctx.lineWidth = t.w ?? 1.4; ctx.globalAlpha = t.al ?? 0.45; ctx.lineCap = 'round';
  ctx.stroke(); ctx.globalAlpha = 1;
}
// square stipple dots
function stipple(bb, t) {
  const S = RNG('ss', t.key), R = RNG('sj', t.key, B);
  const n = t.n ?? 400, sz = t.s ?? 2.2, dens = t.dens, jit = t.jit ?? 0.8;
  ctx.fillStyle = t.c; ctx.globalAlpha = t.al ?? 1; ctx.beginPath();
  for (let i = 0; i < n; i++) {
    const x = S.r(bb.x0, bb.x1), y = S.r(bb.y0, bb.y1), p = S.f(), s = sz * (0.6 + S.f() * 0.8);
    if (dens && p > dens(x, y)) continue;
    ctx.rect(x + R.n(jit), y + R.n(jit), s, s);
  }
  ctx.fill(); ctx.globalAlpha = 1;
}
// screen-space paper grain, reseeded with the boil
function grain(o = {}) {
  ctx.save(); screen();
  const R = RNG('grain', B), n = o.n ?? 2600;
  ctx.fillStyle = o.dark || 'rgba(70,45,25,0.13)'; ctx.beginPath();
  for (let i = 0; i < n; i++) ctx.rect(R.r(0, W), R.r(0, H), 1.7, 1.7);
  ctx.fill();
  ctx.fillStyle = o.light || 'rgba(255,250,236,0.20)'; ctx.beginPath();
  for (let i = 0; i < n; i++) ctx.rect(R.r(0, W), R.r(0, H), 1.9, 1.9);
  ctx.fill();
  // a few paper fibres
  ctx.strokeStyle = 'rgba(80,55,35,0.07)'; ctx.lineWidth = 1; ctx.beginPath();
  for (let i = 0; i < 90; i++) { const x = R.r(0, W), y = R.r(0, H), a = R.r(0, TAU), l = R.r(6, 22); ctx.moveTo(x, y); ctx.lineTo(x + Math.cos(a) * l, y + Math.sin(a) * l); }
  ctx.stroke();
  ctx.restore();
}

// ---------------------------------------------------------------------
//  construction lines, rulers, sparks, bursts, rainbow contours
// ---------------------------------------------------------------------
function construct(cx, cy, r, o = {}) {
  const R = RNG('con', o.key ?? 'c', B);
  ctx.save();
  ctx.strokeStyle = o.c || C.lav; ctx.lineWidth = o.w ?? 1.4; ctx.globalAlpha = o.al ?? 1; ctx.lineCap = 'round';
  const a0 = (o.a0 ?? R.r(0, TAU)), sw = o.sweep ?? 1.05;
  ctx.beginPath(); ctx.ellipse(cx + R.n(1.2), cy + R.n(1.2), r, r * (o.sq ?? 1), o.rot ?? 0, a0, a0 + TAU * sw); ctx.stroke();
  if (o.cross) { const k = o.cross; ctx.beginPath(); ctx.moveTo(cx - k, cy); ctx.lineTo(cx + k, cy); ctx.moveTo(cx, cy - k); ctx.lineTo(cx, cy + k); ctx.stroke(); }
  if (o.ticks) {
    ctx.beginPath();
    for (let i = 0; i < o.ticks; i++) { const a = i / o.ticks * TAU + (o.rot ?? 0); ctx.moveTo(cx + Math.cos(a) * (r - 6), cy + Math.sin(a) * (r - 6)); ctx.lineTo(cx + Math.cos(a) * (r + 6), cy + Math.sin(a) * (r + 6)); }
    ctx.stroke();
  }
  ctx.restore();
}
function cline(x1, y1, x2, y2, o = {}) {
  const R = RNG('cl', o.key ?? 'l', B);
  ctx.save(); ctx.strokeStyle = o.c || C.lavS; ctx.lineWidth = o.w ?? 1.2; ctx.globalAlpha = o.al ?? 1;
  ctx.beginPath(); ctx.moveTo(x1 + R.n(1), y1 + R.n(1)); ctx.lineTo(x2 + R.n(1), y2 + R.n(1)); ctx.stroke(); ctx.restore();
}
function ruler(x1, y1, x2, y2, o = {}) {
  const R = RNG('rul', o.key ?? 'r', B);
  const L = Math.hypot(x2 - x1, y2 - y1) || 1, ux = (x2 - x1) / L, uy = (y2 - y1) / L, nx = -uy, ny = ux;
  const frac = clamp(o.frac ?? 1), step = o.step ?? 16, tk = o.tick ?? 7, side = o.side ?? 1;
  ctx.save(); ctx.strokeStyle = o.c || C.periD; ctx.lineWidth = o.w ?? 1.5; ctx.globalAlpha = o.al ?? 1; ctx.lineCap = 'round';
  const jx = R.n(0.8), jy = R.n(0.8);
  ctx.beginPath(); ctx.moveTo(x1 + jx, y1 + jy); ctx.lineTo(x1 + ux * L * frac + jx, y1 + uy * L * frac + jy);
  const n = Math.floor(L * frac / step);
  for (let i = 0; i <= n; i++) {
    const k = i % 5 === 0 ? tk * 1.9 : tk, px = x1 + ux * i * step + jx, py = y1 + uy * i * step + jy;
    ctx.moveTo(px, py); ctx.lineTo(px + nx * k * side, py + ny * k * side);
  }
  ctx.moveTo(x1 - nx * tk * 1.6, y1 - ny * tk * 1.6); ctx.lineTo(x1 + nx * tk * 2.2, y1 + ny * tk * 2.2);
  if (frac >= 1) { ctx.moveTo(x2 - nx * tk * 1.6, y2 - ny * tk * 1.6); ctx.lineTo(x2 + nx * tk * 2.2, y2 + ny * tk * 2.2); }
  ctx.stroke(); ctx.restore();
}
// glowing radial spark (dark world)
function sparkBurst(cx, cy, r, o = {}) {
  if (r <= 0.5) return;
  const R = RNG('spk', o.key ?? 's', B), n = o.n ?? 18, rays = [];
  for (let i = 0; i < n; i++) { const a = i / n * TAU + R.n(0.14); rays.push([a, r * R.r(0.28, 0.5), r * R.r(0.72, 1.15)]); }
  const path = () => { ctx.beginPath(); for (const [a, r0, r1] of rays) { ctx.moveTo(cx + Math.cos(a) * r0, cy + Math.sin(a) * r0); ctx.lineTo(cx + Math.cos(a) * r1, cy + Math.sin(a) * r1); } };
  ctx.save(); ctx.lineCap = 'round';
  path(); ctx.strokeStyle = o.glow || 'rgba(82,214,196,0.22)'; ctx.lineWidth = (o.w ?? 2.4) * 3.4; ctx.stroke();
  path(); ctx.strokeStyle = o.c || '#8ff5e6'; ctx.lineWidth = o.w ?? 2.4; ctx.stroke();
  if (o.core !== false) {
    const cr = Math.max(2.5, r * (o.coreR ?? 0.15));
    ctx.beginPath(); ctx.arc(cx, cy, cr * 2.2, 0, TAU); ctx.fillStyle = 'rgba(190,215,255,0.16)'; ctx.fill();
    ctx.beginPath(); ctx.arc(cx, cy, cr, 0, TAU); ctx.fillStyle = C.white; ctx.fill(); ctx.lineWidth = 2; ctx.strokeStyle = C.periD; ctx.stroke();
  }
  if (o.specks) { ctx.fillStyle = o.c || '#8ff5e6'; for (let i = 0; i < o.specks; i++) { const a = R.r(0, TAU), d = r * R.r(0.2, 1.4); ctx.fillRect(cx + Math.cos(a) * d, cy + Math.sin(a) * d, 2, 2); } }
  ctx.restore();
}
// radial tick burst (warm world impact)
function burst(cx, cy, r0, r1, o = {}) {
  const R = RNG('bur', o.key ?? 'b', B), n = o.n ?? 12;
  ctx.save(); ctx.strokeStyle = o.c || C.ink; ctx.lineWidth = o.w ?? 3; ctx.lineCap = 'round'; ctx.globalAlpha = o.al ?? 1; ctx.beginPath();
  for (let i = 0; i < n; i++) {
    const a = i / n * TAU + R.n(0.15) + (o.rot ?? 0), a1 = r0 * R.r(0.85, 1.1), b1 = r1 * R.r(0.75, 1.15);
    ctx.moveTo(cx + Math.cos(a) * a1, cy + Math.sin(a) * a1); ctx.lineTo(cx + Math.cos(a) * b1, cy + Math.sin(a) * b1);
  }
  ctx.stroke(); ctx.restore();
}
function star4(x, y, s, c) {
  ctx.save(); ctx.fillStyle = c; ctx.beginPath();
  ctx.moveTo(x, y - s); ctx.quadraticCurveTo(x, y, x + s, y); ctx.quadraticCurveTo(x, y, x, y + s);
  ctx.quadraticCurveTo(x, y, x - s, y); ctx.quadraticCurveTo(x, y, x, y - s); ctx.fill(); ctx.restore();
}
// rainbow contour strokes around a moving part
function rainbow(P, o = {}) {
  const bb = bbox(P), cx = o.cx ?? (bb.x0 + bb.x1) / 2, cy = o.cy ?? (bb.y0 + bb.y1) / 2, n = o.n ?? 3;
  for (let i = 0; i < n; i++) {
    const S = RNG('rb', o.key, i, B), sc = 1 + (o.spread ?? 0.07) * (i + 1) + S.n(0.02);
    const Q = P.map(([x, y]) => [cx + (x - cx) * sc + S.n(o.drift ?? 3), cy + (y - cy) * sc + S.n(o.drift ?? 3)]);
    ink(Q, { closed: o.closed ?? true, color: RAINBOW[(i + (o.off ?? 0)) % RAINBOW.length], w: o.w ?? 1.6, amt: o.amt ?? 3.5, key: o.key + 'rb' + i, alpha: o.al ?? 0.85 });
  }
}
// hex cell grid inside current clip
function hexGrid(bb, size, o = {}) {
  const h = size * Math.sqrt(3), R = RNG('hex', o.key ?? 'h', B);
  ctx.save(); ctx.strokeStyle = o.c || C.periS; ctx.lineWidth = o.w ?? 1.2; ctx.globalAlpha = o.al ?? 1; ctx.beginPath();
  let row = 0;
  for (let y = bb.y0 - h; y < bb.y1 + h; y += h * 0.5, row++) {
    for (let x = bb.x0 - size * 3 + (row % 2) * size * 1.5; x < bb.x1 + size * 3; x += size * 3) {
      const jx = R.n(0.6), jy = R.n(0.6);
      for (let k = 0; k < 6; k++) {
        const a = k / 6 * TAU, b = (k + 1) / 6 * TAU;
        if (k === 0) ctx.moveTo(x + Math.cos(a) * size + jx, y + Math.sin(a) * size + jy);
        ctx.lineTo(x + Math.cos(b) * size + jx, y + Math.sin(b) * size + jy);
      }
    }
  }
  ctx.stroke(); ctx.restore();
}

// ---------------------------------------------------------------------
//  iris, camera, text
// ---------------------------------------------------------------------
// ragged hatched rim; dir=+1 strokes reach outward, -1 inward
function irisRim(cx, cy, r, dir, o = {}) {
  const R = RNG('irisR', o.key ?? 'i', B), n = Math.min(1600, Math.floor(r * TAU / 2.0));
  ctx.strokeStyle = o.c || '#0b0c17'; ctx.lineWidth = o.w ?? 1.6; ctx.lineCap = 'round'; ctx.beginPath();
  for (let i = 0; i < n; i++) {
    const a = R.r(0, TAU), L = R.r(3, 11) + (R.f() < 0.28 ? R.r(10, 34) : 0), sl = R.n(0.4);
    const r0 = r - dir * R.r(2, 6), r1 = r + dir * L, ax = Math.cos(a), ay = Math.sin(a);
    ctx.moveTo(cx + ax * r0, cy + ay * r0); ctx.lineTo(cx + ax * r1 - ay * L * sl, cy + ay * r1 + ax * L * sl);
  }
  ctx.stroke();
}
// iris into a black hole (screen space)
function irisHole(cx, cy, r, o = {}) {
  if (r <= 0.5) return;
  ctx.save(); screen();
  const col = o.c || '#0b0c17';
  const P = wobble(ellipsePts(cx, cy, r, r, 0, 140), true, Math.min(4, 0.6 + r * 0.02), 'ih' + (o.key ?? ''), 9);
  trace(P, true); ctx.fillStyle = col; ctx.fill();
  irisRim(cx, cy, r, +1, { c: col, key: o.key });
  if (o.inner) { ctx.save(); trace(P, true); ctx.clip(); o.inner(r); ctx.restore(); }
  ctx.restore();
}
// world point (cx,cy) lands at screen centre
function camera(cx, cy, zoom = 1, rot = 0, sx = 0, sy = 0) {
  const c = Math.cos(rot) * zoom, s = Math.sin(rot) * zoom;
  ctx.setTransform(c, s, -s, c, W / 2 + sx - (c * cx - s * cy), H / 2 + sy - (s * cx + c * cy));
}
function screen() { ctx.setTransform(1, 0, 0, 1, 0, 0); }
function toScreen(x, y) { const p = ctx.getTransform().transformPoint(new DOMPoint(x, y)); return [p.x, p.y]; }
function fillAll(color) { ctx.save(); screen(); ctx.fillStyle = color; ctx.fillRect(0, 0, W, H); ctx.restore(); }

// monospace text with per-glyph hand jitter
function monoText(str, x, y, size, color, o = {}) {
  ctx.save();
  ctx.font = `${o.weight ?? 700} ${size}px ${MONO}`; ctx.fillStyle = color; ctx.textBaseline = 'alphabetic';
  const cw = ctx.measureText('M').width, R = RNG('txt', o.key ?? str, B), jit = o.jit ?? 0.9;
  const n = Math.min(o.count ?? str.length, str.length);
  ctx.globalAlpha = o.al ?? 1;
  for (let i = 0; i < n; i++) {
    const ch = str[i]; if (ch === ' ') continue;
    ctx.save(); ctx.translate(x + i * cw + R.n(jit), y + R.n(jit)); ctx.rotate(R.n(0.045)); ctx.fillText(ch, 0, 0); ctx.restore();
  }
  ctx.restore();
  return cw;
}
function monoW(size) { ctx.save(); ctx.font = `700 ${size}px ${MONO}`; const w = ctx.measureText('M').width; ctx.restore(); return w; }

// single-stroke hand lettering (x-height 0.5, ascender 1.0, baseline 0)
const GLYPHS = {
  ' ': { w: 0.26, s: [] },
  c: { w: 0.5, s: [arcPts(0.26, -0.25, 0.25, -35 * DEG, -322 * DEG, 22)] },
  o: { w: 0.52, s: [arcPts(0.26, -0.25, 0.25, -95 * DEG, -460 * DEG, 30)] },
  a: { w: 0.54, s: [[...arcPts(0.25, -0.25, 0.235, -28 * DEG, -335 * DEG, 24)], [[0.49, -0.5], [0.49, -0.05], [0.55, 0.0]]] },
  d: { w: 0.56, s: [[...arcPts(0.25, -0.25, 0.235, -28 * DEG, -335 * DEG, 24)], [[0.49, -1.0], [0.49, -0.05], [0.56, 0.0]]] },
  l: { w: 0.24, s: [[[0.08, -1.0], [0.08, -0.1], [0.12, -0.01], [0.2, 0.0]]] },
  u: { w: 0.54, s: [[[0.03, -0.5], [0.03, -0.22], ...arcPts(0.255, -0.22, 0.225, 180 * DEG, 0, 14), [0.48, -0.5]], [[0.48, -0.5], [0.48, -0.04], [0.54, 0.0]]] },
  e: { w: 0.52, s: [[[0.03, -0.26], [0.5, -0.26], ...arcPts(0.265, -0.25, 0.245, -4 * DEG, -318 * DEG, 26)]] },
};
function handwrite(str, x, y, size, o = {}) {
  const strokes = []; let pen = 0;
  for (const ch of str) {
    const g = GLYPHS[ch] || GLYPHS[' '];
    for (const s of g.s) strokes.push(s.map(([u, v]) => [x + (pen + u) * size, y + v * size]));
    pen += g.w + 0.1;
  }
  const lens = strokes.map(pathLen), total = lens.reduce((a, b) => a + b, 0);
  let budget = clamp(o.frac ?? 1) * total;
  for (let i = 0; i < strokes.length && budget > 0; i++) {
    const f = Math.min(1, budget / lens[i]); budget -= lens[i];
    if (o.glow) ink(strokes[i], { color: o.glow, w: (o.w ?? size * 0.06) * 3, amt: o.amt ?? 1.0, key: 'hw' + i + str, frac: f });
    ink(strokes[i], { color: o.c, w: o.w ?? size * 0.06, amt: o.amt ?? 1.0, key: 'hw' + i + str, frac: f });
  }
  return pen * size;
}

// =====================================================================
// ---- small props and helpers
function drawPencil(tx, ty, ang, len, k = 1, key = 'pencil') {
  ctx.save(); ctx.translate(tx, ty); ctx.rotate(ang); ctx.scale(k, k);
  paint([[46, -16], [len, -16], [len, 16], [46, 16]], {
    fill: C.yellow, key: key + 'b', w: 3,
    tex: [{ k: 'hatch', a: 0.05, gap: 5, c: '#a8741d', al: 0.55, w: 1.1, dash: [20, 90], dens: (x, y) => (y > 5 ? 1 : 0.08) }, { k: 'pencil', c: '#fff1b8', al: 0.5, a: 0.05, len: 30, per: 120, dens: (x, y) => (y < -4 ? 1 : 0.1) }],
  });
  ink([[50, -5], [len, -5]], { w: 1.6, key: key + 'f1', alpha: 0.7 });
  ink([[50, 6], [len, 6]], { w: 1.6, key: key + 'f2', alpha: 0.7 });
  paint([[1, 0], [46, -15], [46, 15]], { fill: '#efcf9f', key: key + 'c', w: 2.6, tex: [{ k: 'hatch', a: 1.2, gap: 4, al: 0.35, dens: (x, y) => (y > 2 ? 1 : 0.1) }] });
  paint([[0, 0], [15, -5], [15, 5]], { fill: '#3b3438', key: key + 't', w: 2 });
  paint([[len, -17], [len + 26, -17], [len + 26, 17], [len, 17]], { fill: '#bcb7ab', key: key + 'fe', w: 2.6, tex: [{ k: 'hatch', a: Math.PI / 2, gap: 5, al: 0.5 }] });
  paint(rrectPts(len + 24, -16, 34, 32, 10), { fill: '#e58f8c', key: key + 'e', w: 2.6, tex: [{ k: 'pencil', c: C.roseD, al: 0.5, per: 60 }] });
  ctx.restore();
}
// smoothstep of x between a and b (NOT manim's `smooth` rate function — the math style calls that smoothM)
const smooth = (a, b, x) => { const u = clamp((x - a) / (b - a)); return u * u * (3 - 2 * u); };
const mod = (a, n) => ((a % n) + n) % n;
function asterisk(x, y, r0, r1, n, rot, color, w) {
  ctx.save(); ctx.strokeStyle = color; ctx.lineWidth = w; ctx.lineCap = 'round'; ctx.beginPath();
  for (let i = 0; i < n; i++) { const a = i / n * TAU + rot; ctx.moveTo(x + Math.cos(a) * r0, y + Math.sin(a) * r0); ctx.lineTo(x + Math.cos(a) * r1, y + Math.sin(a) * r1); }
  ctx.stroke(); ctx.restore();
}

// ---------------------------------------------------------------------
//  time (set by the renderer): TT = absolute time on the motion step (on 2s unless STYLE.ones);
//  E0 = the current era's start; DEFER = overlay queue (captions drawn after the camera); SPARK_AT = the hero's screen spot
//  ev(t, d) = 0..1 progress of an event at t over d seconds; popS(t) = back-eased pop-in scale
// ---------------------------------------------------------------------
let TT = 0, E0 = 0, DEFER = null, SPARK_AT = null;
const ev = (t, d = 0.25) => clamp((TT - t) / d);
const popS = (t) => (TT < t ? 0 : EZ.back(clamp((TT - t) / 0.25)));

// ---------------------------------------------------------------------
//  springs: closed-form, so any frame can be drawn on its own (deterministic, no state)
//  springEase(t, k, d)       0 -> 1 over time t >= 0 (stiffness k, damping d): accelerates, overshoots a hair, settles
//  springMove(t0, a, b, p)   a value moving from a to b, starting at time t0 (p = a SPRING preset)
//  springTrack(keys, p)      a value with many targets: keys = [[t, value], ...] sorted by t. One spring per change,
//                            added up, so a target change mid-move stays continuous (cursors, widths, positions)
// ---------------------------------------------------------------------
const SPRING = {
  snappy: { k: 320, d: 30 },    // UI: buttons, toggles, leading edges
  smooth: { k: 170, d: 26 },    // cards, containers, the camera
  heavy: { k: 90, d: 19 },      // big type, logos, large objects
  playful: { k: 260, d: 14 },   // mascots, stickers: visible overshoot
};
function springEase(t, k = 170, d = 26) {
  if (t <= 0) return 0;
  const w0 = Math.sqrt(k), z = d / (2 * w0);
  if (z < 1) { const wd = w0 * Math.sqrt(1 - z * z); return 1 - Math.exp(-z * w0 * t) * (Math.cos(wd * t) + (z * w0 / wd) * Math.sin(wd * t)); }
  return 1 - Math.exp(-w0 * t) * (1 + w0 * t);
}
const springMove = (t0, a, b, p = SPRING.smooth) => a + (b - a) * springEase(TT - t0, p.k, p.d);
function springTrack(keys, p = SPRING.smooth) {
  let v = keys[0][1];
  for (let i = 1; i < keys.length; i++) v += (keys[i][1] - keys[i - 1][1]) * springEase(TT - keys[i][0], p.k, p.d);
  return v;
}

// ---------------------------------------------------------------------
//  layout for several formats (9:16, 1:1, 16:9, 4:5 from one piece): place things by fractions of the frame,
//  size them by UNIT (1 at 1080 on the short side). LX(0.5), LY(0.62), 120 * UNIT. PORTRAIT / WIDE pick layouts.
// ---------------------------------------------------------------------
const LX = (f) => f * W, LY = (f) => f * H, UNIT = Math.min(W, H) / 1080, PORTRAIT = H > W * 1.2, WIDE = W > H * 1.2;

// ---------------------------------------------------------------------
//  the user's own assets (screenshots, logos): files in <piece>/assets/ that tools/build.mjs embeds in the page.
//  asset('logo.png') -> the Image (or null); drawAsset(name, x, y, w, h, { fit: 'contain'|'cover', r, alpha })
//  Real product UI only: never redraw a product screen from imagination when a screenshot exists.
// ---------------------------------------------------------------------
const asset = (name) => (typeof ASSETS !== 'undefined' && ASSETS[name] && ASSETS[name].complete ? ASSETS[name] : null);
function drawAsset(name, x, y, w, h, o = {}) {
  const img = asset(name); if (!img) return false;
  const iw = img.naturalWidth || img.width, ih = img.naturalHeight || img.height;
  const s = (o.fit === 'cover' ? Math.max : Math.min)(w / iw, h / ih), dw = iw * s, dh = ih * s;
  ctx.save(); ctx.globalAlpha *= o.alpha ?? 1;
  if (o.r || o.fit === 'cover') { ctx.beginPath(); ctx.roundRect(x, y, w, h, o.r || 0); ctx.clip(); }
  ctx.drawImage(img, x + (w - dw) / 2, y + (h - dh) / 2, dw, dh);
  ctx.restore(); return true;
}

// ---- vendor/capsule.js
// =====================================================================
//  capsule.js — HOUSE kit (not from cth9191/animate; only vendor/core.js underneath is theirs).
//  The flat "sad animated short" look: capsule-bodied figures (head and torso one pill, tube limbs
//  with round ends) on dark, vignetted, letterboxed stages lit by one motivated glow.
//  Matched by eye and measurement to a common "sad animated short" style. Re-creates the KIND of
//  image; no third-party artwork is used.
//
//  Rules this kit keeps (each one measured):
//  - Motion on 1s (STYLE.ones). Lines do NOT boil: the source's 3-frame step is a whole-frame camera
//    shift, so prop lines get a FIXED hand wobble per element (still(), never reseeded with B).
//  - Flat fills, no texture, no cel shading. Depth = glows + the vignette in post().
//  - Limb outline only where a limb crosses the body (3-5 px on a ~290 px figure -> 0.014 h).
//  - Letterbox: 96 px bars top and bottom (picture 888 px, 2.16:1), drawn in post() so every scene has it.
//  - No words on the canvas: labels, counters and cards are DOM (hyperframes check can't see canvas text).
// =====================================================================
const PAL = {
  wall: '#242326', wallEdge: '#1D1B1E', floor: '#161517', blank: '#070707', panel: '#3A3B43', glass: '#232838',
  cream: '#DDD9CC', creamHi: '#E3DCCE', creamBack: '#A9A39F', outline: '#141214',
  line: '#A6A6AA', lineDim: '#59575D', moon: '#C3C0BD',
  red: '#F24B35', redEye: '#F26A55', redD: '#9C3327', redWash: '#522521',
  amber: '#DEB06D', floorGlow: '#8C462C', screen: '#BFD3F2', dawn: '#794328',
  sky1: '#1B1011', sky2: '#582F21', sky3: '#94522F', horizon: '#B86A44', ridge1: '#3B2219', ridge2: '#2A1813', ridge3: '#1E120F', hill: '#0C0A0B',
  beanie: '#625F62', phones: '#59575D',
};
const LB = 96, PIC_H = 888, FLOOR = LB + Math.round(PIC_H * 0.85);   // floor line at 85% of the picture

// ---- rigid hand-drawn line: the same wobble every frame for a given key (no boil)
function still(P, closed, amt, key, step = 9) {
  const Q = resample(P, closed, step), n = Q.length, R = RNG('still', key);
  const f1 = R.r(0.012, 0.03), f2 = R.r(0.05, 0.1), p1 = R.r(0, TAU), p2 = R.r(0, TAU), out = new Array(n);
  let s = 0;
  for (let i = 0; i < n; i++) {
    const a = Q[closed ? (i - 1 + n) % n : Math.max(0, i - 1)], b = Q[closed ? (i + 1) % n : Math.min(n - 1, i + 1)];
    const nx = a[1] - b[1], ny = b[0] - a[0], l = Math.hypot(nx, ny) || 1;
    if (i) s += dist(Q[i - 1], Q[i]);
    const o = amt * (0.75 * Math.sin(s * f1 + p1) + 0.35 * Math.sin(s * f2 + p2));
    out[i] = [Q[i][0] + nx / l * o, Q[i][1] + ny / l * o];
  }
  return out;
}
// a chalk prop line: light grey, rigid wobble. o: c, w, al, closed, fill (drawn first, under the line)
function chalk(P, key, o = {}) {
  const Q = still(P, !!o.closed, o.amt ?? 1.4, key);
  ctx.save();
  if (o.fill) { trace(Q, true); ctx.fillStyle = o.fill; ctx.globalAlpha = o.fillAl ?? 1; ctx.fill(); ctx.globalAlpha = 1; }
  ctx.strokeStyle = o.c ?? PAL.line; ctx.lineWidth = o.w ?? 4; ctx.globalAlpha = o.al ?? 0.85; ctx.lineCap = 'round'; ctx.lineJoin = 'round';
  trace(Q, !!o.closed); ctx.stroke();
  ctx.restore();
  return Q;
}
// the same colour at alpha 0: a glow must fade to ITSELF, not to transparent black (that greys out its middle)
function clearOf(c) {
  if (c[0] === '#') { const n = parseInt(c.slice(1), 16); return `rgba(${n >> 16},${(n >> 8) & 255},${n & 255},0)`; }
  const m = c.match(/rgba?\(([^)]+)\)/); return m ? `rgba(${m[1].split(',').slice(0, 3).join(',')},0)` : 'rgba(0,0,0,0)';
}
function glowAt(x, y, r, color, al = 0.5) {
  const g = ctx.createRadialGradient(x, y, 0, x, y, r);
  g.addColorStop(0, color); g.addColorStop(1, clearOf(color));
  ctx.save(); ctx.globalAlpha = al; ctx.fillStyle = g; ctx.fillRect(x - r, y - r, r * 2, r * 2); ctx.restore();
}
// a tube along a polyline (a limb): dark outline pass, then the fill pass
function tube(P, w, fill, ol = 0) {
  ctx.save(); ctx.lineCap = 'round'; ctx.lineJoin = 'round';
  if (ol > 0) { ctx.strokeStyle = PAL.outline; ctx.lineWidth = w + ol * 2; ctx.beginPath(); P.forEach(([x, y], i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y))); ctx.stroke(); }
  ctx.strokeStyle = fill; ctx.lineWidth = w; ctx.beginPath(); P.forEach(([x, y], i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y))); ctx.stroke();
  ctx.restore();
}

// ---------------------------------------------------------------------
//  poses: joints in units of h, origin at the feet centre, facing right (+x), y up is negative.
//  hip/top = the body pill's two round ends; every limb is 3 joints (hip-knee-foot, shoulder-elbow-hand),
//  back limb first, so ANY two poses blend: blendPose(a, b, k). A rig keys pose names over time and eases.
// ---------------------------------------------------------------------
const SEAT_LEGS = [[[-0.01, -0.33], [0.22, -0.35], [0.23, -0.04]], [[0.04, -0.33], [0.27, -0.35], [0.28, -0.04]]];
const STAND_LEGS = [[[-0.035, -0.29], [-0.038, -0.17], [-0.04, -0.05]], [[0.035, -0.29], [0.04, -0.17], [0.045, -0.05]]];
const POSES = {
  // standing: the pill spans 0.27 h .. 1.0 h
  stand:      { hip: [0, -0.27], top: [0, -1.0], legs: STAND_LEGS,
                arms: [[[-0.07, -0.66], [-0.08, -0.52], [-0.085, -0.37]], [[0.07, -0.66], [0.085, -0.52], [0.10, -0.37]]] },
  proud:      { hip: [0, -0.27], top: [-0.05, -1.0],
                legs: [[[-0.04, -0.29], [-0.07, -0.17], [-0.1, -0.05]], [[0.04, -0.29], [0.07, -0.17], [0.1, -0.05]]],
                arms: [[[-0.08, -0.66], [-0.21, -0.55], [-0.1, -0.45]], [[0.05, -0.66], [0.19, -0.55], [0.08, -0.45]]] },
  // seated: the pill's bottom sits on a seat 0.31 h high (desk() puts its chair there)
  typing:     { hip: [0, -0.31], top: [0.13, -0.99], legs: SEAT_LEGS,
                arms: [[[0.06, -0.68], [0.18, -0.56], [0.33, -0.55]], [[0.12, -0.68], [0.25, -0.54], [0.39, -0.54]]] },
  click:      { hip: [0, -0.31], top: [0.15, -0.98], legs: SEAT_LEGS,
                arms: [[[0.06, -0.68], [0.18, -0.56], [0.31, -0.55]], [[0.13, -0.69], [0.29, -0.6], [0.44, -0.57]]] },
  'hands-off':{ hip: [0, -0.31], top: [0.05, -1.0], legs: SEAT_LEGS,
                arms: [[[0.05, -0.68], [0.16, -0.6], [0.24, -0.7]], [[0.11, -0.68], [0.23, -0.6], [0.31, -0.71]]] },
  'lean-in':  { hip: [0, -0.31], top: [0.22, -0.94], legs: SEAT_LEGS,
                arms: [[[0.12, -0.64], [0.24, -0.54], [0.36, -0.55]], [[0.18, -0.64], [0.31, -0.53], [0.42, -0.54]]] },
  'turn-laptop': { hip: [0, -0.31], top: [0.04, -1.0], legs: SEAT_LEGS,
                arms: [[[0.05, -0.68], [0.17, -0.62], [0.25, -0.62]], [[0.11, -0.68], [0.24, -0.66], [0.27, -0.84]]] },
  slump:      { hip: [0, -0.31], top: [0.06, -0.92], legs: SEAT_LEGS,
                arms: [[[0.04, -0.64], [0.05, -0.52], [0.06, -0.40]], [[0.10, -0.64], [0.12, -0.52], [0.13, -0.40]]] },
  'sit-down': { hip: [0, -0.31], top: [0.06, -0.99], legs: SEAT_LEGS,
                arms: [[[0.04, -0.68], [0.12, -0.52], [0.22, -0.4]], [[0.1, -0.68], [0.18, -0.52], [0.28, -0.4]]] },
  stunned:    { hip: [0, -0.31], top: [0.0, -1.01], legs: SEAT_LEGS,
                arms: [[[0.03, -0.68], [0.1, -0.79], [0.14, -0.92]], [[0.09, -0.68], [0.2, -0.8], [0.25, -0.93]]] },
  // floor: the pill's bottom on the floor
  'floor-sit':{ hip: [0, 0], top: [0.05, -0.70],
                legs: [[[0.0, -0.04], [0.16, -0.24], [0.27, -0.04]], [[0.05, -0.04], [0.21, -0.25], [0.32, -0.04]]],
                arms: [[[0.05, -0.42], [0.15, -0.32], [0.22, -0.24]], [[0.1, -0.42], [0.2, -0.33], [0.27, -0.25]]] },
  recording:  { hip: [0, 0], top: [0.07, -0.70],
                legs: [[[0.0, -0.04], [0.16, -0.24], [0.27, -0.04]], [[0.05, -0.04], [0.21, -0.25], [0.32, -0.04]]],
                arms: [[[0.05, -0.42], [0.15, -0.32], [0.22, -0.24]], [[0.12, -0.44], [0.22, -0.4], [0.2, -0.56]]] },
  // flattened on the floor, head to the left (the pill lies along the floor, its centre line 0.135 h up)
  'knocked-down': { hip: [0.14, -0.135], top: [-0.6, -0.135],
                legs: [[[0.12, -0.12], [0.3, -0.1], [0.46, -0.06]], [[0.12, -0.15], [0.3, -0.18], [0.48, -0.1]]],
                arms: [[[-0.3, -0.2], [-0.36, -0.3], [-0.4, -0.36]], [[-0.3, -0.1], [-0.38, -0.04], [-0.46, -0.03]]] },
};
POSES['typing-fast'] = POSES.typing; POSES['stand-crest'] = POSES.stand;
function blendPose(a, b, k) {
  const L = (p, q) => [lerp(p[0], q[0], k), lerp(p[1], q[1], k)];
  return { hip: L(a.hip, b.hip), top: L(a.top, b.top),
           legs: a.legs.map((g, i) => g.map((p, j) => L(p, b.legs[i][j]))), arms: a.arms.map((g, i) => g.map((p, j) => L(p, b.arms[i][j]))) };
}
// a walk cycle at phase p (0..1): opposite legs and arms swing, a small bob on the down beats
function walkPose(p) {
  const s = Math.sin(p * TAU), bob = -0.012 * Math.abs(Math.cos(p * TAU));
  const leg = (side) => { const k = side * s; return [[side * 0.03, -0.29 + bob], [0.06 * k, -0.17 + bob + Math.max(0, -k) * 0.03], [0.13 * k, -0.05 + Math.max(0, -k) * 0.03]]; };
  const arm = (side) => { const k = -side * s; return [[side * 0.07, -0.66 + bob], [0.05 * k + side * 0.08, -0.52 + bob], [0.11 * k + side * 0.09, -0.38 + bob]]; };
  return { hip: [0, -0.27 + bob], top: [0.02, -1.0 + bob], legs: [leg(-1), leg(1)], arms: [arm(-1), arm(1)] };
}
const resolvePose = (p) => (typeof p === 'object' && p ? p : POSES[p ?? 'stand'] ?? POSES.stand);
const BODY_W = 0.27, LEG_W = 0.10, ARM_W = 0.085, OL = 0.014;

// ---- faces. mood: neutral, determined, tired, wow, smug, sad
function capFace(cx, cy, h, mood, dir) {
  mood = { sly: 'smug', proud: 'smug', stunned: 'wow' }[mood] ?? mood;
  const s = h, ex = 0.04 * s, er = 0.014 * s, I = PAL.outline, off = dir * 0.035 * s;
  const eyes = [cx + off - ex, cx + off + ex];
  ctx.save(); ctx.lineCap = 'round'; ctx.strokeStyle = I; ctx.fillStyle = I; ctx.lineWidth = 0.009 * s;
  for (const x of eyes) {
    if (mood === 'closed') {                                  // a blink: the lids shut
      ctx.beginPath(); ctx.moveTo(x - er * 1.3, cy); ctx.lineTo(x + er * 1.3, cy); ctx.stroke();
    } else if (mood === 'dizzy') {                            // X eyes (flattened)
      const r = er * 1.3; ctx.beginPath(); ctx.moveTo(x - r, cy - r); ctx.lineTo(x + r, cy + r); ctx.moveTo(x + r, cy - r); ctx.lineTo(x - r, cy + r); ctx.stroke();
    } else if (mood === 'tired') {                             // half-closed lids + a ring under each eye
      ctx.beginPath(); ctx.moveTo(x - er * 1.4, cy); ctx.lineTo(x + er * 1.4, cy); ctx.stroke();
      ctx.save(); ctx.globalAlpha = 0.35; ctx.beginPath(); ctx.arc(x, cy + er * 0.4, er * 1.5, 0.15 * Math.PI, 0.85 * Math.PI); ctx.stroke(); ctx.restore();
    } else { ctx.beginPath(); ctx.arc(x, cy, er * (mood === 'wow' ? 1.35 : 1), 0, TAU); ctx.fill(); }
  }
  // brow tilt: + = inner ends lower (determined, angry), - = inner ends higher (sad, tired)
  const tilt = { neutral: 0, determined: 1, tired: -0.6, wow: -0.3, smug: 0.4, sad: -1 }[mood] ?? 0;
  const by = cy - 0.045 * s - (mood === 'wow' ? 0.012 * s : 0);
  eyes.forEach((x, i) => {
    const side = i ? 1 : -1;                                  // -1 = left eye (inner end on its right)
    ctx.beginPath(); ctx.moveTo(x + side * 0.022 * s, by); ctx.lineTo(x - side * 0.022 * s, by + tilt * 0.014 * s); ctx.stroke();
  });
  const my = cy + 0.06 * s, mx = cx + off;
  ctx.beginPath();
  if (mood === 'wow') { ctx.ellipse(mx, my, 0.01 * s, 0.014 * s, 0, 0, TAU); ctx.fill(); }
  else if (mood === 'sad' || mood === 'tired') ctx.arc(mx, my + 0.012 * s, 0.018 * s, 1.15 * Math.PI, 1.85 * Math.PI);
  else if (mood === 'smug') { ctx.moveTo(mx - 0.02 * s, my); ctx.quadraticCurveTo(mx, my + 0.006 * s, mx + 0.026 * s, my - 0.01 * s); }
  else { ctx.moveTo(mx - 0.016 * s, my); ctx.lineTo(mx + 0.016 * s, my); }
  ctx.stroke(); ctx.restore();
}

// ---- THE CREATOR. (x, y) = feet centre on the floor, h = standing height.
//  o: pose, face, glow ('none'|'amber'|'amber-small'|'screen'), dir (1 right, -1 left), variant ('beginner'), screenAt [x, y]
function creator(x, y, h, o = {}) {
  const P = resolvePose(o.pose), dir = o.dir ?? 1, key = o.key ?? 'cr';
  const beginner = o.variant === 'beginner'; if (beginner) h *= 0.85;
  const J = ([u, v]) => [x + u * h * dir, y + v * h];
  const hip = J(P.hip), top = J(P.top), bw = BODY_W * h;
  const a = Math.atan2(top[1] - hip[1], top[0] - hip[0]), ux = Math.cos(a), uy = Math.sin(a);
  const b0 = [hip[0] + ux * bw / 2, hip[1] + uy * bw / 2], b1 = [top[0] - ux * bw / 2, top[1] - uy * bw / 2];
  const glow = o.glow ?? 'none';
  if (glow === 'amber' || glow === 'amber-small') {
    const k = glow === 'amber' ? 1 : 0.6, mid = [(hip[0] + top[0]) / 2, (hip[1] + top[1]) / 2];
    glowAt(mid[0], mid[1], h * 0.75 * k, PAL.amber, 0.55 * k);
    glowAt(x, y, h * 0.55 * k, PAL.floorGlow, 0.45 * k);
    const R = RNG('spk', key); ctx.save(); ctx.fillStyle = PAL.amber;
    for (let i = 0; i < Math.round(14 * k); i++) { const ang = R.r(0, TAU), d = h * R.r(0.25, 0.6); ctx.globalAlpha = R.r(0.4, 0.9); ctx.beginPath(); ctx.arc(mid[0] + Math.cos(ang) * d * 0.7, mid[1] + Math.sin(ang) * d, R.r(1.5, 3.2), 0, TAU); ctx.fill(); }
    ctx.restore();
  }
  const rim = glow === 'amber' ? PAL.amber : glow === 'amber-small' ? 'rgba(222,176,109,0.7)' : null;
  const lw = LEG_W * h, aw = ARM_W * h, ol = OL * h;
  tube(P.arms[0].map(J), aw, PAL.creamBack, ol);
  tube(P.legs[0].map(J), lw, PAL.creamBack, ol);
  ctx.save();
  if (rim) { ctx.shadowColor = rim; ctx.shadowBlur = h * 0.08; }
  tube([b0, b1], bw + ol * 2, PAL.outline);                     // body outline (reads on light screens, vanishes on dark walls)
  tube([b0, b1], bw, PAL.cream);
  ctx.restore();
  tube(P.legs[1].map(J), lw, PAL.cream, ol);
  if (o.phones !== false && !beginner) {                          // over-ear headphones round the neck: two cups + the band across the chest
    const nx = hip[0] + (top[0] - hip[0]) * 0.60, ny = hip[1] + (top[1] - hip[1]) * 0.60, cr = 0.048 * h;
    ctx.save(); ctx.lineCap = 'round';
    ctx.strokeStyle = '#2B2A2F'; ctx.lineWidth = 0.026 * h;
    ctx.beginPath(); ctx.ellipse(nx, ny + 0.01 * h, bw * 0.5, 0.06 * h, a + Math.PI / 2, -0.1 * Math.PI, 1.1 * Math.PI); ctx.stroke();
    for (const s of [-1, 1]) {
      const cx = nx + s * bw * 0.5, cy = ny + 0.005 * h;
      ctx.fillStyle = '#2B2A2F'; ctx.beginPath(); ctx.ellipse(cx, cy, cr * 0.8, cr, 0, 0, TAU); ctx.fill();
      ctx.strokeStyle = '#77767E'; ctx.lineWidth = 0.008 * h; ctx.beginPath(); ctx.ellipse(cx, cy, cr * 0.8, cr, 0, 0, TAU); ctx.stroke();
    }
    ctx.restore();
  }
  if (beginner) {                                                 // grey beanie: a dome over the top cap
    ctx.save(); ctx.fillStyle = PAL.beanie; ctx.beginPath(); ctx.arc(b1[0], b1[1], bw / 2 + 2, a - 1.35, a + 1.35); ctx.closePath(); ctx.fill(); ctx.restore();
  }
  // eyes ~0.185 h below the top of the head (measured 0.16-0.21), stepped back along the body axis so a tilted or lying body keeps its face
  const fc = [b1[0] - ux * 0.05 * h + dir * 0.01 * h, b1[1] - uy * 0.05 * h];
  // a blink every ~3 s, 4 frames long, phase seeded per figure (life, not idle wobble: character.md); o.blink: false turns it off
  const blinking = o.blink !== false && (F + (hash('blink', key) % 90)) % 96 < 4;
  capFace(fc[0], fc[1], h, blinking && !['tired', 'dizzy', 'closed'].includes(o.face) ? 'closed' : o.face ?? 'neutral', dir);
  tube(P.arms[1].map(J), aw, PAL.cream, ol);
  if (glow === 'screen' && o.screenAt) {                          // cool light on the side facing the screen
    ctx.save(); ctx.globalCompositeOperation = 'screen';
    glowAt(fc[0] + dir * 0.1 * h, fc[1] + 0.05 * h, h * 0.42, PAL.screen, 0.55); ctx.restore();
  }
  return { head: b1, face: fc, hands: [J(P.arms[0][2]), J(P.arms[1][2])], hip, top, h };
}

// ---- THE SHADOW: a pure-black capsule 2-2.5x the creator, red rim, two red slit eyes.
//  o: pose ('stand'|'lean'|'loom'|'sit'), eyes ('open'|'opening'|'closed'), dir (facing), al
function shadow(x, y, h, o = {}) {
  const dir = o.dir ?? -1, pose = o.pose ?? 'stand', al = o.al ?? 1;
  if (al <= 0.01) return;
  const lean = { stand: 0, lean: 0.08, loom: 0.05, sit: 0.16 }[pose] ?? 0, sit = pose === 'sit';
  const bw = 0.30 * h, top = [x + dir * lean * h, y - (sit ? 0.68 : 1) * h], hip = [x, y - (sit ? 0 : 0.24) * h];
  const a = Math.atan2(top[1] - hip[1], top[0] - hip[0]), ux = Math.cos(a), uy = Math.sin(a);
  const b0 = [hip[0] + ux * bw / 2, hip[1] + uy * bw / 2], b1 = [top[0] - ux * bw / 2, top[1] - uy * bw / 2];
  const sil = () => {
    if (sit) {                                                    // sitting on the floor, hunched, knees drawn up
      tube([[x + dir * 0.04 * h, y - 0.05 * h], [x + dir * 0.24 * h, y - 0.3 * h], [x + dir * 0.36 * h, y - 0.05 * h]], 0.12 * h, '#000');
      tube([[x + dir * 0.0 * h, y - 0.06 * h], [x + dir * 0.2 * h, y - 0.27 * h], [x + dir * 0.31 * h, y - 0.05 * h]], 0.12 * h, '#000');
    } else {
      tube([[x - 0.06 * h, y - 0.26 * h], [x - 0.065 * h, y - 0.04 * h]], 0.12 * h, '#000');
      tube([[x + 0.06 * h, y - 0.26 * h], [x + 0.07 * h, y - 0.04 * h]], 0.12 * h, '#000');
    }
    tube([b0, b1], bw, '#000');
    const sh = [b1[0] - ux * 0.32 * h + dir * 0.06 * h, b1[1] - uy * 0.32 * h];
    const hand = pose === 'lean' ? [sh[0] + dir * 0.22 * h, sh[1] + 0.12 * h] : [sh[0] + dir * 0.03 * h, sh[1] + 0.3 * h];
    tube([sh, hand], 0.09 * h, '#000');
  };
  ctx.save(); ctx.globalAlpha = al;
  glowAt((b0[0] + b1[0]) / 2, (b0[1] + b1[1]) / 2, h * 0.8, PAL.redD, 0.45);
  ctx.shadowColor = PAL.red; ctx.shadowBlur = 0.06 * h; sil(); ctx.shadowBlur = 0.025 * h; sil();
  ctx.shadowBlur = 0; sil();
  const eyesOpen = { open: 1, opening: 0.45, closed: 0 }[o.eyes ?? 'open'] ?? 1;
  if (eyesOpen > 0) {
    const ey = b1[1] + 0.03 * h, ex = b1[0] + dir * 0.012 * h, w = 0.085 * h, th = 0.02 * h * eyesOpen;
    ctx.fillStyle = PAL.redEye; ctx.shadowColor = PAL.red; ctx.shadowBlur = 0.03 * h;
    for (const side of [-1, 1]) {                                 // angry slits: inner ends lower
      ctx.save(); ctx.translate(ex + side * 0.062 * h, ey); ctx.rotate(-side * 0.24);
      ctx.beginPath(); ctx.roundRect(-w / 2, -th / 2, w, Math.max(1.5, th), th / 2); ctx.fill(); ctx.restore();
    }
  }
  ctx.restore();
}

// ---- stages
// a dark interior. mood: night | redwash | dawn.  o: washX, window [x, y] or false, clock [x, y] or false
function room(mood = 'night', o = {}) {
  const g = ctx.createRadialGradient(W * 0.5, H * 0.45, 60, W * 0.5, H * 0.45, W * 0.62);
  g.addColorStop(0, '#2C2A2F'); g.addColorStop(0.55, PAL.wall); g.addColorStop(1, PAL.wallEdge);
  ctx.fillStyle = g; ctx.fillRect(-W, -H, W * 3, H * 3);                 // oversize, so a camera pulled out past 1.0 never shows the edge
  ctx.fillStyle = PAL.floor; ctx.fillRect(-W, FLOOR, W * 3, H * 2);
  if (mood === 'redwash') {                                       // the source floods the shadow's half of the room red
    const wx = o.washX ?? W * 0.55;
    glowAt(wx, FLOOR - 320, 1150, '#5E2621', 1); glowAt(wx, FLOOR - 40, 520, '#7A2E25', 0.6);
  }
  if (mood === 'dawn') { const d = ctx.createLinearGradient(W, 0, W * 0.3, 0); d.addColorStop(0, 'rgba(121,67,40,0.55)'); d.addColorStop(1, 'rgba(121,67,40,0)'); ctx.fillStyle = d; ctx.fillRect(0, 0, W, H); }
  if (o.window !== false) {
    const [wx, wy] = o.window ?? [W * 0.83, LB + 90], ww = 330, wh = 300;
    const lit = mood === 'dawn' ? 'rgba(150,95,70,0.55)' : PAL.glass;
    chalk(rrectPts(wx - ww / 2, wy, ww, wh, 26), 'win', { closed: true, fill: lit, fillAl: 0.9, w: 5 });
    chalk([[wx, wy + 4], [wx, wy + wh - 4]], 'winV', { w: 5 }); chalk([[wx - ww / 2 + 4, wy + wh / 2], [wx + ww / 2 - 4, wy + wh / 2]], 'winH', { w: 5 });
    if (mood !== 'dawn') { const mx = wx + ww * 0.24, my = wy + wh * 0.25; glowAt(mx, my, 90, PAL.moon, 0.25); ctx.fillStyle = PAL.moon; ctx.beginPath(); ctx.arc(mx, my, 34, 0, TAU); ctx.fill(); }
  }
  if (o.clock !== false) {
    const [cx, cy] = o.clock ?? [W * 0.10, LB + 260], r = 52;     // left wall, below the counters' row (they sit at y 108-190)
    chalk(ellipsePts(cx, cy, r, r, 0, 40), 'clk', { closed: true, w: 4 });
    chalk([[cx, cy], [cx, cy - r * 0.6]], 'clkM', { w: 4 }); chalk([[cx, cy], [cx + r * 0.42, cy + r * 0.12]], 'clkH', { w: 4 });
  }
  chalk([[-20, FLOOR], [W + 20, FLOOR]], 'floor', { w: 3, al: 0.55, amt: 0.8 });
}
// desk + chair + laptop, side view. (x, y) = desk centre on the floor. o: screen ('prompt'|'video'|'views'|'dark'), dir (laptop faces -dir side... the creator side), top (desk height px)
function desk(x, y, w, o = {}) {
  const top = y - (o.top ?? 165), dir = o.dir ?? -1, scr = o.screen ?? 'prompt';
  chalk(rrectPts(x - w / 2, top, w, 20, 6), 'dsk', { closed: true, fill: '#2F2E33', w: 4 });
  chalk([[x - w / 2 + 26, top + 20], [x - w / 2 + 26, y]], 'dskL1', { w: 4 }); chalk([[x + w / 2 - 26, top + 20], [x + w / 2 - 26, y]], 'dskL2', { w: 4 });
  // laptop: base near the creator's edge, lid hinged at its far end, tipped back away from him
  const bx = x + dir * (w / 2 - 110), bw = 170, hinge = [bx - dir * bw / 2, top - 6];
  if (o.laptop !== false) chalk(rrectPts(bx - bw / 2, top - 10, bw, 10, 3), 'lapB', { closed: true, fill: '#3A3B43', w: 3 });
  const lid = [hinge[0] - dir * 32, top - 6 - 118];
  const glowOn = scr !== 'dark';
  if (o.laptop !== false) {                                        // laptop: false when he is holding it (heldLaptop)
    if (glowOn) glowAt(hinge[0] + dir * 90, top - 80, 300, scr === 'video' ? PAL.amber : PAL.screen, scr === 'video' ? 0.4 : 0.42);
    chalk([hinge, lid], 'lapL', { w: 14, c: '#4A4B55', al: 1, amt: 0.5 });
    chalk([hinge, lid], 'lapO', { w: 4, c: PAL.line, al: 0.8, amt: 0.5 });
    chalk([[hinge[0] + dir * 8, hinge[1] - 4], [lid[0] + dir * 8, lid[1] + 4]], 'lapS', { w: 4, c: glowOn ? '#E6EEFF' : '#11131a', al: 1, amt: 0.5 });
  }
  const seatH = o.seat ?? 105, cx = x + dir * (w / 2 + 95), seat = y - seatH;
  if (o.chair !== false) {                                      // chair on the creator's side, backrest behind him
    chalk([[cx - 60, seat], [cx + 60, seat]], 'chS', { w: 5 });
    chalk([[cx, seat], [cx, y]], 'chP', { w: 4 }); chalk([[cx - 45, y], [cx + 45, y]], 'chF', { w: 4 });
    chalk([[cx + dir * 58, seat], [cx + dir * 66, seat - 150]], 'chB', { w: 5 });
  }
  return { seat: [cx, seat], keys: [bx, top - 12], hFor: seatH / 0.31 };   // hFor = creator height whose seated hip lands on this seat
}
// sunset hill. t: 'sunset'. The creator stands on the crest at crest().
function hill(t = 'sunset', o = {}) {
  const g = ctx.createLinearGradient(0, LB, 0, LB + PIC_H * 0.66);
  g.addColorStop(0, PAL.sky1); g.addColorStop(0.45, PAL.sky2); g.addColorStop(1, PAL.sky3);
  ctx.fillStyle = g; ctx.fillRect(0, 0, W, H);
  const sx = o.sunX ?? W * 0.82, sy = LB + PIC_H * 0.50;
  glowAt(sx, sy, 640, PAL.horizon, 0.95); glowAt(sx, sy, 230, '#E0955E', 0.7);
  const ridge = (base, amp, seed, c) => {                        // long rolling ridges: low frequency, no chop
    const R = RNG('ridge', seed), p1 = R.r(0, 6), p2 = R.r(0, 6), pts = [[-20, H]];
    for (let x = -20; x <= W + 40; x += 40) pts.push([x, base + Math.sin(x * 0.0016 + p1) * amp + Math.sin(x * 0.0041 + p2) * amp * 0.35]);
    pts.push([W + 40, H]); ctx.fillStyle = c; trace(pts, true); ctx.fill();
  };
  ridge(LB + PIC_H * 0.60, 62, 'r1', PAL.ridge1); ridge(LB + PIC_H * 0.69, 70, 'r2', PAL.ridge2); ridge(LB + PIC_H * 0.78, 58, 'r3', PAL.ridge3);
  // foreground hill: a long gentle climb from the left to the crest, then a steep drop on the right
  const cx = o.crestX ?? W * 0.40, cy = LB + PIC_H * 0.62, P = [[-40, H]];
  for (let x = -40; x <= cx; x += 20) P.push([x, cy + (1 - Math.exp(-(((x - cx) / 520) ** 2))) * 240]);
  for (let x = cx + 20; x <= W; x += 20) { const y = cy + (1 - Math.exp(-(((x - cx) / 300) ** 2))) * 620; P.push([x, y]); if (y > H) break; }
  P.push([P[P.length - 1][0], H]);
  ctx.fillStyle = PAL.hill; trace(P, true); ctx.fill();
  ctx.save(); ctx.strokeStyle = PAL.horizon; ctx.globalAlpha = 0.7; ctx.lineWidth = 3; trace(P.slice(1, -1), false); ctx.stroke(); ctx.restore();
  ctx.save(); ctx.strokeStyle = 'rgba(255,240,225,0.18)'; ctx.lineWidth = 2; const R = RNG('wind', 'w');
  for (let i = 0; i < 6; i++) { const x = R.r(W * 0.1, W * 0.95), y = R.r(LB + 300, LB + 600), l = R.r(120, 200); ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(x + l, y + 1); ctx.stroke(); }
  ctx.restore();
  return [cx, cy];
}
// a card background: near-black with a faint radial lift
function blank() {
  ctx.fillStyle = PAL.blank; ctx.fillRect(0, 0, W, H);
  glowAt(W / 2, H / 2, W * 0.45, '#1A1A1A', 0.8);
}

// ---------------------------------------------------------------------
//  close-ups, props and diagram stages. Every word and number on them is DOM; these return the boxes to anchor it.
// ---------------------------------------------------------------------
// the laptop face-on, filling the frame. state: prompt | build | video | views | thumbs | dark.  o: k (0..1 progress), flip, eyes
function screenClose(state = 'prompt', o = {}) {
  const g = ctx.createLinearGradient(0, LB, 0, H - LB); g.addColorStop(0, '#1F1D21'); g.addColorStop(1, '#121113');
  ctx.fillStyle = g; ctx.fillRect(0, 0, W, H);
  const lx = W / 2 - 600, ly = LB + 60, lw = 1200, lh = 700, P = { x: W / 2 - 560, y: ly + 35, w: 1120, h: 630 };
  if (state !== 'dark') glowAt(W / 2, ly + lh / 2, 900, state === 'video' && o.k > 0.5 ? PAL.amber : PAL.screen, 0.18);
  chalk([[lx - 70, ly + lh + 6], [lx + lw + 70, ly + lh + 6], [lx + lw + 230, H - LB + 10], [lx - 230, H - LB + 10]], 'kbd', { closed: true, fill: '#2F2E33', w: 4 });
  for (let r = 0; r < 3; r++) { const yy = ly + lh + 40 + r * 34, sp = 90 + r * 50; chalk([[lx - sp + 120, yy], [lx + lw + sp - 120, yy]], 'kr' + r, { w: 2, c: PAL.lineDim, al: 0.7 }); }
  chalk(rrectPts(lx, ly, lw, lh, 30), 'bezel', { closed: true, fill: '#1E1F24', w: 4 });
  ctx.save(); ctx.beginPath(); ctx.rect(P.x, P.y, P.w, P.h); ctx.clip();
  const k = clamp(o.k ?? 1), R = RNG('scr', state);
  ctx.fillStyle = state === 'dark' ? '#050608' : '#0F1219'; ctx.fillRect(P.x, P.y, P.w, P.h);
  if (state === 'prompt') {
    chalk(rrectPts(P.x + 160, P.y + 400, 800, 110, 22), 'pbox', { closed: true, fill: '#1F2533', w: 3, amt: 0.4 });
    if (Math.floor(TT * 2) % 2 === 0) { ctx.fillStyle = PAL.cream; ctx.fillRect(P.x + 200, P.y + 432, 22, 46); }
  } else if (state === 'build') {                                 // the video builds itself: script lines, a thumbnail, a strip of frames
    for (let i = 0; i < 9; i++) { const f = clamp(k * 2.2 - i * 0.12); if (f <= 0) continue; ctx.fillStyle = 'rgba(221,217,204,0.75)'; ctx.fillRect(P.x + 70, P.y + 70 + i * 40, (R.r(220, 430)) * f, 16); }
    const tk = clamp((k - 0.4) / 0.3); if (tk > 0) { ctx.save(); ctx.globalAlpha = tk; ctx.fillStyle = '#3A3B43'; ctx.fillRect(P.x + 600, P.y + 70, 440, 248); ctx.fillStyle = PAL.cream; ctx.beginPath(); ctx.arc(P.x + 820, P.y + 194, 70, 0, TAU); ctx.fill(); capFace(P.x + 815, P.y + 194, 380, 'wow', 1); ctx.restore(); }
    for (let i = 0; i < 6; i++) { const f = clamp((k - 0.65) * 4 - i * 0.4); if (f > 0) { ctx.globalAlpha = f; ctx.fillStyle = '#2A2F3D'; ctx.fillRect(P.x + 70 + i * 165, P.y + 470, 150, 84); } }
    ctx.globalAlpha = 1;
  } else if (state === 'video') {                                 // the sad cartoon, playing: a tiny dark room, a tiny slumped guy, a tiny shadow
    const mg = ctx.createRadialGradient(P.x + P.w / 2, P.y + P.h * 0.45, 20, P.x + P.w / 2, P.y + P.h * 0.45, P.w * 0.6);
    mg.addColorStop(0, '#2C2A2F'); mg.addColorStop(1, '#141315'); ctx.fillStyle = mg; ctx.fillRect(P.x, P.y, P.w, P.h);
    const fy = P.y + P.h * 0.82; ctx.strokeStyle = 'rgba(166,166,170,0.5)'; ctx.lineWidth = 2; ctx.beginPath(); ctx.moveTo(P.x, fy); ctx.lineTo(P.x + P.w, fy); ctx.stroke();
    shadow(P.x + P.w * 0.36, fy, 270, { pose: 'stand', dir: 1 });     // kept under the views number the close-up puts at the panel's top
    creator(P.x + P.w * 0.55, fy, 170, { pose: 'floor-sit', face: 'sad', phones: false, key: 'mini' });
    ctx.fillStyle = 'rgba(221,217,204,0.25)'; ctx.fillRect(P.x + 40, P.y + P.h - 26, P.w - 80, 6);
    ctx.fillStyle = PAL.cream; ctx.fillRect(P.x + 40, P.y + P.h - 26, (P.w - 80) * clamp(0.15 + k * 0.6), 6);
  } else if (state === 'views') {                                 // analytics: a flat red line along the bottom
    ctx.strokeStyle = 'rgba(166,166,170,0.18)'; ctx.lineWidth = 2;
    for (let i = 1; i < 5; i++) { ctx.beginPath(); ctx.moveTo(P.x + 60, P.y + 280 + i * 60); ctx.lineTo(P.x + P.w - 60, P.y + 280 + i * 60); ctx.stroke(); }
    ctx.strokeStyle = PAL.red; ctx.lineWidth = 6; ctx.beginPath(); ctx.moveTo(P.x + 60, P.y + 560); ctx.lineTo(P.x + 60 + (P.w - 120) * k, P.y + 560 - (o.lift ?? 0)); ctx.stroke();
  } else if (state === 'thumbs') {                                // the thumbnail being regenerated: a new colour and face every flip
    const cols = ['#3A3B43', '#5E2621', '#2D3243', '#794328', '#3B2219', '#2F4038'], moods = ['wow', 'determined', 'sad', 'smug', 'tired', 'wow'], f = o.flip ?? 0;
    ctx.fillStyle = cols[f % cols.length]; ctx.beginPath(); ctx.roundRect(P.x + 240, P.y + 135, 640, 360, 18); ctx.fill();
    ctx.fillStyle = PAL.cream; ctx.beginPath(); ctx.arc(P.x + 560 + ((f * 37) % 120 - 60), P.y + 320, 120, 0, TAU); ctx.fill();
    capFace(P.x + 552 + ((f * 37) % 120 - 60), P.y + 320, 640, moods[f % moods.length], 1);
  } else if (state === 'dark') {                                  // black glass: his reflection, and behind it, the shadow's eyes
    ctx.strokeStyle = 'rgba(255,255,255,0.05)'; ctx.lineWidth = 60; ctx.beginPath(); ctx.moveTo(P.x + 120, P.y + P.h); ctx.lineTo(P.x + 520, P.y); ctx.stroke();
    ctx.globalAlpha = 0.28; ctx.fillStyle = PAL.cream; ctx.beginPath(); ctx.roundRect(P.x + 400, P.y + 170, 230, 520, 115); ctx.fill(); ctx.globalAlpha = 0.85;
    capFace(P.x + 505, P.y + 300, 900, 'tired', 1); ctx.globalAlpha = 1;
    const e = clamp(o.eyes ?? 0);
    if (e > 0) { ctx.fillStyle = PAL.redEye; ctx.shadowColor = PAL.red; ctx.shadowBlur = 24; for (const s of [-1, 1]) { ctx.save(); ctx.translate(P.x + 800 + s * 60, P.y + 210); ctx.rotate(-s * 0.24); ctx.beginPath(); ctx.roundRect(-46, -9 * e, 92, Math.max(2, 18 * e), 9); ctx.fill(); ctx.restore(); } ctx.shadowBlur = 0; }
  }
  ctx.restore();
  return P;
}
// a bedside alarm clock, 7-segment red digits. (x, y) = centre. time 'H:MM'. size: 1 = the 420 px close-up body
function alarm(x, y, s = 1, time = '5:00', o = {}) {
  const w = 620 * s, h = 300 * s;
  glowAt(x, y, w * 0.9, PAL.redD, 0.4);
  chalk(rrectPts(x - w / 2, y - h / 2, w, h, 60 * s), 'alm', { closed: true, fill: '#232226', w: Math.max(3, 6 * s) });
  chalk(rrectPts(x - w / 2 + 40 * s, y - h / 2 + 40 * s, w - 80 * s, h - 80 * s, 30 * s), 'almF', { closed: true, fill: '#120E0E', w: Math.max(2, 3 * s), c: PAL.lineDim });
  const SEG = { 0: 'abcdef', 1: 'bc', 2: 'abged', 3: 'abgcd', 4: 'fgbc', 5: 'afgcd', 6: 'afgedc', 7: 'abc', 8: 'abcdefg', 9: 'abcdfg' };
  const dh = 150 * s, dw = 80 * s, t = 16 * s, chars = String(time).split(''), gap = 30 * s;
  const total = chars.reduce((a, c) => a + (c === ':' ? 30 * s : dw) + gap, -gap);
  let cx = x - total / 2;
  ctx.save(); ctx.fillStyle = PAL.red; ctx.shadowColor = PAL.red; ctx.shadowBlur = 22 * s;
  const on = o.blink ? Math.floor(TT * 2) % 2 === 0 : true;
  for (const c of chars) {
    if (c === ':') { if (on) { ctx.beginPath(); ctx.arc(cx + 15 * s, y - dh * 0.2, t * 0.7, 0, TAU); ctx.arc(cx + 15 * s, y + dh * 0.2, t * 0.7, 0, TAU); ctx.fill(); } cx += 30 * s + gap; continue; }
    const S = SEG[c] ?? '', x0 = cx, y0 = y - dh / 2, m = dh / 2;
    const bar = (bx, by, bw2, bh) => { ctx.beginPath(); ctx.roundRect(bx, by, bw2, bh, t / 2); ctx.fill(); };
    if (S.includes('a')) bar(x0 + t * 0.6, y0, dw - t * 1.2, t);
    if (S.includes('g')) bar(x0 + t * 0.6, y0 + m - t / 2, dw - t * 1.2, t);
    if (S.includes('d')) bar(x0 + t * 0.6, y0 + dh - t, dw - t * 1.2, t);
    if (S.includes('f')) bar(x0, y0 + t * 0.6, t, m - t * 0.9);
    if (S.includes('b')) bar(x0 + dw - t, y0 + t * 0.6, t, m - t * 0.9);
    if (S.includes('e')) bar(x0, y0 + m + t * 0.3, t, m - t * 0.9);
    if (S.includes('c')) bar(x0 + dw - t, y0 + m + t * 0.3, t, m - t * 0.9);
    cx += dw + gap;
  }
  ctx.restore();
  return { x, y, w, h };
}
// the effort-vs-views graph. o: effort (0..1 drawn), views (0..1 drawn), twitch (px up at the views line's end), al
function graph(o = {}) {
  const x0 = 380, x1 = 1620, y0 = LB + 210, y1 = LB + 770, al = o.al ?? 1;   // top clear of the narrator card
  blank();
  ctx.save(); ctx.globalAlpha = al;
  ctx.strokeStyle = '#2A2A2E'; ctx.lineWidth = 2;
  for (let i = 1; i <= 5; i++) { const gy = y1 - (y1 - y0) * i / 5, gx = x0 + (x1 - x0) * i / 6; ctx.beginPath(); ctx.moveTo(x0, gy); ctx.lineTo(x1, gy); ctx.moveTo(gx, y0); ctx.lineTo(gx, y1); ctx.stroke(); }
  chalk([[x0, y0 - 20], [x0, y1], [x1 + 30, y1]], 'axes', { w: 5, c: '#E1DBCC', al: 0.95, amt: 0.6 });
  const R = RNG('eff', 'g'), E = [];
  for (let i = 0; i <= 40; i++) { const u = i / 40; E.push([x0 + 10 + (x1 - x0 - 30) * u, y1 - 8 - (y1 - y0 - 60) * Math.pow(u, 0.85) - (i % 4 === 0 ? 0 : R.r(0, 14))]); }
  const Eon = subPath(E, clamp(o.effort ?? 1));
  if (Eon.length > 1) {
    ctx.lineCap = 'round'; ctx.lineJoin = 'round';
    ctx.strokeStyle = 'rgba(222,176,109,0.25)'; ctx.lineWidth = 22; trace(Eon, false); ctx.stroke();
    ctx.strokeStyle = PAL.amber; ctx.lineWidth = 7; trace(Eon, false); ctx.stroke();
  }
  const vk = clamp(o.views ?? 0), vEnd = [x0 + 10 + (x1 - x0 - 30) * vk, y1 - 6 - (o.twitch ?? 0)];
  if (vk > 0) { ctx.strokeStyle = PAL.red; ctx.lineWidth = 7; ctx.lineCap = 'round'; ctx.beginPath(); ctx.moveTo(x0 + 10, y1 - 6); ctx.lineTo(vEnd[0] - 30, y1 - 6); ctx.lineTo(vEnd[0], vEnd[1]); ctx.stroke(); }
  ctx.restore();
  return { x0, x1, y0, y1, effortEnd: Eon[Eon.length - 1] ?? [x0, y1], viewsEnd: vEnd };
}
// end card art (the words are DOM): a wavy red underline wiping in, a few slow embers rising.
//  o: line {x0, x1, y, k}, embers (count)
function endCardArt(o = {}) {
  blank();
  const R = RNG('emb', 'e'), n = o.embers ?? 12;
  ctx.save();
  for (let i = 0; i < n; i++) { const bx = R.r(120, W - 120), by = R.r(LB + 80, H - LB - 40), sp = R.r(6, 14), y = LB + ((by - LB - TT * sp) % (H - 2 * LB) + (H - 2 * LB)) % (H - 2 * LB); ctx.globalAlpha = R.r(0.35, 0.75); ctx.fillStyle = PAL.floorGlow; ctx.beginPath(); ctx.arc(bx, y, R.r(1.6, 3), 0, TAU); ctx.fill(); }
  ctx.restore();
  const L = o.line; if (!L || (L.k ?? 1) <= 0) return;
  const P = []; for (let x = L.x0; x <= L.x1; x += 8) P.push([x, L.y + Math.sin((x - L.x0) * 0.018) * 5]);
  const Q = subPath(P, clamp(L.k ?? 1));
  ctx.save(); ctx.strokeStyle = PAL.red; ctx.lineWidth = 12; ctx.lineCap = 'round'; ctx.lineJoin = 'round'; trace(Q, false); ctx.stroke(); ctx.restore();
}
// a blanket fort: a blanket draped over two chair backs, one desk lamp inside. (x, y) = centre on the floor
function blanketBooth(x, y, s = 1) {
  const L = x - 280 * s, Rr = x + 280 * s, top = y - 330 * s;
  chalk([[L, y], [L, top]], 'bbL', { w: 5 }); chalk([[Rr, y], [Rr, top]], 'bbR', { w: 5 });
  ctx.save(); ctx.fillStyle = '#2D3243';
  ctx.beginPath(); ctx.moveTo(L - 40 * s, y); ctx.quadraticCurveTo(L - 30 * s, top + 60 * s, L, top);
  ctx.quadraticCurveTo(x, top + 70 * s, Rr, top); ctx.quadraticCurveTo(Rr + 30 * s, top + 60 * s, Rr + 40 * s, y); ctx.closePath(); ctx.fill(); ctx.restore();
  for (const fx of [-0.55, -0.15, 0.25, 0.62]) chalk([[x + fx * 280 * s, top + 40 * s], [x + fx * 300 * s, y - 10]], 'bbF' + fx, { w: 3, c: '#454C6A', al: 0.9 });   // drape folds
  chalk([[L - 40 * s, y], [L - 30 * s, top + 60 * s], [L, top], [x, top + 36 * s], [Rr, top], [Rr + 30 * s, top + 60 * s], [Rr + 40 * s, y]], 'bbE', { w: 5, c: '#7D86A8', al: 1 });
  const lx = x + 180 * s, ly = y;
  glowAt(lx - 60 * s, ly - 120 * s, 300 * s, PAL.amber, 0.45);
  chalk([[lx - 30 * s, ly], [lx + 30 * s, ly]], 'lmB', { w: 5 }); chalk([[lx, ly], [lx - 10 * s, ly - 110 * s]], 'lmN', { w: 4 });
  chalk([[lx - 50 * s, ly - 110 * s], [lx + 20 * s, ly - 140 * s], [lx + 10 * s, ly - 95 * s]], 'lmS', { closed: true, fill: '#3A3B43', w: 4 });
  return { lamp: [lx, ly - 110 * s] };
}
// the falling zero: a thick red 0 as tall as h, glowing. (x, y) = its bottom centre. o: squash (1 = round, <1 flattened), al
function bigZero(x, y, h, o = {}) {
  const sq = o.squash ?? 1, al = o.al ?? 1; if (al <= 0.01) return;
  glowAt(x, y - h * 0.5 * sq, h * 0.8, PAL.redD, 0.5 * al);
  ctx.save(); ctx.globalAlpha = al; ctx.translate(x, y); ctx.scale(1 + (1 - sq) * 0.5, sq);
  ctx.strokeStyle = PAL.red; ctx.lineWidth = 0.17 * h; ctx.shadowColor = PAL.red; ctx.shadowBlur = 0.08 * h;
  ctx.beginPath(); ctx.ellipse(0, -h / 2, 0.29 * h, 0.5 * h - 0.085 * h, 0, 0, TAU); ctx.stroke();
  ctx.restore();
}
// a laptop held open and turned tall like a phone, screen toward dir. (x, y) = centre, s = the holder's height
function heldLaptop(x, y, s, dir = 1) {
  const hh = 0.42 * s, t = 0.03 * s;
  glowAt(x - dir * 0.12 * s, y, 0.4 * s, PAL.screen, 0.35);
  chalk(rrectPts(x - t / 2, y - hh / 2, t, hh, 4), 'hlL', { closed: true, fill: '#4A4B55', w: 3 });
  ctx.save(); ctx.translate(x + dir * t * 0.7, y + hh / 2); ctx.rotate(dir * 0.5);
  chalk(rrectPts(-t / 2, -hh, t, hh, 4), 'hlB', { closed: true, fill: '#3A3B43', w: 3 }); ctx.restore();
  chalk([[x - dir * t * 0.6, y - hh / 2 + 6], [x - dir * t * 0.6, y + hh / 2 - 6]], 'hlS', { w: 4, c: '#E6EEFF', al: 1, amt: 0.3 });
}

const STYLE = {
  name: 'capsule',
  paper: '#070707',
  ones: true,
  post() {                                                        // vignette, then the letterbox bars
    ctx.save(); screen();
    const v = ctx.createRadialGradient(W / 2, H / 2, H * 0.35, W / 2, H / 2, W * 0.62);
    v.addColorStop(0, 'rgba(0,0,0,0)'); v.addColorStop(1, 'rgba(0,0,0,0.55)');
    ctx.fillStyle = v; ctx.fillRect(0, 0, W, H);
    ctx.fillStyle = '#000'; ctx.fillRect(0, 0, W, LB); ctx.fillRect(0, H - LB, W, LB);
    ctx.restore();
  },
};

// ---- house frame driver: what upstream kit/morph.js renderFrame does, minus eras and morphs
ctx = canvas.getContext('2d');
function frame(t, draw) {
  F = Math.round(t * FPS + 1e-6); B = Math.floor(F / 2);
  TT = (STYLE.ones ? F : B * 2) / FPS; if (TT < E0 - 1e-6) TT = E0;
  DEFER = null;
  ctx.setTransform(1, 0, 0, 1, 0, 0);
  if (TRANSPARENT) ctx.clearRect(0, 0, W, H); else fillAll(STYLE.paper);
  ctx.save(); draw(); ctx.restore();
  ctx.setTransform(1, 0, 0, 1, 0, 0); STYLE.post();
}
function setEra(t0) { E0 = t0; }
return { frame, setEra, W, H, FPS, SAFE, CX, HAND, mulberry32, hash, RNG, TAU, DEG, clamp, lerp, seg, past, dist, EZ, C, RAINBOW, MONO, ellipsePts, rrectPts, arcPts, xform, bbox, resample, pathLen, subPath, pointAt, wobble, trace, ink, paint, texture, hatch, pencil, stipple, grain, construct, cline, ruler, sparkBurst, burst, star4, rainbow, hexGrid, irisRim, irisHole, camera, screen, toScreen, fillAll, monoText, monoW, GLYPHS, handwrite, drawPencil, smooth, mod, asterisk, ev, popS, SPRING, springEase, springMove, springTrack, LX, LY, UNIT, PORTRAIT, WIDE, asset, drawAsset, PAL, LB, PIC_H, FLOOR, still, chalk, clearOf, glowAt, tube, SEAT_LEGS, STAND_LEGS, POSES, blendPose, walkPose, resolvePose, BODY_W, LEG_W, ARM_W, OL, capFace, creator, shadow, room, desk, hill, blank, screenClose, alarm, graph, endCardArt, blanketBooth, bigZero, heldLaptop, STYLE,
  get ctx() { return ctx; }, get F() { return F; }, get B() { return B; }, get TT() { return TT; }, get E0() { return E0; }, get DEFER() { return DEFER; }, get SPARK_AT() { return SPARK_AT; } };
};
})();
