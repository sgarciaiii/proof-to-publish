/* Whiteboard timeline: scene.js + the word clock + traced art -> the job list the renderer and the checks read.

   Solves: turning a scene written in the one-pen language (T cues, S verbs) into jobs placed in board px, with a
   camera, so the same list drives the build checks (checks.js) and the browser runtime.
   Does not cover: drawing anything (that is the runtime), colours (scenes name skin roles; the skin supplies the
   hex), or deciding whether a timeline is good (that is checks.js).
   Failure mode if misapplied: compiling against a stale words.json, so cues land on the wrong words. The Python
   build refuses a stale clock before this ever runs (clock.require_fresh).

   One file, two homes. Under Node it is a CommonJS module with a CLI (`node js/timeline.js <ep> --frame WxH --mode
   full|section --skin <skin.json>`); in a browser it is a plain <script> that sets window.WBTimeline. The compile
   core touches no DOM and no node: module; only the CLI at the bottom does, and only when run as a program.

   Board px are px at camera scale 1. A frame px is a board px after the camera: W/2 + s * (x - cam.x).
*/
(function (root, factory) {
  'use strict';
  const api = factory();
  if (typeof module === 'object' && module && module.exports) module.exports = api;
  else root.WBTimeline = api;
}(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  const ROLES = ['board', 'ink', 'problem', 'solution', 'highlight'];
  const DRAWING_KINDS = ['art', 'text', 'arrow', 'line', 'tick', 'cross', 'ring', 'drop', 'marks'];
  const PEN_KINDS = DRAWING_KINDS.concat('logo');          // everything the one hand does
  const MIN_DRAW = 0.25;                                   // s; nothing is drawn faster than a quarter second
  const LOGO_TIME = 0.5;                                   // s the hand takes to place a logo
  const PLATE_PAD = 0.12;                                  // a logo's plate reaches this share of the logo's height past it, on every side
  const DEFAULT_TAIL = 2.5;                                // s of held board after the last word
  const HOP_JOIN = 16;                                     // board px; stroke ends closer than this join without lifting the pen
  const HOP_MIN = 0.04;                                    // s; the shortest lift, so a hop is seen as a move and not as a jump
  const HOP_SPEED = 6000;                                  // board px/s the pen travels while lifted
  /* NATURAL_SPEED: board px/s the pen draws at when a scene gives no end time. A 1920 px board is crossed in 0.8 s,
     about two spoken words, and it is two thirds of checks.js LIMITS.speedWarn (3600), so a job left to its natural
     pace never trips the speed warning and still reads as brisk marker work rather than a slow crawl. */
  const NATURAL_SPEED = 2400;
  /* GAP: s between S.then jobs. Six frames at 30 fps: a visible beat for the pen to come off the board, and the time a
     HOP_SPEED lift needs to cross 1200 px, so the hand can reach most of a board's next drawing without rushing. */
  const GAP = 0.2;
  /* HAND_SPEED: board px/s the hand travels between two jobs, for a 1920-wide frame at camera scale 1 (it scales with
     the frame width, as the hand does). 2000 is about a metre a second over a metre-wide board: brisk, but a move the eye
     can follow, about 67 px a frame at 30 fps. S.then waits at least the distance from where the last job's pen lifted
     to where the next one's comes down, over this speed, before the chained job starts; the runtime's hand cruises at
     the same speed, so a chained job never makes it rush. HAND_ENTRY: the shortest time, in s, the hand takes to come
     in from off the frame to its first stroke, and the shortest trip the runtime ever times. */
  const HAND_SPEED = 2000;
  const HAND_ENTRY = 0.3;
  /* HOP_SHARE: lifts may use at most this share of a job; a job too short for its unhurried lifts squeezes them all
     by one factor. The pen then stays down at least 70% of the time, so the honest ink speed is at most 1 / 0.7 = 1.43x
     the job's plain average: a job averaging under about 2500 px/s cannot be pushed past the 3600 warning by its lifts. */
  const HOP_SHARE = 0.3;
  /* TIP_DT: s between the pen samples the checks judge (tipsOf). Three frames at 30 fps, at least three samples a job,
     so a camera move has to be shorter than a tenth of a second to slip between two samples unseen. */
  const TIP_DT = 0.1;
  const LIFT_FULL = 240;                                   // board px; a lift this long raises the pen all the way, shorter ones less
  const LIFT_LOW = 0.3;                                    // the least a long-enough lift raises the pen (0-1), so even a short hop shows
  /* LIFT_RISE: s a lift needs to reach full height. A quicker lift only gets part way up (its time / LIFT_RISE), so the
     height never changes by more than pi / (30 * LIFT_RISE) = 0.26 of full between two 30 fps frames. */
  const LIFT_RISE = 0.4;
  const LABEL_PX_PER_FONT_PX = 1.62;                       // Inter Bold label image height / font size; only for a label traced before labels.py wrote its size

  const CSS_NAMES = new Set(('aliceblue antiquewhite aqua aquamarine azure beige bisque black blanchedalmond blue blueviolet brown ' +
    'burlywood cadetblue chartreuse chocolate coral cornflowerblue cornsilk crimson cyan darkblue darkcyan darkgoldenrod darkgray ' +
    'darkgreen darkgrey darkkhaki darkmagenta darkolivegreen darkorange darkorchid darkred darksalmon darkseagreen darkslateblue ' +
    'darkslategray darkslategrey darkturquoise darkviolet deeppink deepskyblue dimgray dimgrey dodgerblue firebrick floralwhite ' +
    'forestgreen fuchsia gainsboro ghostwhite gold goldenrod gray green greenyellow grey honeydew hotpink indianred indigo ivory ' +
    'khaki lavender lavenderblush lawngreen lemonchiffon lightblue lightcoral lightcyan lightgoldenrodyellow lightgray lightgreen ' +
    'lightgrey lightpink lightsalmon lightseagreen lightskyblue lightslategray lightslategrey lightsteelblue lightyellow lime ' +
    'limegreen linen magenta maroon mediumaquamarine mediumblue mediumorchid mediumpurple mediumseagreen mediumslateblue ' +
    'mediumspringgreen mediumturquoise mediumvioletred midnightblue mintcream mistyrose moccasin navajowhite navy oldlace olive ' +
    'olivedrab orange orangered orchid palegoldenrod palegreen paleturquoise palevioletred papayawhip peachpuff peru pink plum ' +
    'powderblue purple rebeccapurple red rosybrown royalblue saddlebrown salmon sandybrown seagreen seashell sienna silver skyblue ' +
    'slateblue slategray slategrey snow springgreen steelblue tan teal thistle tomato turquoise violet wheat white whitesmoke ' +
    'yellow yellowgreen transparent currentcolor').split(' '));
  const CSS_COLOUR_FORM = /^(#[0-9a-f]{3,8}|(rgb|rgba|hsl|hsla|hwb|lab|lch|oklab|oklch|color)\()/i;

  class SceneError extends Error {}
  const fail = (msg) => { throw new SceneError(msg); };
  const q = (s) => JSON.stringify(String(s));
  const sec = (t) => `${t.toFixed(2)} s`;
  const clamp01 = (u) => Math.max(0, Math.min(1, u));
  const lerp = (a, b, u) => a + (b - a) * u;
  const isNum = (v) => typeof v === 'number' && Number.isFinite(v);
  const dist = (a, b) => Math.hypot(b[0] - a[0], b[1] - a[1]);

  // ---------------------------------------------------------------- the word clock

  /** Comparison key, the same as clock.norm in the Python builder: lower case, letters and digits only. */
  function wordKey(text) { return Array.from(String(text).toLowerCase()).filter((ch) => /[\p{L}\p{N}]/u.test(ch)).join(''); }

  function editDistance(a, b) {
    let prev = Array.from({ length: b.length + 1 }, (_, j) => j);
    for (let i = 1; i <= a.length; i++) {
      const cur = [i];
      for (let j = 1; j <= b.length; j++) cur[j] = Math.min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
      prev = cur;
    }
    return prev[b.length];
  }

  /** options(o, allowed, ctx): the option object, or a clear error for a non-object or an unknown key (a typo). */
  function options(o, allowed, ctx) {
    if (o === undefined) return {};
    if (o === null || typeof o !== 'object' || Array.isArray(o)) {
      fail(`${ctx}: options must be an object like {${allowed[0]}: ...}. Fix: pass {${allowed.join(', ')}} only.`);
    }
    for (const k of Object.keys(o)) {
      if (!allowed.includes(k)) fail(`${ctx}: unknown option ${q(k)}. Options are ${allowed.join(', ')}.`);
    }
    return o;
  }

  /** makeClock(words) -> {T, end}. T(phrase, {n, after}) is a phrase's start, T.end(phrase?, {n, after}) its end. */
  function makeClock(words) {
    if (!Array.isArray(words) || !words.length) {
      fail('compile: the word clock (build/words.json) has no words in it, so no T() cue can be placed. Fix: run the timeline step on a voice track that has speech.');
    }
    // The heard sequence: only words that keep at least one letter or digit, so a stray "—" cannot split a phrase.
    const heard = [];
    words.forEach((w, i) => {
      if (!w || !isNum(w.t0) || !isNum(w.t1)) fail(`compile: word ${i} of the word clock has no t0/t1 in seconds (${JSON.stringify(w)}). Fix: run the timeline step again to rebuild build/words.json.`);
      const key = wordKey(w.w);
      if (key) heard.push({ key, text: String(w.w), t0: w.t0, t1: w.t1 });
    });
    const at = new Map();                                    // key -> every position in `heard` where it was said
    heard.forEach((h, i) => { if (!at.has(h.key)) at.set(h.key, []); at.get(h.key).push(i); });
    const narrationEnd = Math.max(...words.map((w) => w.t1));
    const times = (list) => list.map((o) => sec(o.t0)).join(', ');

    /** Every place the keys are said back to back: [{t0, t1}], in time order. */
    function occurrences(keys) {
      const starts = at.get(keys[0]) || [];
      const found = [];
      for (const i of starts) {
        let k = 1;
        while (k < keys.length && i + k < heard.length && heard[i + k].key === keys[k]) k++;
        if (k === keys.length) found.push({ t0: heard[i].t0, t1: heard[i + keys.length - 1].t1 });
      }
      return found;
    }

    function explainMissing(call, phrase, keys) {
      const unheard = keys.filter((k) => !at.has(k));
      if (!unheard.length) {
        fail(`${call}: each word of ${q(phrase)} is in the narration, but never one straight after the other. Fix: cue on a shorter part of the phrase, or check the order the words were actually spoken in (build/words.json).`);
      }
      const word = unheard[0];
      const near = [...at.keys()]
        .map((k) => ({ k, cost: editDistance(word, k) }))
        .filter((c) => c.cost <= Math.ceil(word.length / 2))
        .sort((a, b) => a.cost - b.cost || heard[at.get(a.k)[0]].t0 - heard[at.get(b.k)[0]].t0)
        .slice(0, 3)
        .map((c) => { const h = heard[at.get(c.k)[0]]; return `${q(h.text)} (${sec(h.t0)})`; });
      const others = unheard.length > 1 ? ` (${unheard.slice(1).map(q).join(', ')} ${unheard.length > 2 ? 'are' : 'is'} missing too)` : '';
      const hint = near.length ? `The closest heard words: ${near.join(', ')}.` : 'Nothing in the narration is spelled anything like it.';
      fail(`${call}: the word ${q(word)}${others} never occurs in the narration, so ${q(phrase)} cannot be found. ${hint} Fix: spell the cue the way it was heard (see build/words.json), or re-run the timeline step if the voice changed.`);
    }

    /** The occurrence a cue means, with its whole argument check. */
    function choose(phrase, o, name) {
      o = options(o, ['n', 'after'], name);
      const call = `${name}(${q(phrase)})`;
      const keys = typeof phrase === 'string' ? phrase.split(/\s+/).map(wordKey).filter(Boolean) : [];
      if (!keys.length) fail(`${name}: no words to listen for (got ${JSON.stringify(phrase)}). Fix: pass the word or words the cue waits for, e.g. ${name}('camera').`);
      if (o.n !== undefined && (!Number.isInteger(o.n) || o.n < 1)) fail(`${call}: n counts from 1 (the first time it is said), got ${JSON.stringify(o.n)}. Fix: use {n: 1} for the first time, {n: 2} for the second.`);
      if (o.after !== undefined && !isNum(o.after)) fail(`${call}: after takes a time in seconds, got ${JSON.stringify(o.after)}. Fix: pass a number such as {after: 12.5}, or another cue, {after: T('door')}.`);
      const all = occurrences(keys);
      if (!all.length) explainMissing(call, phrase, keys);
      const pool = o.after === undefined ? all : all.filter((x) => x.t0 >= o.after - 1e-9);
      const scope = o.after === undefined ? '' : ` at or after ${sec(o.after)}`;
      if (!pool.length) fail(`${call}: nothing matches${scope}; ${q(phrase)} is said only at ${times(all)}. Fix: lower after, or leave it out.`);
      if (o.n !== undefined) {
        if (o.n > pool.length) fail(`${call}: asked for time ${o.n}, but${scope ? scope + ',' : ''} ${q(phrase)} is said ${pool.length === 1 ? 'once' : `${pool.length} times`} (${times(pool)}). Fix: pick n from 1 to ${pool.length}.`);
        return pool[o.n - 1];
      }
      if (pool.length > 1 && o.after === undefined) {
        fail(`${call}: ${q(phrase)} comes up ${pool.length} times, at ${times(pool)}, so the cue could mean any of them. Fix: choose one with {n: 1..${pool.length}}, or narrow the search with {after: <seconds>}.`);
      }
      return pool[0];
    }

    const T = (phrase, o) => choose(phrase, o, 'T').t0;
    T.end = (phrase, o) => (phrase === undefined && o === undefined ? narrationEnd : choose(phrase, o, 'T.end').t1);
    return { T, end: narrationEnd };
  }

  // ---------------------------------------------------------------- the camera

  /** Camera moves, u from 0 to 1. Every curve starts at 0 and lands exactly on 1. */
  const CAM_CURVES = {
    inOut: (u) => (1 - Math.cos(Math.PI * u)) / 2,
    linear: (u) => u,
    out: (u) => Math.sin((Math.PI / 2) * u),
    in: (u) => 1 - Math.cos((Math.PI / 2) * u),
  };

  /** The view at t: {x, y, s}. The newest move that has started decides, from wherever it started. */
  function camAt(cams, t) {
    let current = cams[0];
    for (const move of cams) { if (move.t <= t) current = move; }
    const { from, x, y, s, dur, ease } = current;
    const elapsed = t - current.t;
    if (!(dur > 0) || elapsed >= dur) return { x, y, s };
    const share = CAM_CURVES[ease](Math.max(0, elapsed) / dur);
    return { x: from.x + (x - from.x) * share, y: from.y + (y - from.y) * share, s: from.s + (s - from.s) * share };
  }

  /** The board-to-screen mapping for one view and frame, as a scale and two offsets: screen = scale * board + offset. */
  function boardToScreen(cam, frameW, frameH) {
    return { scale: cam.s, dx: frameW / 2 - cam.s * cam.x, dy: frameH / 2 - cam.s * cam.y };
  }

  function buildCams(view, keys) {
    const cams = [{ t: 0, x: view.x, y: view.y, s: view.s, dur: 0, ease: 'linear', from: { x: view.x, y: view.y, s: view.s } }];
    const ordered = keys.map((k, i) => ({ k, i })).sort((a, b) => a.k.t - b.k.t || a.i - b.i).map((e) => e.k);
    for (const k of ordered) cams.push({ ...k, from: camAt(cams, k.t) });   // a move that starts mid-flight starts from there
    return cams;
  }

  // ---------------------------------------------------------------- geometry

  const polyLen = (pts) => { let s = 0; for (let i = 1; i < pts.length; i++) s += dist(pts[i - 1], pts[i]); return s; };

  /** [x0, y0, x1, y1] of every point, grown by `half`. */
  function inkBox(strokes, half) {
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    for (const s of strokes) for (const p of s) {
      if (p[0] < x0) x0 = p[0]; if (p[0] > x1) x1 = p[0];
      if (p[1] < y0) y0 = p[1]; if (p[1] > y1) y1 = p[1];
    }
    return [x0 - half, y0 - half, x1 + half, y1 + half];
  }

  // ---------------------------------------------------------------- the pen-time model

  /* The one model of where the pen is and when: the speed check, the tips the checks judge and the
     runtime's drawing all read it, so they cannot disagree. A job is draw segments at one speed separated
     by lifted hops, ending exactly at t1. Paths are in the caller's coordinates; k converts them to board px. */

  function pathOf(pts) {
    const cum = [0];
    for (let i = 1; i < pts.length; i++) cum.push(cum[i - 1] + dist(pts[i - 1], pts[i]));
    return { pts, cum, len: cum[cum.length - 1] };
  }

  function pointOn(path, d) {
    const { pts, cum } = path;
    if (d <= 0) return pts[0];
    if (d >= path.len) return pts[pts.length - 1];
    let lo = 1, hi = pts.length - 1;
    while (lo < hi) { const m = (lo + hi) >> 1; if (cum[m] < d) lo = m + 1; else hi = m; }
    const u = (d - cum[lo - 1]) / ((cum[lo] - cum[lo - 1]) || 1);
    return [lerp(pts[lo - 1][0], pts[lo][0], u), lerp(pts[lo - 1][1], pts[lo][1], u)];
  }

  /* How a job spends its time: the paths in order, each drawn at the job's one ink speed, with a lift before any path
     whose start is more than HOP_JOIN board px from the last path's end. A join (a gap of HOP_JOIN or less) takes no
     time: the pen steps across at most 16 px, under what it inks in a single 30 fps frame at any normal speed. */

  /** The lift before each path, or null: [{from, to, gap (board px), want (s, unhurried)} | null]. */
  function liftsOf(paths, k) {
    return paths.map((p, i) => {
      if (i === 0) return null;
      const prev = paths[i - 1].pts, from = prev[prev.length - 1], to = p.pts[0];
      const gap = dist(from, to) * k;
      return gap > HOP_JOIN ? { from, to, gap, want: Math.max(HOP_MIN, gap / HOP_SPEED) } : null;
    });
  }
  const wantedLift = (paths, k) => liftsOf(paths, k).reduce((a, h) => a + (h ? h.want : 0), 0);

  /** The shortest job, in s, that draws `ink` board px at `speed` when its lifts want `want` s unhurried. The pen time
   *  is span - min(want, HOP_SHARE * span); this inverts that. */
  function spanFor(ink, want, speed) {
    const pen = ink / speed;
    return Math.min(pen + want, pen / (1 - HOP_SHARE));
  }

  /** u from 0 to 1 with no speed at either end: the hand leaves and lands softly. */
  const settle = (u) => u * u * u * (u * (6 * u - 15) + 10);

  /** penPlan(paths, k, t0, t1) -> {segs, hop_time, hop_wanted}: the job's time, spent. Speed is judged without hop_time; hop_wanted is the unhurried hop time. */
  function penPlan(paths, k, t0, t1) {
    const span = Math.max(0, t1 - t0);
    const lifts = liftsOf(paths, k);
    const want = lifts.reduce((a, h) => a + (h ? h.want : 0), 0);
    const liftTime = Math.min(want, HOP_SHARE * span);
    const squeeze = want > 0 ? liftTime / want : 0;
    const ink = paths.reduce((a, p) => a + p.len, 0);
    const inkTime = span - liftTime;
    const segs = [];
    let t = t0, d = 0;
    paths.forEach((p, i) => {
      const h = lifts[i];
      if (h) {
        const dt = h.want * squeeze;
        const high = LIFT_LOW + (1 - LIFT_LOW) * Math.min(1, h.gap / LIFT_FULL);
        segs.push({ up: true, t0: t, t1: t + dt, from: h.from, to: h.to, d, peak: Math.min(high, dt / LIFT_RISE) });
        t += dt;
      }
      const dt = inkTime * (ink > 0 ? p.len / ink : 1 / paths.length);   // all-dot jobs share the time evenly
      segs.push({ up: false, t0: t, t1: t + dt, path: p, d });
      t += dt; d += p.len;
    });
    if (segs.length) segs[segs.length - 1].t1 = t1;          // float sums land exactly on t1
    return { segs, hop_time: liftTime, hop_wanted: want, t0, t1, ink };
  }

  /** penAt(plan, t) -> {d, x, y, lift}: ink so far and the pen tip in the caller's units, lift 0 (down) .. 1 (fully up). */
  function penAt(plan, t) {
    const segs = plan.segs;
    if (!segs.length) return { d: 0, x: 0, y: 0, lift: 0 };
    if (t <= segs[0].t0) {
      const p = segs[0].up ? segs[0].from : segs[0].path.pts[0];
      return { d: 0, x: p[0], y: p[1], lift: 0 };
    }
    const last = segs[segs.length - 1];
    if (t >= plan.t1) {
      const pts = last.path.pts, p = pts[pts.length - 1];
      return { d: plan.ink, x: p[0], y: p[1], lift: 0 };
    }
    let lo = 0, hi = segs.length - 1;                        // the last segment that has begun
    while (lo < hi) { const m = (lo + hi + 1) >> 1; if (segs[m].t0 <= t) lo = m; else hi = m - 1; }
    const s = segs[lo];
    const u = s.t1 > s.t0 ? clamp01((t - s.t0) / (s.t1 - s.t0)) : 1;
    if (s.up) {
      const e = settle(u), rise = Math.sin(Math.PI * u);
      return { d: s.d, x: lerp(s.from[0], s.to[0], e), y: lerp(s.from[1], s.to[1], e), lift: s.peak * rise * rise };
    }
    const q = pointOn(s.path, u * s.path.len);
    return { d: s.d + u * s.path.len, x: q[0], y: q[1], lift: 0 };
  }

  /** tipsOf(plan, k, ox, oy, t0, t1) -> [[t, x, y], ...]: the pen every TIP_DT s or closer (at least three samples), in board px. */
  function tipsOf(plan, k, ox, oy, t0, t1) {
    const n = Math.max(2, Math.ceil((t1 - t0) / TIP_DT - 1e-9));
    const out = [];
    for (let i = 0; i <= n; i++) {
      const t = i === n ? t1 : t0 + (t1 - t0) * i / n, p = penAt(plan, t);
      out.push([t, ox + k * p.x, oy + k * p.y]);
    }
    return out;
  }

  // ---------------------------------------------------------------- hand-drawn marks

  /* A mark's unevenness comes from its id alone: seedOf hashes the id (FNV-1a), and noiseOf turns that into a fixed
     stream of numbers (xorshift32), so a rebuild draws the identical line and Math.random is never used. */

  function seedOf(id) {
    let h = 0x811c9dc5;
    for (const ch of String(id)) { h ^= ch.codePointAt(0); h = Math.imul(h, 0x01000193) >>> 0; }
    return h || 1;
  }
  function noiseOf(seed) {
    let x = seed >>> 0 || 1;
    return () => { x ^= x << 13; x >>>= 0; x ^= x >>> 17; x ^= x << 5; x >>>= 0; return x / 4294967296; };   // 0..1
  }

  const STROKE_STEP = 10;      // board px between the points of a hand-drawn stroke
  const WANDER_KNOT = 70;      // board px between the random knots the sideways wander passes through
  const WANDER_SHARE = 0.008;  // the wander's size as a share of the stroke's length...
  const WANDER_MIN = 0.5, WANDER_MAX = 2.6;   // ...held between these, in board px
  const BOW_SHARE = 0.015;     // a stroke bows by up to this share of its length, one way or the other...
  const BOW_MAX = 7;           // ...and never more than this, in board px
  const RAMP = 0.18;           // share of the stroke at each end over which the unevenness fades in and out

  /* The tick, in units of its size, valley at the origin. A quick tick by hand is lopsided: the lead-in is about a
     third of the size, dropping a little under 45 degrees, and the flick is about two and a half times as long and
     steeper. Each heading moves by up to degSpread degrees and each length by up to lenSpread of itself, per id.
     shortBelly and longSag are the arms' bows as a share of their length (bowed()'s bend: + is to the right of travel). */
  const TICK_SHAPE = { downDeg: 46, upDeg: 57, degSpread: 4, short: 0.33, long: 0.86, lenSpread: 0.06, shortBelly: 0.07, longSag: 0.05 };
  /* The ring. startFrom..startTo: where the pen sets down, in radians on the ellipse (screen y down, so these sit on the
     upper right); overshoot: how far past the start it runs, as a share of one loop's length (8-14% is roughly 30-50
     degrees); drift: how far the centre slides over the trace, as a share of the mean radius, never under driftMinPx,
     aimed across the stroke where the run-on passes the start (driftTilt: radians it may lean off square), so the
     run-on lies beside the start instead of on it; breath: how much the radius swells and eases, as a share;
     breathRate: waves per radian of travel, kept under one so the wave never repeats inside a loop; samples: points
     per loop before handStroke evens them out. */
  const RING = { startFrom: -1.45, startTo: -0.55, overshoot: [0.08, 0.14], drift: [0.045, 0.075], driftMinPx: 7,
    driftTilt: 0.35, breath: 0.02, breathRate: [0.45, 0.8], samples: 360 };
  /* The drop. width: the half-width factor (the widest point is about 0.77 of it, so 0.40 gives a drop about 0.62 of
     its height across); lean: how much wider one side may be than the other, per id; samples: points round the curve. */
  const DROP = { width: 0.40, lean: 0.05, samples: 120 };

  /** Even points along a polyline, every `step` px or closer; the first and last points are kept exactly. */
  function resample(pts, step) {
    const path = pathOf(pts);
    const n = Math.max(1, Math.ceil(path.len / step));
    const out = [];
    for (let i = 0; i <= n; i++) out.push(i === n ? pts[pts.length - 1] : pointOn(path, path.len * i / n));
    return out;
  }

  /** handStroke(pts, id, rough) -> the stroke as a hand draws it: resampled, bowed a little and wandering sideways
   *  through smooth random knots, all of it fading to nothing at both ends, so it starts and ends exactly at pts'
   *  first and last points. rough scales the unevenness (1 = normal). */
  function handStroke(pts, id, rough) {
    const r = rough === undefined ? 1 : rough;
    const line = resample(pts, STROKE_STEP);
    const path = pathOf(line), L = path.len;
    if (L === 0 || r === 0) return line;
    const rnd = noiseOf(seedOf(id));
    const amp = r * Math.max(WANDER_MIN, Math.min(WANDER_MAX, WANDER_SHARE * L));
    const bow = r * (rnd() * 2 - 1) * Math.min(BOW_MAX, BOW_SHARE * L);
    const knots = Array.from({ length: Math.ceil(L / WANDER_KNOT) + 2 }, () => rnd() * 2 - 1);
    const wander = (s) => {                                  // smooth (cosine-blended) value noise along the stroke
      const f = s / WANDER_KNOT, i = Math.floor(f), w = (1 - Math.cos(Math.PI * (f - i))) / 2;
      return lerp(knots[i], knots[i + 1], w);
    };
    return line.map((p, i) => {
      if (i === 0 || i === line.length - 1) return p;
      const s = path.cum[i], u = s / L;
      const fade = settle(clamp01(Math.min(u, 1 - u) / RAMP));
      const off = fade * amp * wander(s) + bow * 4 * u * (1 - u);
      const a = line[i - 1], b = line[i + 1], len = dist(a, b) || 1;
      const nx = -(b[1] - a[1]) / len, ny = (b[0] - a[0]) / len;   // the local sideways direction
      return [p[0] + nx * off, p[1] + ny * off];
    });
  }

  /** A straight or bowed path from p0 to p1. bend is the bulge as a share of the length: positive bulges to the right
   *  of the direction of travel (on screen, y down), negative to the left. */
  function bowed(p0, p1, bend) {
    const L = dist(p0, p1);
    if (!bend || L === 0) return [p0, p1];
    const nx = -(p1[1] - p0[1]) / L, ny = (p1[0] - p0[0]) / L;
    const c = [(p0[0] + p1[0]) / 2 + nx * 2 * bend * L, (p0[1] + p1[1]) / 2 + ny * 2 * bend * L];   // quadratic control point
    const n = Math.max(8, Math.ceil(L / STROKE_STEP));
    return Array.from({ length: n + 1 }, (_, i) => {
      const u = i / n, v = 1 - u;
      return i === n ? p1 : [v * v * p0[0] + 2 * u * v * c[0] + u * u * p1[0], v * v * p0[1] + 2 * u * v * c[1] + u * u * p1[1]];
    });
  }

  // ---------------------------------------------------------------- scene colour arguments

  function colourRole(value, roles, ctx) {
    if (value === undefined) return 'ink';
    if (typeof value !== 'string') fail(`${ctx}: colour must be a role name (${roles.join(', ')}), got ${JSON.stringify(value)}. Fix: pass a role such as {color: 'problem'}.`);
    if (roles.includes(value)) return value;
    if (CSS_COLOUR_FORM.test(value) || CSS_NAMES.has(value.toLowerCase())) {
      fail(`${ctx}: colour ${q(value)} is a hex or CSS colour. Scenes name skin roles only (${roles.join(', ')}), so each channel's skin can recolour them. Fix: use a role, e.g. {color: 'problem'}.`);
    }
    fail(`${ctx}: unknown colour role ${q(value)}. This skin names ${roles.join(', ')}. Fix: use one of them.`);
  }

  // ---------------------------------------------------------------- compile

  const MARK_OPTIONS = ['color', 'w'];

  /**
   * compile(sceneSource, {words, drawings, labels, logos, frame: {w, h}, mode, skin, dur}) -> {jobs, cams, dur, frame, mode, skin}
   * dur, when given, is the film's length, in place of the last word plus S.hold.
   *
   * drawings and labels map an id to its traced dict. logos maps a file name to {w, h} (or is a function file -> {w, h}).
   * Throws an Error whose message states the cause and the fix; everything it returns is plain JSON.
   *
   * Scene globals: T(phrase, {n, after}), T.end(phrase?, ...), and S with art, text, line, arrow, tick, cross, ring, drop,
   * marks (declare), draw, then (schedule), logo, subscribe (placed), overlapOK, hold, view, cam. Nothing else is in scope.
   *
   * jobs[] is sorted by t0. Every job has kind, id, t0, t1, bbox ([x0, y0, x1, y1] of the ink in board px, null for
   * subscribe), pts_len (pen travel in board px), role (a skin role, null for logo and subscribe), group (null for
   * marks and subscribe), overlapOK (ids it may overlap, '*' for any), tips (the pen every TIP_DT s or closer, [[t, x, y]]),
   * hop_time (s of the job spent with the pen lifted) and hop_wanted (s it would take unhurried).
   * Beyond that:  art  src, x, y, scale, fill_role   text  src, x, y, scale, size (font px on the board)
   *               marks  strokes ([[ [x, y], ... ]] in board px), width   logo  asset, x, y, w, h, plate
   * A logo's plate is null, or {x, y, w, h, r} in board px (a flat rounded rectangle in the skin's ink, drawn behind the
   * logo, which keeps its own colours); the logo's bbox then includes the plate.
   * art and text point at their traced dict by `src`; the renderer places it at (x, y) scaled by `scale`.
   * cams[0] is the starting view; every later entry is a move {t, x, y, s, dur, ease, from}. Use camAt(cams, t).
   */
  function compile(sceneSource, opts) {
    opts = opts || {};
    const frame = opts.frame;
    if (!frame || !isNum(frame.w) || !isNum(frame.h) || frame.w <= 0 || frame.h <= 0) {
      fail('compile: frame must be {w, h} in px, e.g. {w: 1920, h: 1080}. Fix: pass the film\'s frame size.');
    }
    const mode = opts.mode === undefined ? 'full' : opts.mode;
    if (mode !== 'full' && mode !== 'section') fail(`compile: mode must be "full" or "section", got ${q(mode)}. Fix: pass one of them.`);
    if (opts.dur !== undefined && (!isNum(opts.dur) || opts.dur <= 0)) fail(`compile: dur must be seconds above 0, got ${JSON.stringify(opts.dur)}. Fix: pass the length of the voice track.`);
    const skin = opts.skin || {};
    const missingRoles = ROLES.filter((r) => typeof skin[r] !== 'string');
    if (missingRoles.length) fail(`compile: the skin is missing colour role(s): ${missingRoles.join(', ')}. Fix: pass a skin loaded from skins/<slug>.json.`);
    const roles = ROLES.slice();
    const drawings = opts.drawings || {};
    const labels = opts.labels || {};
    const logoSize = typeof opts.logos === 'function' ? opts.logos : (f) => (opts.logos || {})[f];
    const clock = makeClock(opts.words);

    const items = new Map();       // id -> item; an item is declared by S.art/S.text/a mark verb and drawn by S.draw/S.then
    const jobs = [];
    const overlapCalls = [];
    const camKeys = [];
    let view = { x: frame.w / 2, y: frame.h / 2, s: 1 };
    let tail = DEFAULT_TAIL;
    let penEnd = 0;
    let lastJob = null;            // the pen job that finishes last so far: S.then's hand starts from its last tip
    let subscribeJob = null;

    function declare(item, ctx) {
      if (typeof item.id !== 'string' || !item.id) fail(`${ctx}: the id must be a non-empty string. Fix: name the item, e.g. 'car'.`);
      if (items.has(item.id)) fail(`${ctx}: item ${q(item.id)} is already on the board. Fix: ${item.kind === 'logo' ? `pass {id: '<another id>'} to place the same logo again` : 'give it a different id (use {from} to reuse a traced drawing)'}.`);
      item.job = null;
      items.set(item.id, item);
      return item;
    }

    function groupOf(o, id, ctx) {
      if (o.group === undefined) return id;
      if (typeof o.group !== 'string' || !o.group) fail(`${ctx}: group must be a name like 'camera'. Fix: pass a non-empty string.`);
      return o.group;
    }

    function traced(kind, src, ctx) {
      const art = kind === 'art';
      const mine = art ? drawings : labels, other = art ? labels : drawings;
      const noun = art ? 'drawing' : 'label', otherNoun = art ? 'label' : 'drawing';
      const d = mine[src];
      if (d) {
        if (!Array.isArray(d.strokes) || !d.strokes.length || !(d.w > 0) || !(d.h > 0) ||
            d.strokes.some((s) => !Array.isArray(s) || !s.length)) {
          fail(`${ctx}: traced ${noun} ${q(src)} has no strokes or no size. Fix: run the trace step again.`);
        }
        if (d.fill_role != null && !roles.includes(d.fill_role)) {
          fail(`${ctx}: traced ${noun} ${q(src)} has fill_role ${q(d.fill_role)}, which this skin does not name (${roles.join(', ')}). Fix: re-trace it with one of those roles.`);
        }
        return d;
      }
      if (other[src]) fail(`${ctx}: ${q(src)} is a ${otherNoun}, not a ${noun}. Fix: use S.${art ? 'text' : 'art'} for it.`);
      fail(`${ctx}: no traced ${noun} ${q(src)}. Traced ${noun}s: ${Object.keys(mine).join(', ') || 'none'}. Fix: run the trace step for it, or point {from: '<traced id>'} at one that exists.`);
    }

    /** Scale from w, h, scale (art) or size, w, scale (text); 1 when none is given. */
    function scaleOf(o, ctx, img, names, fontPx) {
      const given = names.filter((n) => o[n] !== undefined);
      if (given.length > 1) fail(`${ctx}: ${given.join(' and ')} both set the size. Fix: pass only one of ${names.join(', ')}.`);
      if (!given.length) return 1;
      const v = o[given[0]];
      if (!isNum(v) || v <= 0) fail(`${ctx}: ${given[0]} must be a number above 0, got ${JSON.stringify(v)}. Fix: pass the size in board px.`);
      if (given[0] === 'w') return v / img.w;
      if (given[0] === 'h') return v / img.h;
      if (given[0] === 'size') return v / fontPx;
      return v;
    }

    function positionOf(o, ctx, w, h) {
      const xs = ['x', 'cx'].filter((n) => o[n] !== undefined), ys = ['y', 'cy'].filter((n) => o[n] !== undefined);
      if (xs.length !== 1) fail(`${ctx}: give the horizontal position as exactly one of x (left edge) or cx (centre). Fix: add one of them.`);
      if (ys.length !== 1) fail(`${ctx}: give the vertical position as exactly one of y (top edge) or cy (centre). Fix: add one of them.`);
      for (const n of [xs[0], ys[0]]) if (!isNum(o[n])) fail(`${ctx}: ${n} must be a number in board px, got ${JSON.stringify(o[n])}. Fix: pass a number.`);
      return [o.x !== undefined ? o.x : o.cx - w / 2, o.y !== undefined ? o.y : o.cy - h / 2];
    }

    function placeTraced(kind, id, o, allowed, sizeNames, ctx) {
      o = options(o, allowed, ctx);
      const src = o.from === undefined ? id : o.from;
      const img = traced(kind, src, ctx);
      const labelPx = kind === 'text' ? (img.size > 0 ? img.size : img.h / LABEL_PX_PER_FONT_PX) : 0;
      const k = scaleOf(o, ctx, img, sizeNames, labelPx);
      const [x, y] = positionOf(o, ctx, img.w * k, img.h * k);
      const srcStrokes = img.scribble && img.scribble.length ? img.strokes.concat([img.scribble]) : img.strokes;
      const board = srcStrokes.map((s) => s.map((p) => [x + p[0] * k, y + p[1] * k]));
      const box = inkBox(board, (img.pen_width || 0) / 2 * k);
      const bbox = [Math.max(box[0], x), Math.max(box[1], y), Math.min(box[2], x + img.w * k), Math.min(box[3], y + img.h * k)];
      const item = {
        kind, id, src, x, y, scale: k, board, bbox, paths: srcStrokes.map(pathOf), k, ox: x, oy: y,
        pts_len: srcStrokes.reduce((a, s) => a + polyLen(s), 0) * k,
        role: 'ink', fill_role: img.fill_role || null, group: groupOf(o, id, ctx),
      };
      if (kind === 'text') {
        item.role = colourRole(o.color, roles, ctx);
        item.size = o.size !== undefined ? o.size : labelPx * k;     // the font size asked for comes back exactly
      }
      return declare(item, ctx);
    }

    function mark(kind, id, strokes, o, widthDefault, ctx) {
      const w = o.w === undefined ? widthDefault : o.w;
      if (!isNum(w) || w <= 0) fail(`${ctx}: w must be a pen width above 0, got ${JSON.stringify(w)}. Fix: pass the width in board px.`);
      const role = colourRole(o.color, roles, ctx);
      const board = strokes.map((s) => s.map((p) => [+p[0].toFixed(2), +p[1].toFixed(2)]));
      return declare({
        kind, id, board, strokes: board, width: w, role, group: null, fill_role: null, paths: board.map(pathOf), k: 1, ox: 0, oy: 0,
        bbox: inkBox(board, w / 2), pts_len: board.reduce((a, s) => a + polyLen(s), 0),
      }, ctx);
    }

    function point(p, ctx, what) {
      if (!Array.isArray(p) || p.length < 2 || !isNum(p[0]) || !isNum(p[1])) fail(`${ctx}: ${what} must be a point [x, y] in board px, got ${JSON.stringify(p)}. Fix: pass two numbers.`);
      return [p[0], p[1]];
    }
    function number(v, ctx, what, positive) {
      if (!isNum(v) || (positive && v <= 0)) fail(`${ctx}: ${what} must be a number${positive ? ' above 0' : ''}, got ${JSON.stringify(v)}. Fix: pass a number.`);
      return v;
    }

    function schedule(item, t0, t1, ctx) {
      if (item.job) fail(`${ctx}: ${q(item.id)} is already drawn at ${sec(item.job.t0)}. Fix: each item is drawn once; declare another item (use {from} to reuse a drawing) to draw it again.`);
      number(t0, ctx, 't0');
      if (t1 === undefined) {                                  // natural pace: ink at NATURAL_SPEED, the lifts' time on top
        t1 = t0 + Math.max(MIN_DRAW, spanFor(item.pts_len, wantedLift(item.paths, item.k), NATURAL_SPEED));
      }
      number(t1, ctx, 't1');
      if (t1 === t0) fail(`${ctx}: ${q(item.id)} has no time (it starts and ends at ${sec(t0)}). Fix: give it a window, e.g. S.draw(id, t0, t0 + 1).`);
      if (t1 < t0) fail(`${ctx}: ${q(item.id)} ends at ${sec(t1)}, before it starts at ${sec(t0)}. Fix: swap them, or check the T() cues.`);
      const job = {
        kind: item.kind, id: item.id, t0, t1, bbox: item.bbox.slice(), pts_len: item.pts_len,
        role: item.role, group: item.group, overlapOK: [],
      };
      if (item.kind === 'art' || item.kind === 'text') Object.assign(job, { src: item.src, x: item.x, y: item.y, scale: item.scale, fill_role: item.fill_role });
      if (item.kind === 'text') job.size = item.size;
      if (!(item.kind === 'art' || item.kind === 'text')) Object.assign(job, { strokes: item.strokes, width: item.width });
      const plan = penPlan(item.paths, item.k, t0, t1);
      job.tips = tipsOf(plan, item.k, item.ox, item.oy, t0, t1);
      job.hop_time = +plan.hop_time.toFixed(4);
      job.hop_wanted = +plan.hop_wanted.toFixed(4);
      item.job = job;
      jobs.push(job);
      if (t1 >= penEnd) lastJob = job;
      penEnd = Math.max(penEnd, t1);
      return { t0, t1 };
    }

    function lookup(id, ctx) {
      const item = items.get(id);
      if (!item) fail(`${ctx}: nothing called ${q(id)} is on the board. Fix: declare it first with S.art, S.text, S.arrow, S.line, S.tick, S.cross, S.ring, S.drop or S.marks.`);
      return item;
    }

    // ---- the scene's S
    const S = {};
    S.art = (id, o) => placeTraced('art', id, o, ['from', 'x', 'y', 'cx', 'cy', 'w', 'h', 'scale', 'group'], ['w', 'h', 'scale'], `S.art(${q(id)})`);
    S.text = (id, o) => placeTraced('text', id, o, ['from', 'x', 'y', 'cx', 'cy', 'size', 'w', 'scale', 'color', 'group'], ['size', 'w', 'scale'], `S.text(${q(id)})`);

    const bendOf = (o, ctx) => (o.bend === undefined ? 0 : number(o.bend, ctx, 'bend'));

    S.line = (id, p0, p1, o) => {
      const ctx = `S.line(${q(id)})`; o = options(o, MARK_OPTIONS.concat('bend'), ctx);
      const path = bowed(point(p0, ctx, 'p0'), point(p1, ctx, 'p1'), bendOf(o, ctx));
      return mark('line', id, [handStroke(path, id)], o, 8, ctx);
    };

    /* An arrow is the shaft from p0 to p1, then the head as one caret stroke: from one barb's tip in to the point and
       out to the other, the way a hand draws it. The head points along the shaft's last stretch, so a bent arrow's head
       follows the bend. Default head: 22% of the shaft, held between 3 pen widths and 60 px. */
    S.arrow = (id, p0, p1, o) => {
      const ctx = `S.arrow(${q(id)})`; o = options(o, MARK_OPTIONS.concat('bend', 'head'), ctx);
      const a = point(p0, ctx, 'p0'), b = point(p1, ctx, 'p1');
      const w = o.w === undefined ? 8 : o.w;
      const shaft = handStroke(bowed(a, b, bendOf(o, ctx)), id);
      const L = polyLen(shaft);
      const head = o.head === undefined ? Math.max(3 * (isNum(w) ? w : 8), Math.min(60, 0.22 * L)) : number(o.head, ctx, 'head', true);
      const back = pointOn(pathOf(shaft), Math.max(0, L - Math.min(L / 2, head)));       // where the last stretch starts
      const ang = Math.atan2(b[1] - back[1], b[0] - back[0]) + Math.PI;                    // pointing back up the shaft
      const rnd = noiseOf(seedOf(id + '>'));
      const barb = (side) => {
        const turn = side * (0.47 + 0.05 * (rnd() * 2 - 1)), len = head * (1 + 0.08 * (rnd() * 2 - 1));
        return [b[0] + len * Math.cos(ang + turn), b[1] + len * Math.sin(ang + turn)];
      };
      const left = barb(-1), right = barb(1);
      const caret = handStroke([left, b], id + '<', 0.5).concat(handStroke([b, right], id + '>', 0.5).slice(1));
      return mark('arrow', id, [shaft, caret], o, 8, ctx);
    };

    /* A tick, about size px across, centred on (cx, cy), as one stroke: the pen comes down-right into the valley on a
       short arm that bellies out a little, turns sharply, and runs a much longer arm up and to the right that sags
       slightly before it flicks out. The arms' headings and lengths vary a few percent by id (TICK_SHAPE), so a column
       of ticks does not look stamped. The shape is laid out in units of size with the valley at the origin, then its
       box is centred on the point. */
    S.tick = (id, cx, cy, s, o) => {
      const ctx = `S.tick(${q(id)})`; o = options(o, MARK_OPTIONS, ctx);
      number(cx, ctx, 'cx'); number(cy, ctx, 'cy'); number(s, ctx, 'size', true);
      const rnd = noiseOf(seedOf(id + '#tick'));
      const vary = (base, spread) => base + spread * (rnd() * 2 - 1);
      const down = vary(TICK_SHAPE.downDeg, TICK_SHAPE.degSpread) * Math.PI / 180;     // below the horizontal
      const up = vary(TICK_SHAPE.upDeg, TICK_SHAPE.degSpread) * Math.PI / 180;         // above the horizontal
      const shortLen = vary(TICK_SHAPE.short, TICK_SHAPE.lenSpread * TICK_SHAPE.short);
      const longLen = vary(TICK_SHAPE.long, TICK_SHAPE.lenSpread * TICK_SHAPE.long);
      const start = [-shortLen * Math.cos(down), -shortLen * Math.sin(down)];          // up-left of the valley
      const end = [longLen * Math.cos(up), -longLen * Math.sin(up)];                   // up-right of it, much further
      const unit = bowed(start, [0, 0], TICK_SHAPE.shortBelly).concat(bowed([0, 0], end, TICK_SHAPE.longSag).slice(1));
      const box = inkBox([unit], 0);
      const mx = (box[0] + box[2]) / 2, my = (box[1] + box[3]) / 2;
      const pts = unit.map((p) => [cx + (p[0] - mx) * s, cy + (p[1] - my) * s]);
      return mark('tick', id, [handStroke(pts, id, 0.35)], o, 10, ctx);
    };

    S.cross = (id, cx, cy, s, o) => {
      const ctx = `S.cross(${q(id)})`; o = options(o, MARK_OPTIONS, ctx);
      number(cx, ctx, 'cx'); number(cy, ctx, 'cy'); number(s, ctx, 'size', true);
      const h = s / 2;
      return mark('cross', id, [handStroke([[cx - h, cy - h], [cx + h, cy + h]], id), handStroke([[cx + h, cy - h], [cx - h, cy + h]], id + '/')], o, 10, ctx);
    };

    /* A ring: a loose ellipse round (cx, cy), semi-axes rx and ry, as one stroke. The pen sets down on the upper right
       at a spot picked from the id, goes round clockwise on screen, and keeps going past its start for a share of the
       loop's own length (RING.overshoot) before it lifts, the way a quick circle by hand fails to close. Two things keep
        the run-on from landing on the start: the loop breathes, its radius swelling and easing through one slow wave whose
       rate and phase come from the id (RING.breath), and the hand drifts, so the loop's centre slides a little over the
       trace (RING.drift, eased in and out, never a straight ramp), across the stroke where the run-on passes the start
       and to the same side the breathing has already moved it, so the two never cancel. */
    S.ring = (id, cx, cy, rx, ry, o) => {
      const ctx = `S.ring(${q(id)})`; o = options(o, MARK_OPTIONS, ctx);
      number(cx, ctx, 'cx'); number(cy, ctx, 'cy'); number(rx, ctx, 'rx', true); number(ry, ctx, 'ry', true);
      const rnd = noiseOf(seedOf(id + '#ring'));
      const a0 = RING.startFrom + (RING.startTo - RING.startFrom) * rnd();
      const overshoot = RING.overshoot[0] + (RING.overshoot[1] - RING.overshoot[0]) * rnd();
      const mean = (rx + ry) / 2;
      const driftLen = Math.max(RING.driftMinPx, mean * (RING.drift[0] + (RING.drift[1] - RING.drift[0]) * rnd()));
      const rate = RING.breathRate[0] + (RING.breathRate[1] - RING.breathRate[0]) * rnd();
      const phase = 2 * Math.PI * rnd();
      const tilt = RING.driftTilt * (rnd() * 2 - 1);
      // Square to the ellipse halfway through the run-on, outward if one loop of breathing has swelled it, else inward.
      const mid = a0 + Math.PI * overshoot;
      const grew = Math.sin(rate * 2 * Math.PI + phase) >= Math.sin(phase) ? 1 : -1;
      const driftDir = Math.atan2(Math.sin(mid) / ry, Math.cos(mid) / rx) + tilt + (grew > 0 ? 0 : Math.PI);
      // First the plain ellipse, to find how far round the pen must go for one loop plus the overshoot by length.
      const N = RING.samples;
      const plain = (k) => { const a = a0 + 2 * Math.PI * k / N; return [rx * Math.cos(a), ry * Math.sin(a)]; };
      const lens = [0];
      for (let k = 1; k <= Math.ceil(N * 1.5); k++) lens.push(lens[k - 1] + dist(plain(k - 1), plain(k)));
      const want = lens[N] * (1 + overshoot);
      const kEnd = lens.findIndex((v) => v >= want);
      const sweep = 2 * Math.PI * (kEnd - 1 + (want - lens[kEnd - 1]) / (lens[kEnd] - lens[kEnd - 1])) / N;
      // Then the stroke itself: the same sweep, with the drift and the breathing on it.
      const n = Math.max(48, Math.ceil(N * sweep / (2 * Math.PI)));
      const pts = Array.from({ length: n + 1 }, (_, i) => {
        const u = i / n, a = a0 + sweep * u;
        const swell = 1 + RING.breath * Math.sin(rate * sweep * u + phase);
        const slide = driftLen * settle(u);
        return [cx + slide * Math.cos(driftDir) + swell * rx * Math.cos(a), cy + slide * Math.sin(driftDir) + swell * ry * Math.sin(a)];
      });
      return mark('ring', id, [handStroke(pts, id, 0.4)], o, 7, ctx);
    };

    /* A drop: a teardrop size px tall, point up, centred on (cx, cy), drawn as one closed curve sampled from a single
       formula. With t running 0 to 2 pi from the point, the height is the half-cosine (1 - cos t) / 2 of the size, so the
       pen reaches the bottom at t = pi, and the half-width is DROP.width * size * sin t * sin(t / 2): zero at the point
       and the bottom, widest about two thirds of the way down, with straight-ish flanks meeting at the point. The
       right side (first half) and the left side differ by a few percent from the id, so the drop is not mirror-exact. */
    S.drop = (id, cx, cy, s, o) => {
      const ctx = `S.drop(${q(id)})`; o = options(o, MARK_OPTIONS, ctx);
      number(cx, ctx, 'cx'); number(cy, ctx, 'cy'); number(s, ctx, 'size', true);
      const rnd = noiseOf(seedOf(id + '#drop'));
      const lean = DROP.lean * (rnd() * 2 - 1);
      const top = cy - s / 2;
      const pts = Array.from({ length: DROP.samples + 1 }, (_, i) => {
        if (i === 0 || i === DROP.samples) return [cx, top];                  // the point, exactly, at both ends
        const t = 2 * Math.PI * i / DROP.samples;
        const side = t < Math.PI ? 1 + lean : 1 - lean;
        return [cx + side * DROP.width * s * Math.sin(t) * Math.sin(t / 2), top + s * (1 - Math.cos(t)) / 2];
      });
      return mark('drop', id, [handStroke(pts, id, 0.4)], o, 7, ctx);
    };
    S.marks = (id, strokes, o) => {
      const ctx = `S.marks(${q(id)})`; o = options(o, MARK_OPTIONS, ctx);
      if (!Array.isArray(strokes) || !strokes.length) fail(`${ctx}: strokes must be a list of strokes, each a list of [x, y] points. Fix: pass e.g. [[[0, 0], [40, 40]]].`);
      const list = strokes.map((s, i) => {
        if (!Array.isArray(s) || s.length < 2) fail(`${ctx}: stroke ${i} needs at least two points. Fix: give each stroke a start and an end.`);
        return s.map((p) => point(p, ctx, `a point of stroke ${i}`));
      });
      return mark('marks', id, list, o, 9, ctx);
    };

    S.logo = (file, x, y, h, t0, o) => {
      const ctx = `S.logo(${q(file)})`;
      o = options(o, ['id', 'group', 'plate'], ctx);
      if (o.plate !== undefined && typeof o.plate !== 'boolean') fail(`${ctx}: plate must be true or false, got ${JSON.stringify(o.plate)}. Fix: pass {plate: true} to set a dark logo on a flat plate, or leave it out.`);
      if (typeof file !== 'string' || !file) fail(`${ctx}: file must be the logo's path relative to the episode folder. Fix: e.g. S.logo('.media/images/logo_001.svg', x, y, h, t0).`);
      number(x, ctx, 'x'); number(y, ctx, 'y'); number(h, ctx, 'h', true); number(t0, ctx, 't0');
      const size = logoSize(file);
      if (!size || !(size.w > 0) || !(size.h > 0)) {
        fail(`${ctx}: no size for logo ${q(file)}. Fix: put the file in the episode folder as a PNG or SVG (path relative to it), so the timeline can read its shape.`);
      }
      const id = o.id === undefined ? file.split('/').pop().replace(/\.[^.]+$/, '') : o.id;
      const w = h * size.w / size.h;
      const pad = o.plate ? +(PLATE_PAD * h).toFixed(2) : 0;      // the plate is flat and the skin's ink; the logo on it is never touched
      const box = [x - pad, y - pad, x + w + pad, y + h + pad];
      const plate = o.plate ? { x: box[0], y: box[1], w: box[2] - box[0], h: box[3] - box[1], r: pad } : null;
      const item = declare({ kind: 'logo', id, bbox: box, pts_len: 0, role: null, group: groupOf(o, id, ctx) }, ctx);
      const t1 = t0 + LOGO_TIME, mid = [x + w / 2, y + h / 2];
      const job = {
        kind: 'logo', id, t0, t1, bbox: item.bbox.slice(), pts_len: 0, role: null, group: item.group, overlapOK: [],
        asset: file, x, y, w, h, plate, tips: [[t0, mid[0], mid[1]], [t1, mid[0], mid[1]]], hop_time: 0, hop_wanted: 0,
      };
      item.job = job; jobs.push(job);
      if (t1 >= penEnd) lastJob = job;
      penEnd = Math.max(penEnd, t1);
      return { t0, t1 };
    };

    S.subscribe = (t0) => {
      const ctx = 'S.subscribe';
      if (subscribeJob) fail(`${ctx}: called twice. The element appears once and stays to the end, so it can be called only once. Fix: remove one call.`);
      number(t0, ctx, 't0');
      const item = declare({ kind: 'subscribe', id: 'subscribe', bbox: null, pts_len: 0, role: null, group: null }, ctx);
      subscribeJob = { kind: 'subscribe', id: 'subscribe', t0, t1: null, bbox: null, pts_len: 0, role: null, group: null, overlapOK: [], tips: [], hop_time: 0, hop_wanted: 0 };
      item.job = subscribeJob; jobs.push(subscribeJob);
      return { t0 };
    };

    S.draw = (id, t0, t1) => schedule(lookup(id, 'S.draw'), t0, t1, 'S.draw');
    S.then = (id, o) => {
      o = options(o, ['gap', 'until'], 'S.then');
      const asked = o.gap === undefined ? GAP : number(o.gap, 'S.then', 'gap');
      const item = lookup(id, 'S.then');
      // The gap is the one asked for, or the hand's trip from the last pen-up to this item's first point at
      // HAND_SPEED (board px, frame-width scaled), whichever is longer. A chained job has no word to land on, so
      // starting it a little later costs nothing, while a short gap would make the hand jump across the board.
      let trip = 0;
      if (lastJob && lastJob.tips.length && item.paths && item.paths.length) {
        const from = lastJob.tips[lastJob.tips.length - 1], first = item.paths[0].pts[0];
        const to = [item.ox + item.k * first[0], item.oy + item.k * first[1]];
        trip = Math.hypot(to[0] - from[1], to[1] - from[2]) / (HAND_SPEED * frame.w / 1920);
      }
      return schedule(item, penEnd + Math.max(asked, trip), o.until, 'S.then');
    };
    S.overlapOK = (...ids) => {
      if (!ids.length || ids.some((i) => typeof i !== 'string')) fail('S.overlapOK: pass the ids that may overlap, e.g. S.overlapOK(\'car\', \'label\') or S.overlapOK(\'car\') for anything. Fix: pass item ids as strings.');
      overlapCalls.push(ids);
    };
    S.hold = (seconds) => {
      if (!isNum(seconds) || seconds < 0) fail(`S.hold(seconds): needs a number of seconds, 0 or more, got ${JSON.stringify(seconds)}. Fix: e.g. S.hold(5) to rest on the finished board.`);
      tail = seconds;
    };
    S.view = (x, y, scale) => {
      number(x, 'S.view', 'x'); number(y, 'S.view', 'y');
      view = { x, y, s: scale === undefined ? 1 : number(scale, 'S.view', 'scale', true) };
    };
    S.cam = (t, x, y, scale, dur, ease) => {
      const ctx = 'S.cam';
      if (!isNum(t) || t < 0) fail(`${ctx}: t must be a time 0 or later, got ${JSON.stringify(t)}. Fix: the move starts at t seconds.`);
      number(x, ctx, 'x'); number(y, ctx, 'y');
      if (!isNum(scale) || scale <= 0) fail(`${ctx}: scale must be above 0, got ${JSON.stringify(scale)}. Fix: 1 is the first screen's size, 0.5 shows twice as much.`);
      const d = dur === undefined ? 1 : dur;
      if (!isNum(d) || d < 0) fail(`${ctx}: dur must be seconds, 0 or more, got ${JSON.stringify(dur)}. Fix: 0 is a cut.`);
      const e = ease === undefined ? 'inOut' : ease;
      if (!Object.prototype.hasOwnProperty.call(CAM_CURVES, e)) fail(`${ctx}: unknown ease ${q(e)}. Eases are ${Object.keys(CAM_CURVES).join(', ')}.`);
      camKeys.push({ t, x, y, s: scale, dur: d, ease: e });
    };

    runScene(String(sceneSource), clock.T, S);

    // ---- close the timeline
    const undrawn = [...items.values()].filter((i) => !i.job).map((i) => i.id);
    if (undrawn.length) fail(`These items are declared but never drawn: ${undrawn.join(', ')}. Fix: S.draw or S.then each one, or remove it.`);
    for (const ids of overlapCalls) for (const id of ids) {
      if (!items.has(id)) fail(`S.overlapOK: ${q(id)} is not on the board. Fix: name items declared with S.art, S.text, S.logo or a mark verb.`);
    }
    const dur = opts.dur !== undefined ? opts.dur : clock.end + tail;   // a section is exactly its host window, whatever S.hold said
    if (subscribeJob) subscribeJob.t1 = dur;
    for (const job of jobs) {
      const may = [];
      for (const ids of overlapCalls) {
        if (!ids.includes(job.id)) continue;
        if (ids.length === 1) may.push('*');
        else for (const other of ids) if (other !== job.id) may.push(other);
      }
      job.overlapOK = [...new Set(may)];
    }
    jobs.sort((a, b) => a.t0 - b.t0);                         // stable: equal starts keep scene order
    return { jobs, cams: buildCams(view, camKeys), dur, frame: { w: frame.w, h: frame.h }, mode, skin: Object.assign({}, skin) };
  }

  // ---------------------------------------------------------------- running the scene

  const SHADOWED = ['console', 'process', 'require', 'module', 'exports', 'global', 'window', 'document', 'self', 'fetch',
    'XMLHttpRequest', 'importScripts', 'Buffer'];

  /** Runs the scene with only T and S (plus the language's own Math, JSON, ...). Under Node that is node:vm; in a browser, a Function. */
  function runScene(source, T, S) {
    const code = '"use strict"; ' + source + '\n//# sourceURL=scene.js';
    try {
      if (typeof require === 'function') {
        const vm = require('node:vm');
        const sandbox = { T, S };
        for (const n of SHADOWED) sandbox[n] = undefined;      // V8 gives every context its own console; it must not be there
        const context = vm.createContext(sandbox, { codeGeneration: { strings: false, wasm: false } });
        vm.runInContext(code, context, { filename: 'scene.js', timeout: 10000 });
      } else {
        new Function('T', 'S', ...SHADOWED, code)(T, S, ...SHADOWED.map(() => undefined));
      }
    } catch (e) {
      throw sceneError(e);
    }
  }

  function sceneError(e) {
    const stack = e && typeof e.stack === 'string' ? e.stack : '';
    const line = /scene\.js:(\d+)/.exec(stack);
    const where = line ? ` [scene.js line ${line[1]}]` : '';
    if (e instanceof SceneError) { e.message += where; return e; }
    if (e && e.code === 'ERR_SCRIPT_EXECUTION_TIMEOUT') return new Error('scene.js never finished (10 s). Fix: look for a loop that does not end.');
    const kind = e && e.name && e.name !== 'Error' ? `${e.name}: ` : '';
    return new Error(`scene.js: ${kind}${e && e.message ? e.message : String(e)}${where}`);
  }

  return { compile, makeClock, camAt, boardToScreen, pathOf, pointOn, penPlan, penAt, tipsOf, spanFor, wordKey,
    ROLES, DRAWING_KINDS, PEN_KINDS, NATURAL_SPEED, GAP, HAND_SPEED, HAND_ENTRY, HOP_SHARE, TIP_DT };
}));

// ---------------------------------------------------------------- command line (Node only, only when run as a program)

if (typeof require === 'function' && typeof module === 'object' && module && require.main === module) {
  process.exitCode = (function cli(argv) {
    const fs = require('node:fs');
    const path = require('node:path');
    const die = (msg) => { process.stderr.write(msg + '\n'); return 1; };
    const flags = {}, rest = [];
    for (let i = 0; i < argv.length; i++) {
      if (argv[i].startsWith('--')) flags[argv[i].slice(2)] = argv[++i]; else rest.push(argv[i]);
    }
    const ep = rest[0];
    if (!ep) return die('usage: node js/timeline.js <episode folder> --frame 1920x1080 --mode full|section --skin <path to a skin json> [--dur <seconds>]');
    const fm = /^(\d+)x(\d+)$/.exec(flags.frame || '');
    if (!fm) return die(`--frame must look like 1920x1080 (width x height in px), got ${JSON.stringify(flags.frame)}. Fix: pass --frame 1920x1080.`);
    if (flags.mode !== 'full' && flags.mode !== 'section') return die(`--mode must be full or section, got ${JSON.stringify(flags.mode)}. Fix: pass --mode full or --mode section.`);
    const fixedDur = flags.dur === undefined ? undefined : Number(flags.dur);
    if (!flags.skin) return die('--skin <path to a skin json> is required, e.g. --skin skins/cream.json.');
    let skin;
    try { skin = JSON.parse(fs.readFileSync(flags.skin, 'utf8')); } catch (e) { return die(`cannot read skin ${flags.skin}: ${e.message}. Fix: pass the path of a skins/<slug>.json file.`); }

    const scenePath = path.join(ep, 'scene.js');
    if (!fs.existsSync(scenePath)) return die(`no scene.js in ${ep}. Fix: write the film's scene there, or pass the episode folder.`);
    const wordsPath = path.join(ep, 'build', 'words.json');
    if (!fs.existsSync(wordsPath)) return die(`no build/words.json in ${ep}, so scenes have no word clock. Fix: run the timeline step of the build first.`);
    let words;
    try { words = JSON.parse(fs.readFileSync(wordsPath, 'utf8')).words; } catch (e) { return die(`${wordsPath} is unreadable (${e.message}). Fix: re-run the timeline step.`); }

    const drawings = {}, labels = {};
    const dir = path.join(ep, 'build', 'traced');
    if (fs.existsSync(dir)) {
      for (const f of fs.readdirSync(dir).filter((n) => n.endsWith('.json')).sort()) {
        let d;
        try { d = JSON.parse(fs.readFileSync(path.join(dir, f), 'utf8')); } catch (e) { return die(`${path.join(dir, f)} is unreadable (${e.message}). Fix: re-run the trace step.`); }
        (Array.isArray(d.glyphs) ? labels : drawings)[d.id || f.replace(/\.json$/, '')] = d;
      }
    }

    const logoSize = (file) => {
      let buf;
      try { buf = fs.readFileSync(path.join(ep, file)); } catch (e) { return null; }
      const ext = path.extname(file).toLowerCase();
      if (ext === '.png' && buf.length >= 24 && buf.toString('latin1', 1, 4) === 'PNG') return { w: buf.readUInt32BE(16), h: buf.readUInt32BE(20) };
      if (ext === '.svg') {
        const text = buf.toString('utf8');
        const vb = /viewBox\s*=\s*["']\s*[-\d.eE]+[\s,]+[-\d.eE]+[\s,]+([\d.eE]+)[\s,]+([\d.eE]+)/.exec(text);
        if (vb) return { w: parseFloat(vb[1]), h: parseFloat(vb[2]) };
        const tag = /<svg\b[^>]*>/.exec(text), size = (a) => { const m = tag && new RegExp('\\b' + a + '\\s*=\\s*["\']([\\d.]+)').exec(tag[0]); return m ? parseFloat(m[1]) : NaN; };
        return { w: size('width'), h: size('height') };
      }
      return null;
    };

    let out;
    try {
      out = module.exports.compile(fs.readFileSync(scenePath, 'utf8'), {
        words, drawings, labels, logos: logoSize, frame: { w: +fm[1], h: +fm[2] }, mode: flags.mode, skin, dur: fixedDur,
      });
    } catch (e) { return die(e.message); }
    const target = path.join(ep, 'build', 'jobs.json');
    fs.writeFileSync(target, JSON.stringify(out) + '\n');
    process.stdout.write(`${out.jobs.length} jobs, ${out.dur.toFixed(2)} s, ${flags.mode}, ${fm[1]}x${fm[2]} -> ${target}\n`);
    return 0;
  }(process.argv.slice(2)));
}
