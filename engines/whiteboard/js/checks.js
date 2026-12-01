/* Whiteboard blocking checks: a compiled timeline -> {errors, warnings}.

   Solves: catching the defects that make a whiteboard film look wrong (a late camera, two things drawn at once, text
   too small for a phone, a board that starts with something on it) before anything renders. Errors fail the build.
   Does not cover: how the finished picture looks (the sampled frames and the sheet do that), or audio.
   Failure mode if misapplied: running it on a jobs.json from a different frame size or mode than the one being
   rendered; frame, mode and skin travel inside the compiled data for exactly that reason.

   Reads only compiled data ({jobs, cams, dur, frame, mode, skin}, as timeline.js writes it), so it runs on
   build/jobs.json or on a live compile() result. `node js/checks.js <jobs.json>` prints each finding and exits 1 on
   any error. Like timeline.js it is a plain script in a browser (window.WBChecks) and a module under Node.
*/
(function (root, factory) {
  'use strict';
  const tl = (typeof module === 'object' && module && module.exports) ? require('./timeline.js') : root.WBTimeline;
  const api = factory(tl);
  if (typeof module === 'object' && module && module.exports) module.exports = api;
  else root.WBChecks = api;
}(typeof globalThis !== 'undefined' ? globalThis : this, function (tl) {
  'use strict';

  // The limits, from the design spec's "Blocking checks" and "Publish gates for full films".
  const LIMITS = {
    speedWarn: 3600, speedError: 6000,          // board px/s: over warns, over again errors
    textWarn: 40, textError: 26,                // frame px: under warns, under again errors
    holdMin: 2.5, holdEndScreen: 5,             // s the finished board rests (full films)
    firstMark: 0.5,                             // s: a section's first mark must land by then
    safe: { top: 220, bottom: 380, right: 140 },// px at 1080 x 1920; scaled with the frame height
    safeHeight: 1920,
    subscribeVisible: 1,                        // s the subscribe element needs on screen before the end
    edge: 6,                                    // px of slack at the frame edge
    collide: 2,                                 // px two label boxes must overlap by on both axes to collide
    /* The hand between two jobs, in screen px on a 1920-wide frame (scaled with the width). Over handFast it moves
       about 100 px a frame at 30 fps: past that it reads as a jump, not a reach. Trips under handNear are a twitch of
       the wrist and are never flagged. timeline.js S.then schedules chained jobs at the slower HAND_SPEED, so only
       word-cued jobs (and chains under a zoomed-in camera) can trip this. */
    handFast: 3000, handNear: 40,
    handLeave: 1.1,                             // s: a gap this long lets the hand go out (0.3 s), stay out (0.5 s) and come back (0.3 s)
  };
  const EPS = 1e-6;
  const PEN = new Set(tl.PEN_KINDS);
  const DRAWN = new Set(tl.DRAWING_KINDS);
  const COLLIDES = new Set(['text', 'art', 'logo']);          // what a label must not sit on
  const SAFE_KINDS = new Set(['text', 'art', 'logo']);        // what a viewer has to be able to see

  const sec = (t) => `${t.toFixed(2)} s`;
  const px = (v) => (Number.isInteger(v) ? String(v) : v.toFixed(1));
  const q = (s) => JSON.stringify(String(s));

  function exempt(a, b) {
    const may = (j, other) => (j.overlapOK || []).some((id) => id === '*' || id === other.id);
    return may(a, b) || may(b, a);
  }

  function check(c) {
    const missing = ['jobs', 'cams', 'dur', 'frame', 'mode', 'skin'].filter((k) => !(k in (c || {})));
    if (missing.length) throw new Error(`not a compiled timeline: missing ${missing.join(', ')}. Fix: run the film step to rebuild it.`);
    const { jobs, cams, dur, frame, mode, skin } = c;
    const full = mode === 'full';
    const W = frame.w, H = frame.h, E = LIMITS.edge;
    const errors = [], warnings = [];
    const err = (rule, t, msg) => errors.push({ rule, t, msg });
    const warn = (rule, t, msg) => warnings.push({ rule, t, msg });

    const camAt = (t) => tl.camAt(cams, t);
    const toScreen = (p, cam) => { const v = tl.boardToScreen(cam, W, H); return [v.scale * p[0] + v.dx, v.scale * p[1] + v.dy]; };
    const screenBox = (b, cam) => [...toScreen([b[0], b[1]], cam), ...toScreen([b[2], b[3]], cam)];
    const pen = jobs.filter((j) => PEN.has(j.kind));
    const drawn = jobs.filter((j) => DRAWN.has(j.kind));

    // ---- the film's own clock
    for (const j of jobs) {
      if (j.t0 < -EPS) {
        err('before-start', j.t0, `${q(j.id)} starts at ${sec(j.t0)}, before the film begins, so its first part is never seen. Fix: start it at 0 or later (a T() cue minus an offset can go negative).`);
      }
    }
    for (const j of pen) {
      if (j.t1 > dur + EPS) {
        err('past-end', j.t1, `${q(j.id)} ends at ${sec(j.t1)} but the film ends at ${sec(dur)}, so it is cut off. Fix: finish it earlier, or lengthen S.hold.`);
      }
    }

    // ---- one pen
    const byStart = pen.slice().sort((a, b) => a.t0 - b.t0);
    for (let i = 0; i < byStart.length; i++) {
      const a = byStart[i];
      for (let k = i + 1; k < byStart.length; k++) {
        const b = byStart[k];
        if (b.t0 >= a.t1 - 1e-3) break;                       // sorted by start: nothing later can overlap a either
        if (exempt(a, b)) continue;
        const over = a.t1 - b.t0, pair = `S.overlapOK('${a.id}', '${b.id}')`;
        err('pen-overlap', b.t0, `${q(b.id)} begins at ${sec(b.t0)} while ${q(a.id)} is still being drawn (it runs to ${sec(a.t1)}): ${sec(over)} where the film's single hand would have to be in two places. Fix: push ${q(b.id)}'s cue later by at least ${over.toFixed(2)} s (T('word') + ${over.toFixed(2)}), or give ${q(a.id)}'s S.draw an earlier finish; if ${q(b.id)} need not land on a word, S.then('${b.id}') starts it as soon as the hand is free; if both really should appear at once, ${pair}.`);
      }
    }

    // ---- the hand's trip between two jobs: the runtime always lands it on time, so a short gap is a fast move
    const FW = W / 1920, fast = LIMITS.handFast * FW;
    let latest = null;
    for (const b of byStart) {
      const a = latest;
      if (!latest || b.t1 >= latest.t1) latest = b;
      if (!a || a.t1 > b.t0 + 1e-6 || exempt(a, b) || !a.tips.length || !b.tips.length) continue;   // overlap speaks for itself
      const cam = camAt(a.t1);                                // the runtime times the trip with the camera at a's finish
      const from = toScreen(a.tips[a.tips.length - 1].slice(1), cam), to = toScreen(b.tips[0].slice(1), cam);
      const far = Math.hypot(to[0] - from[0], to[1] - from[1]);
      if (far < LIMITS.handNear * FW) continue;
      const gap = Math.max(0, b.t0 - a.t1), need = far / fast;
      if (gap >= LIMITS.handLeave) continue;                 // long enough to withdraw off the frame and come back in
      if (gap + 1e-6 >= need) continue;
      const short = Math.ceil((need - gap) * 100 - 1e-9) / 100;
      warn('hand-trip', a.t1, `The hand must get from the end of ${q(a.id)} to the start of ${q(b.id)}, ${Math.round(far)} px across the screen, in ${sec(gap)}; that is a jump, not a reach: at ${Math.round(fast)} px/s it needs ${sec(need)}. Fix: start ${q(b.id)} ${short.toFixed(2)} s later (T('word') + ${short.toFixed(2)}), or finish ${q(a.id)} that much sooner with an earlier end on its S.draw; if ${q(b.id)} need not land on a word, S.then('${b.id}') leaves the hand the time on its own; otherwise put the two closer together on the board, or add a pause before the word in the voice script.`);
    }

    // ---- how fast the pen goes (placed things, logo and subscribe, are not drawn, so they have no speed)
    for (const j of drawn) {
      const penTime = j.t1 - j.t0 - j.hop_time;               // lifted time draws nothing, so the pen makes it up while down
      const v = j.pts_len / penTime;
      if (v <= LIMITS.speedWarn) continue;
      // The extra time is read off the same pen model: the shortest job that inks pts_len at the warning speed with its
      // lifts (squeezed by the same rule), minus the time it has now; rounded up to a tenth so the advice is enough.
      const short = tl.spanFor(j.pts_len, j.hop_wanted, LIMITS.speedWarn) - (j.t1 - j.t0);
      const more = Math.max(0.1, Math.ceil(short * 10 - 1e-9) / 10);
      const lifts = j.hop_time > 0 ? `, with ${j.hop_time.toFixed(2)} s of its ${(j.t1 - j.t0).toFixed(2)} s spent lifting the pen between strokes` : '';
      const fix = `Fix: it needs ${more.toFixed(1)} s longer. Give its S.draw a later finish or an earlier start by that much; if the next cue is in the way, keep drawing while the next few words play or move that cue with T('word') + an offset; if the voice leaves no room, add a pause after the sentence in the voice script; or draw it smaller (size, w, h or scale), which means less ink to lay.`;
      if (v > LIMITS.speedError) err('pen-speed', j.t0, `${q(j.id)} lays ink at ${Math.round(v)} px/s${lifts}; that is over ${LIMITS.speedError} px/s, faster than any hand could draw. ${fix}`);
      else warn('pen-speed', j.t0, `${q(j.id)} lays ink at ${Math.round(v)} px/s${lifts}; above ${LIMITS.speedWarn} px/s the pen starts to look rushed. ${fix}`);
    }

    // ---- where the camera is while the pen works
    for (const j of pen) {
      for (const [t, x, y] of j.tips) {
        const [sx, sy] = toScreen([x, y], camAt(t));
        if (sx < -E || sx > W + E || sy < -E || sy > H + E) {
          err('pen-off-frame', t, `${q(j.id)}: at ${sec(t)} the pen is drawing outside the picture (screen x ${Math.round(sx)}, y ${Math.round(sy)}). Fix: the camera must be there before the pen is, so S.cam earlier or draw it later.`);
          break;
        }
      }
      if (j.bbox) {
        const b = screenBox(j.bbox, camAt(j.t1));
        if (b[0] < -E || b[1] < -E || b[2] > W + E || b[3] > H + E) {
          const spill = { left: -b[0], top: -b[1], right: b[2] - W, bottom: b[3] - H };
          const sides = Object.keys(spill).filter((k) => spill[k] > E).map((k) => `${Math.round(spill[k])} px past the ${k}`);
          err('cut-by-edge', j.t1, `${q(j.id)} does not fit in the picture when its pen lifts at ${sec(j.t1)}: on screen it spans x ${Math.round(b[0])}..${Math.round(b[2])} and y ${Math.round(b[1])}..${Math.round(b[3])} of a ${W} x ${H} frame, ${sides.join(' and ')} edge. Fix: bring it inward (x/y or cx/cy for art and text, the points for a mark), make it smaller (size, w, h or scale), or add an S.cam key that lands before ${sec(j.t1)} and frames it (a scale under 1 shows more of the board).`);
        }
      }
    }

    // ---- text a phone can read, and text that sits on other things
    for (const j of jobs.filter((x) => x.kind === 'text')) {
      const scale = Math.min(...(j.tips.length ? j.tips.map((tp) => camAt(tp[0]).s) : [camAt(j.t1).s]));
      const size = j.size * scale;
      const fix = 'Fix: raise its size, or have the camera closer while it is being written.';
      if (size < LIMITS.textError) err('small-text', j.t0, `${q(j.id)} is written at ${px(size)} px on screen, below the ${LIMITS.textError} px floor; nobody can read that. ${fix}`);
      else if (size < LIMITS.textWarn) warn('small-text', j.t0, `${q(j.id)} is written at ${px(size)} px on screen; on a phone it wants ${LIMITS.textWarn} px or more. ${fix}`);
    }
    // ---- the last thing the viewer sees: a pull-back shrinks text that was fine when it was written
    const endCam = camAt(dur);
    const inView = jobs.filter((j) => j.kind === 'text').filter((j) => {
      const b = screenBox(j.bbox, endCam);
      return b[2] > 0 && b[0] < W && b[3] > 0 && b[1] < H;
    });
    if (inView.length) {
      const largest = Math.max(...inView.map((j) => j.size)) * endCam.s;
      if (largest < LIMITS.textError) warn('final-view-text', dur, `At the end the biggest label in view is only ${px(Math.round(largest * 10) / 10)} px on screen, below the ${LIMITS.textError} px floor, so the last thing seen is unreadable writing. Fix: finish close in on the payoff, or keep any pull-back short and come back in.`);
    }
    const boxed = jobs.filter((j) => j.bbox && COLLIDES.has(j.kind));
    for (let i = 0; i < boxed.length; i++) {
      for (let k = i + 1; k < boxed.length; k++) {
        const a = boxed[i], b = boxed[k];
        if (a.kind !== 'text' && b.kind !== 'text') continue;  // art on art is the artist's business; only words must stay readable
        if (exempt(a, b)) continue;
        const ox = Math.min(a.bbox[2], b.bbox[2]) - Math.max(a.bbox[0], b.bbox[0]);
        const oy = Math.min(a.bbox[3], b.bbox[3]) - Math.max(a.bbox[1], b.bbox[1]);
        if (ox <= LIMITS.collide || oy <= LIMITS.collide) continue;
        const [first, later] = a.t0 <= b.t0 ? [a, b] : [b, a];
        err('text-collision', later.t0, `${q(later.id)} overlaps ${q(first.id)} on the board: their ink boxes share ${Math.round(ox)} x ${Math.round(oy)} px. Fix: shift or shrink one, or S.overlapOK(${q(first.id).replace(/"/g, "'")}, ${q(later.id).replace(/"/g, "'")}) when the overlap is meant.`);
      }
    }

    // ---- vertical video: the app's own buttons and captions
    if (Math.abs(W / H - 9 / 16) < 0.01) {
      const f = H / LIMITS.safeHeight;
      const zones = { top: LIMITS.safe.top * f, bottom: LIMITS.safe.bottom * f, right: LIMITS.safe.right * f };
      for (const j of jobs.filter((x) => x.bbox && SAFE_KINDS.has(x.kind))) {
        const b = screenBox(j.bbox, camAt(j.t1));
        if (b[2] < 0 || b[0] > W || b[3] < 0 || b[1] > H) continue;     // not on screen at all: cut-by-edge speaks for it
        const hits = [];
        if (b[1] < zones.top) hits.push(`the top ${Math.round(zones.top)} px (by ${Math.round(zones.top - b[1])} px)`);
        if (b[3] > H - zones.bottom) hits.push(`the bottom ${Math.round(zones.bottom)} px (by ${Math.round(b[3] - (H - zones.bottom))} px)`);
        if (b[2] > W - zones.right) hits.push(`the right ${Math.round(zones.right)} px (by ${Math.round(b[2] - (W - zones.right))} px)`);
        if (hits.length) {
          err('safe-zone', j.t1, `${q(j.id)} sits under the phone app's own overlay when it finishes at ${sec(j.t1)}: it reaches into ${hits.join(' and ')} of this vertical frame, where the vertical-video apps lay their title, buttons and progress bar over the picture, so that part goes unseen. Fix: move it toward the middle (cy down, away from the top; up, away from the bottom; cx left, away from the right), shrink it with size, w, h or scale, or give the camera an S.cam key that lands before ${sec(j.t1)} and puts it in the clear band.`);
        }
      }
    }

    // ---- at most max_groups visual groups in frame (a channel rule; null means no limit)
    const limit = skin.max_groups;
    if (Number.isInteger(limit) && limit >= 1) {
      const members = new Map();
      for (const j of jobs) if (j.group != null && j.bbox) {
        if (!members.has(j.group)) members.set(j.group, []);
        members.get(j.group).push(j);
      }
      const seen = new Set();
      for (const T of [...new Set(jobs.map((j) => j.t0))].sort((a, b) => a - b)) {
        const cam = camAt(T);
        const view = [cam.x - W / (2 * cam.s), cam.y - H / (2 * cam.s), cam.x + W / (2 * cam.s), cam.y + H / (2 * cam.s)];
        const inFrame = [];
        for (const [name, js] of members) {
          const started = js.filter((j) => j.t0 <= T + EPS);
          if (!started.length) continue;
          const box = [Math.min(...started.map((j) => j.bbox[0])), Math.min(...started.map((j) => j.bbox[1])),
            Math.max(...started.map((j) => j.bbox[2])), Math.max(...started.map((j) => j.bbox[3]))];
          if (box[0] < view[2] && box[2] > view[0] && box[1] < view[3] && box[3] > view[1]) inFrame.push(name);
        }
        const key = inFrame.join('\n');
        if (inFrame.length > limit && !seen.has(key)) {
          seen.add(key);
          err('max-groups', T, `${inFrame.length} visual groups in frame at ${sec(T)}, but the limit is ${limit} on this channel (${inFrame.join(', ')}). Fix: draw fewer things on one screen, move the camera on before the next group starts, or join related art and words into one group with {group: 'name'}.`);
        }
      }
    }

    // ---- full films only: an empty first frame, an ending, a rest
    if (full) {
      const early = jobs.find((j) => j.t0 <= EPS);
      // The hand too: the runtime keeps it off the frame at 0 and brings it in over at least HAND_ENTRY, so a first
      // stroke sooner than that starts before the hand reaches it.
      const firstPen = pen.length ? pen.reduce((m, j) => (j.t0 < m.t0 ? j : m)) : null;
      if (!early && firstPen && firstPen.t0 < tl.HAND_ENTRY - EPS) {
        warn('frame-0', firstPen.t0, `${q(firstPen.id)} starts at ${sec(firstPen.t0)}, but the hand is off the frame at frame 0 and takes ${tl.HAND_ENTRY} s to come in, so its first ${sec(tl.HAND_ENTRY - firstPen.t0)} of ink appears ahead of the hand. Fix: start it at ${tl.HAND_ENTRY} s or later (T('word') + an offset), or open the voice with a short pause in the script.`);
      }
      if (early) err('frame-0', 0, `The film must open on a clean board, but ${q(early.id)} starts at ${sec(early.t0)}. Fix: start the first drawing at ${tl.HAND_ENTRY} s or later, so the clean board opens the film and the hand has time to come in from off the frame.`);

      const lastPen = pen.length ? Math.max(...pen.map((j) => j.t1)) : 0;
      const hold = dur - lastPen;
      if (hold < LIMITS.holdMin - EPS) {
        err('final-hold', lastPen, `The final frame rests ${sec(hold)}, under the ${LIMITS.holdMin} s a full film needs. Fix: lengthen S.hold by ${(LIMITS.holdMin - hold).toFixed(2)} s, or move the last drawing earlier so it ends sooner.`);
      }
      if (hold < LIMITS.holdEndScreen - EPS) {
        warn('end-screen-room', lastPen, `The final frame rests only ${sec(hold)}; YouTube's end screen wants a clean board for ${LIMITS.holdEndScreen} s. Fix: lengthen S.hold by ${(LIMITS.holdEndScreen - hold).toFixed(2)} s.`);
      }

      const sub = jobs.find((j) => j.kind === 'subscribe');
      if (!sub) {
        err('subscribe-end', dur, 'There is no like/subscribe element on the final frames (S.subscribe is missing). Fix: call S.subscribe(T.end()) once the last word is said, so it rests on screen through the final hold.');
      } else if (sub.t0 > dur - LIMITS.subscribeVisible + EPS) {
        err('subscribe-end', dur, `S.subscribe appears at ${sec(sub.t0)}, under ${LIMITS.subscribeVisible} s before the film ends at ${sec(dur)}, so it is not really on the final frames. Fix: bring it in earlier, e.g. S.subscribe(T.end()).`);
      }
    }

    // ---- sections only: the clean board must not sit empty
    if (!full) {
      const stray = jobs.find((j) => j.kind === 'subscribe');
      if (stray) err('section-subscribe', stray.t0, 'S.subscribe is in a section, which would put a like/subscribe button in the middle of the host video. Fix: remove it; the host video carries its own ending.');
      if (!drawn.length) {
        err('first-mark', 0, `This section draws nothing, so the board stays empty. Fix: add a first mark within ${LIMITS.firstMark} s.`);
      } else {
        const first = Math.min(...drawn.map((j) => j.t0));
        if (first > LIMITS.firstMark + EPS) {
          err('first-mark', first, `The first mark is at ${sec(first)}, later than the ${LIMITS.firstMark} s a section allows, so the clean board sits empty under the voice. Fix: start the first drawing within ${LIMITS.firstMark} s.`);
        }
      }
    }

    const order = (a, b) => a.t - b.t || (a.rule < b.rule ? -1 : a.rule > b.rule ? 1 : 0);
    return { errors: errors.sort(order), warnings: warnings.sort(order) };
  }

  return { check, LIMITS };
}));

// ---------------------------------------------------------------- command line (Node only, only when run as a program)

if (typeof require === 'function' && typeof module === 'object' && module && require.main === module) {
  process.exitCode = (function cli(argv) {
    const fs = require('node:fs');
    const out = (s) => process.stdout.write(s + '\n');
    const die = (s) => { process.stderr.write(s + '\n'); return 1; };
    if (argv.length !== 1) return die('usage: node js/checks.js <jobs.json>');
    let data;
    try { data = JSON.parse(fs.readFileSync(argv[0], 'utf8')); }
    catch (e) { return die(`cannot read ${argv[0]} (${e.message}). Fix: run the film step first (python3 -I build.py <episode> film).`); }
    let res;
    try { res = module.exports.check(data); } catch (e) { return die(`${argv[0]} is ${e.message}`); }
    out(`${argv[0]}: ${data.jobs.length} jobs, ${data.mode}, ${data.frame.w}x${data.frame.h}, ${data.dur.toFixed(2)} s`);
    for (const [label, list] of [['ERROR', res.errors], ['WARN ', res.warnings]]) {
      for (const f of list) out(`${label} [${f.rule}] ${f.t.toFixed(2)} s  ${f.msg}`);
    }
    const n = (k, w) => `${k} ${w}${k === 1 ? '' : 's'}`;
    out(`${n(res.errors.length, 'error')}, ${n(res.warnings.length, 'warning')}`);
    return res.errors.length ? 1 : 0;
  }(process.argv.slice(2)));
}
