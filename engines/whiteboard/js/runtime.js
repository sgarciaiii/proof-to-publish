/* Whiteboard runtime: paints any frame of the film as a pure function of t.

   Solves: making the pen really draw. Strokes reveal through a pen-wide path mask over the skin-tinted final image, so
   the last frame is exactly the art; fills reveal along their zig-zag scribble; one hand follows the pen in screen space.
   Does not cover: deciding what is drawn when (timeline.js compiled that into jobs), the sound, or tracing.
   Failure mode if misapplied: keeping state that outlives a frame without being derivable from t. The only state here
   is the board layers, and syncBoard throws them away on a backward seek, so a frame never depends on seek order.

   window.FILM (assets/film-data.js) is {frame, dur, jobs, cams, skin, art, hand, subscribe}; film.py writes it. Three
   coordinate spaces: source px (a traced image's own canvas), board px (camera scale 1), raster px (board px x the
   board layer's scale). A screen px is W/2 + s * (boardX - cam.x).

   Paint order everywhere is finish order (t1, then job order), so a job does not jump in the stack when it finishes. */
(function (root) {
  'use strict';

  const F = root.FILM, W = F.frame.w, H = F.frame.h, skin = F.skin;
  const { camAt, boardToScreen, pathOf, pointOn, penPlan, penAt, HAND_SPEED, HAND_ENTRY } = root.WBTimeline;
  const FW = W / 1920;                     // the hand and the screen-space furniture are sized for a 1920-wide frame

  /* The hand between jobs. It travels at an unhurried HAND_CRUISE (screen px/s on a 1920 frame, averaged over the
     trip; a board about a metre wide makes that roughly a metre a second), no trip shorter than TRIP_MIN or longer
     than TRIP_MAX. When the board will sit idle long enough for the hand to withdraw, stay out of the picture for at
     least AWAY_MIN and come back in time, it withdraws along its own forearm, the way an arm pulls back, and returns
     the same way to the next job's first point. HAND_CRUISE and TRIP_MIN are timeline.js's HAND_SPEED and HAND_ENTRY,
     so S.then's chained gaps and checks.js agree with the hand that is drawn. */
  const HAND_CRUISE = HAND_SPEED;
  const TRIP_MIN = HAND_ENTRY, TRIP_MAX = 1.0;   // s
  const AWAY_MIN = 0.5;                    // s off screen, or it is not worth leaving
  const HOVER_RISE = 0.25;                 // s the hand takes to come fully off the paper, or down onto it; a shorter wait
                                           // lifts it only part way, so the height never changes faster than this allows
  const HOVER_LOW = 0.45;                  // how high (0-1) it hovers for a short move; a long move lifts it fully...
  const HOVER_FULL = 400;                  // ...at this many screen px (1920 frame)
  /* A lifted hand is drawn higher on screen and a touch larger (closer to the lens), while its shadow stays nearer
     the board, slides further from it and fades: the gap between hand and shadow is what reads as height. */
  const RAISE_X = 3, RAISE_Y = 20;         // px on a 1920 frame at full lift
  const HAND_GROW = 0.05;                  // share bigger at full lift
  const SHADOW_ALPHA = 0.24;               // the shadow's strength with the pen on the paper...
  const SHADOW_FADE = 0.55;                // ...losing this share of it at full lift
  const SHADOW_DX = 6, SHADOW_DY = 10;     // px on a 1920 frame: light from the upper left, pen down
  const SHADOW_DRIFT_X = 16, SHADOW_DRIFT_Y = 26;   // px more at full lift
  const SHADOW_SPREAD = 0.1;               // share wider (softer) at full lift
  const BOARD_GAP = 0.25;                  // of the frame width; drawings closer than this share a board layer
  const LAYER_MAX_SIDE = 12000;            // px; a board layer bigger than this rasters coarser instead of failing
  const LAYER_MAX_AREA = 48e6;
  const SLEEVE_FLARE = 0.012;              // how fast each edge of the painted forearm moves outward (rise over run)
  const SLEEVE_TURN = 260;                 // PNG px over which the edges bend from the PNG's heading to the forearm's
  const SLEEVE_WANDER = 2.2;               // PNG px; the slow wander that keeps the edges from looking ruled
  const SLEEVE_FEATHER = 36;               // PNG px over which the forearm fades in over the end of the PNG
  const SLEEVE_SOFT = 1.2;                 // px of blur on the forearm's edges, on a 1920 frame
  const SLEEVE_RELENGTH = 1.37;            // the second layer of cloth runs at this length, so the two repeats drift apart
  const SLEEVE_BLEND = 0.5;                // and blends at this strength once clear of the cut
  const SHADOW_RES = 4, SHADOW_BLUR = 5;   // the hand's shadow rasters at 1/4 size with this blur, in its own px...
  const SHADOW_PAD = 3 * SHADOW_BLUR + 1;  // ...and a margin wide enough that the blur fades out before its canvas ends
  const SUBSCRIBE_IN = 0.3;                // s the subscribe graphic takes to arrive

  const clamp01 = (u) => Math.max(0, Math.min(1, u));
  const lerp = (a, b, u) => a + (b - a) * u;
  const smooth = (u) => 0.5 - 0.5 * Math.cos(Math.PI * clamp01(u));

  const stage = document.getElementById('stage');
  const c = stage.getContext('2d', { alpha: false });
  const scratch = document.createElement('canvas');
  const s = scratch.getContext('2d');
  scratch.width = 64; scratch.height = 64;

  const images = {};                       // path -> decoded Image

  // ---------------------------------------------------------------- pen paths

  /** Adds the first `d` of pen travel along `paths` to the current path. */
  function trace(ctx, paths, d) {
    ctx.beginPath();
    for (const p of paths) {
      if (d <= 0) break;
      ctx.moveTo(p.pts[0][0], p.pts[0][1]);
      for (let i = 1; i < p.pts.length; i++) {
        if (d >= p.cum[i]) ctx.lineTo(p.pts[i][0], p.pts[i][1]);
        else { const q = pointOn(p, d); ctx.lineTo(q[0], q[1]); break; }
      }
      if (p.len === 0) ctx.lineTo(p.pts[0][0] + 0.01, p.pts[0][1]);
      d -= p.len;
    }
  }

  // ---------------------------------------------------------------- jobs

  /** Where the pen is at t inside a job: {d: travel so far in source px, x, y: board px, lift 0-1}. The model is timeline.js's. */
  function penOf(j, t) {
    if (j.kind === 'logo') return { d: 0, x: j.x + j.w / 2, y: j.y + j.h / 2, lift: 0 };
    const p = penAt(j.plan, t);
    return { d: p.d, x: j.ox + j.k * p.x, y: j.oy + j.k * p.y, lift: p.lift };
  }

  /** A label's columns: each glyph reveals only inside its own, so a wide pen cannot uncover the next letter early. */
  function glyphColumns(art, paths) {
    const ext = art.glyphs.map(([a, b]) => {
      let x0 = Infinity, x1 = -Infinity;
      for (let i = a; i < b; i++) for (const p of paths[i].pts) { if (p[0] < x0) x0 = p[0]; if (p[0] > x1) x1 = p[0]; }
      return [x0, x1];
    });
    let d = 0;
    return art.glyphs.map(([a, b], i) => {
      const own = paths.slice(a, b), len = own.reduce((x, p) => x + p.len, 0);
      const col = {
        x0: i === 0 ? 0 : (ext[i - 1][1] + ext[i][0]) / 2,
        x1: i === art.glyphs.length - 1 ? art.w : (ext[i][1] + ext[i + 1][0]) / 2,
        paths: own, d0: d, len,
      };
      d += len;
      return col;
    });
  }

  function prepJob(job, idx) {
    const j = Object.assign({}, job, { idx, k: 1, ox: 0, oy: 0 });
    if (job.kind === 'art' || job.kind === 'text') {
      const a = F.art[job.src];
      j.a = a; j.k = job.scale; j.ox = job.x; j.oy = job.y;
      const paths = a.strokes.map(pathOf);
      j.ink = { paths, width: a.pen_width, len: paths.reduce((x, p) => x + p.len, 0), colour: skin[job.role], mask: `assets/art/${encodeURIComponent(job.src)}.ink.png` };
      const scribble = a.scribble && a.scribble.length ? [pathOf(a.scribble)] : [];
      if (scribble.length && job.fill_role) {
        j.fill = { paths: scribble, width: a.scribble_width, len: scribble[0].len, colour: skin[job.fill_role], mask: `assets/art/${encodeURIComponent(job.src)}.fill.png` };
      }
      if (a.glyphs) j.ink.cols = glyphColumns(a, paths);
      j.plan = penPlan(paths.concat(scribble), j.k, j.t0, j.t1);
    } else if (job.kind !== 'logo' && job.kind !== 'subscribe') {
      const paths = job.strokes.map(pathOf);
      j.ink = { paths, width: job.width, len: paths.reduce((x, p) => x + p.len, 0), colour: skin[job.role], mask: null };
      j.plan = penPlan(paths, 1, j.t0, j.t1);
    }
    return j;
  }

  const allJobs = F.jobs.map(prepJob);
  const subscribeJob = allJobs.find((j) => j.kind === 'subscribe') || null;
  const penJobs = allJobs.filter((j) => j.kind !== 'subscribe');   // in t0 order, as timeline.js sorted them
  const paintOrder = penJobs.slice().sort((a, b) => a.t1 - b.t1 || a.idx - b.idx);

  // ---------------------------------------------------------------- board layers

  /* Finished drawings bake into one offscreen layer per board, and a frame draws layers instead of every drawing, so
     frame cost does not grow with the film. A board is a cluster of jobs whose ink rectangles come within BOARD_GAP of
     each other; clusters merge until they are all that far apart, so layers can never overlap, which means they cannot
     be stacked in the wrong order and have no seams. */
  function buildBoards() {
    const maxScale = F.cams.reduce((m, k) => Math.max(m, k.s), 1);
    const gap = BOARD_GAP * W;
    let boards = paintOrder.map((j) => {
      const b = j.bbox, pad = 4 + (j.ink && !j.ink.mask ? j.ink.width : 0);
      return { x0: b[0] - pad, y0: b[1] - pad, x1: b[2] + pad, y1: b[3] + pad, jobs: [j] };
    });
    for (let again = true; again;) {
      again = false;
      for (let i = 0; i < boards.length; i++) {
        for (let k = boards.length - 1; k > i; k--) {
          const a = boards[i], b = boards[k];
          if (a.x0 < b.x1 + gap && b.x0 < a.x1 + gap && a.y0 < b.y1 + gap && b.y0 < a.y1 + gap) {
            a.x0 = Math.min(a.x0, b.x0); a.y0 = Math.min(a.y0, b.y0); a.x1 = Math.max(a.x1, b.x1); a.y1 = Math.max(a.y1, b.y1);
            a.jobs = a.jobs.concat(b.jobs);
            boards.splice(k, 1);
            again = true;
          }
        }
      }
    }
    for (const b of boards) {
      b.jobs.sort((p, q) => p.t1 - q.t1 || p.idx - q.idx);
      const w = b.x1 - b.x0, h = b.y1 - b.y0;
      b.rs = Math.min(maxScale, LAYER_MAX_SIDE / w, LAYER_MAX_SIDE / h, Math.sqrt(LAYER_MAX_AREA / (w * h)));
      b.rx0 = Math.floor(b.x0 * b.rs); b.ry0 = Math.floor(b.y0 * b.rs);
      b.rw = Math.ceil(b.x1 * b.rs) - b.rx0; b.rh = Math.ceil(b.y1 * b.rs) - b.ry0;
      b.canvas = null; b.ctx = null; b.baked = 0;
      for (const j of b.jobs) placeRaster(j, b);
    }
    return boards;
  }

  /** The job's rectangle in raster px, and the source -> scratch transform. Art snaps to the raster grid so 1:1 art stays sharp. */
  function placeRaster(j, b) {
    const rs = b.rs;
    j.board = b;
    if (j.kind === 'art' || j.kind === 'text') {
      j.rx = Math.round(j.x * rs); j.ry = Math.round(j.y * rs);
      j.rw = Math.max(1, Math.round(j.a.w * j.k * rs)); j.rh = Math.max(1, Math.round(j.a.h * j.k * rs));
      j.xf = [j.rw / j.a.w, 0, 0, j.rh / j.a.h, 0, 0];
    } else if (j.kind === 'logo') {
      j.rx = Math.round(j.x * rs); j.ry = Math.round(j.y * rs);
      j.rw = Math.max(1, Math.round(j.w * rs)); j.rh = Math.max(1, Math.round(j.h * rs));
      if (j.plate) {
        const pl = j.plate, x0 = Math.round(pl.x * rs), y0 = Math.round(pl.y * rs);
        j.plateRaster = { x: x0, y: y0, w: Math.round((pl.x + pl.w) * rs) - x0, h: Math.round((pl.y + pl.h) * rs) - y0, r: pl.r * rs };
      }
    } else {
      const pad = j.width + 2, bb = j.bbox;
      j.rx = Math.floor((bb[0] - pad) * rs); j.ry = Math.floor((bb[1] - pad) * rs);
      j.rw = Math.ceil((bb[2] + pad) * rs) - j.rx; j.rh = Math.ceil((bb[3] + pad) * rs) - j.ry;
      j.xf = [rs, 0, 0, rs, -j.rx, -j.ry];
    }
  }

  const boards = buildBoards();

  /** Brings a board's layer to exactly the jobs finished by t. Going backward rebuilds it, so seek order cannot show. */
  function syncBoard(b, t) {
    let want = 0;
    while (want < b.jobs.length && b.jobs[want].t1 <= t) want++;
    if (want === b.baked) return;
    if (!b.canvas) {
      b.canvas = document.createElement('canvas');
      b.canvas.width = b.rw; b.canvas.height = b.rh;
      b.ctx = b.canvas.getContext('2d');
      b.ctx.imageSmoothingQuality = 'high';
    }
    if (want < b.baked) { b.ctx.setTransform(1, 0, 0, 1, 0, 0); b.ctx.clearRect(0, 0, b.rw, b.rh); b.baked = 0; }
    b.ctx.setTransform(1, 0, 0, 1, -b.rx0, -b.ry0);
    for (; b.baked < want; b.baked++) paintJob(b.ctx, b.jobs[b.baked], Infinity, 1);
  }

  // ---------------------------------------------------------------- painting one job

  /** Paints a job into dst, whose transform maps raster px. d = pen travel so far (Infinity = finished). */
  function paintJob(dst, j, d, logoAlpha) {
    if (j.kind === 'logo') {
      dst.save();
      dst.globalAlpha = logoAlpha;
      dst.imageSmoothingQuality = 'high';
      if (j.plateRaster) {                                     // a flat rounded plate in the skin's ink; the logo on it keeps its own pixels
        const q = j.plateRaster, r = Math.min(q.r, q.w / 2, q.h / 2);
        dst.fillStyle = skin.ink;
        dst.beginPath();
        dst.moveTo(q.x + r, q.y);
        dst.arcTo(q.x + q.w, q.y, q.x + q.w, q.y + q.h, r);
        dst.arcTo(q.x + q.w, q.y + q.h, q.x, q.y + q.h, r);
        dst.arcTo(q.x, q.y + q.h, q.x, q.y, r);
        dst.arcTo(q.x, q.y, q.x + q.w, q.y, r);
        dst.closePath();
        dst.fill();
      }
      dst.drawImage(images[j.film_asset], j.rx, j.ry, j.rw, j.rh);
      dst.restore();
      return;
    }
    if (j.fill) paintChannel(dst, j, j.fill, d - j.ink.len);
    paintChannel(dst, j, j.ink, d);
  }

  /** One colour of one job: the pen's reach so far, in the skin's colour, cut to the traced mask. */
  function paintChannel(dst, j, ch, d) {
    if (d <= 0) return;
    if (scratch.width < j.rw) scratch.width = j.rw;
    if (scratch.height < j.rh) scratch.height = j.rh;
    s.setTransform(1, 0, 0, 1, 0, 0);
    s.globalCompositeOperation = 'source-over';
    s.clearRect(0, 0, scratch.width, scratch.height);
    s.fillStyle = s.strokeStyle = ch.colour;
    s.lineCap = s.lineJoin = 'round';
    if (d >= ch.len && ch.mask) {
      s.fillRect(0, 0, j.rw, j.rh);
    } else {
      s.setTransform(...j.xf);
      s.lineWidth = ch.width;
      if (ch.cols) paintColumns(ch, d);
      else { trace(s, ch.paths, d); s.stroke(); }
      s.setTransform(1, 0, 0, 1, 0, 0);
    }
    if (ch.mask) {
      s.globalCompositeOperation = 'destination-in';
      s.imageSmoothingQuality = 'high';
      s.drawImage(images[ch.mask], 0, 0, j.rw, j.rh);
    }
    dst.drawImage(scratch, 0, 0, j.rw, j.rh, j.rx, j.ry, j.rw, j.rh);
  }

  function paintColumns(ch, d) {
    for (const col of ch.cols) {
      if (d <= col.d0) break;
      if (d >= col.d0 + col.len) { s.fillRect(col.x0, -1, col.x1 - col.x0, 1e5); continue; }
      s.save();
      s.beginPath(); s.rect(col.x0, -1, col.x1 - col.x0, 1e5); s.clip();
      trace(s, col.paths, d - col.d0);
      s.stroke();
      s.restore();
    }
  }

  // ---------------------------------------------------------------- the board surface

  /** Faint traces under the art when the skin asks: a seeded, fixed pattern in the skin's highlight role, flat lines only. */
  function buildTraces() {
    let seed = 0x5eed;
    const rnd = () => {                    // mulberry32
      seed = (seed + 0x6D2B79F5) | 0;
      let x = Math.imul(seed ^ (seed >>> 15), 1 | seed);
      x = (x + Math.imul(x ^ (x >>> 7), 61 | x)) ^ x;
      return ((x ^ (x >>> 14)) >>> 0) / 4294967296;
    };
    const tile = document.createElement('canvas');
    tile.width = 2400; tile.height = 1500;
    const k = tile.getContext('2d');
    const G = 30;
    const grid = (n) => G * Math.floor(rnd() * n);
    k.strokeStyle = k.fillStyle = skin.highlight;
    k.lineCap = k.lineJoin = 'round';
    k.globalAlpha = 0.085;
    for (let i = 0; i < 46; i++) {
      let x = G * 2 + grid(74), y = G * 2 + grid(44);
      const dirX = rnd() < 0.5 ? 1 : -1, dirY = rnd() < 0.5 ? 1 : -1;
      const a = G * (2 + Math.floor(rnd() * 8)), b = G * (1 + Math.floor(rnd() * 4)), d = G * (2 + Math.floor(rnd() * 8));
      const horizontal = rnd() < 0.7;
      k.lineWidth = rnd() < 0.3 ? 3 : 2;
      k.beginPath(); k.moveTo(x, y);
      const start = [x, y];
      if (horizontal) { x += dirX * a; k.lineTo(x, y); x += dirX * b; y += dirY * b; k.lineTo(x, y); x += dirX * d; k.lineTo(x, y); }
      else { y += dirY * a; k.lineTo(x, y); x += dirX * b; y += dirY * b; k.lineTo(x, y); y += dirY * d; k.lineTo(x, y); }
      k.stroke();
      for (const p of [start, [x, y]]) { k.beginPath(); k.arc(p[0], p[1], 6, 0, Math.PI * 2); k.lineWidth = 2; k.stroke(); }
    }
    return tile;
  }
  let tracePattern = null;

  function viewOf(cam) {
    const hw = W / 2 / cam.s, hh = H / 2 / cam.s;
    return { x0: cam.x - hw, y0: cam.y - hh, x1: cam.x + hw, y1: cam.y + hh };
  }

  const setRasterTransform = (ctx, cam, rs) => {
    const k = cam.s / rs;
    ctx.setTransform(k, 0, 0, k, W / 2 - cam.s * cam.x, H / 2 - cam.s * cam.y);
    ctx.imageSmoothingQuality = k < 0.75 ? 'high' : 'low';
  };

  function drawBoardLayer(b, view, cam) {
    if (b.baked === 0) return;
    setRasterTransform(c, cam, b.rs);
    const sx = Math.max(0, Math.floor(view.x0 * b.rs) - 2 - b.rx0), sy = Math.max(0, Math.floor(view.y0 * b.rs) - 2 - b.ry0);
    const ex = Math.min(b.rw, Math.ceil(view.x1 * b.rs) + 2 - b.rx0), ey = Math.min(b.rh, Math.ceil(view.y1 * b.rs) + 2 - b.ry0);
    if (ex <= sx || ey <= sy) return;
    c.drawImage(b.canvas, sx, sy, ex - sx, ey - sy, b.rx0 + sx, b.ry0 + sy, ex - sx, ey - sy);
  }

  // ---------------------------------------------------------------- the hand

  let handSprite = null;   // {canvas, shadow, ox, oy}: the hand, tip at (ox, oy), with its sleeve run off any frame

  /* The PNG stops at a hard cut, so the sleeve carries on as a painted forearm. Its outline
     starts on the PNG's own edges, heading the way they head, and bends into a forearm that widens very slightly toward
     the elbow, with a slow wander so it is not ruled. Its edges are a little soft, like the keyed PNG's. Its cloth is a
     band of the real sleeve just inside the cut, so colour and knit come from the picture. It fades in over the end of
     the PNG, so the hard cut does not show. A second copy at another
     length fades in away from the cut, with a few soft folds, so the repeat does not read as bands. Built once, at frame size. */
  function forearmOutline(start, heading, axis, side, reach, seed) {
    const out = [[start[0] - heading[0] * SLEEVE_FEATHER * 2, start[1] - heading[1] * SLEEVE_FEATHER * 2]];
    const target = [axis[0] + side * axis[1] * SLEEVE_FLARE, axis[1] - side * axis[0] * SLEEVE_FLARE];
    let x = start[0], y = start[1];
    for (let u = 0; u <= reach; u += 20) {
      const e = smooth(u / SLEEVE_TURN);
      const wander = SLEEVE_WANDER * smooth(u / SLEEVE_TURN) * (Math.sin(u / 170 + seed) + 0.6 * Math.sin(u / 67 + seed * 2.3));
      out.push([x + side * axis[1] * wander, y - side * axis[0] * wander]);
      x += 20 * lerp(heading[0], target[0], e);
      y += 20 * lerp(heading[1], target[1], e);
    }
    return out;
  }

  function sleeveCloth(png, arm) {
    const [ax, ay] = arm.axis, len = arm.slab_len, wide = arm.slab[1] - arm.slab[0];
    // tile x = len + (P - p1).axis, tile y = r1 - (P - p1).n, so the cross-section through p1 lands on x = len;
    // mirrored both ways, so the pattern has no seam along or across the arm
    const tile = document.createElement('canvas');
    tile.width = len * 2; tile.height = wide * 2;
    const t = tile.getContext('2d');
    t.setTransform(ax, -ay, ay, ax, len - (ax * arm.p1[0] + ay * arm.p1[1]), arm.slab[1] - (-ay * arm.p1[0] + ax * arm.p1[1]));
    t.drawImage(png, 0, 0);
    t.setTransform(-1, 0, 0, 1, len * 2, 0);
    t.drawImage(tile, 0, 0, len, wide, 0, 0, len, wide);
    t.setTransform(1, 0, 0, -1, 0, wide * 2);
    t.drawImage(tile, 0, 0, len * 2, wide, 0, 0, len * 2, wide);
    return tile;
  }

  function buildHandSprite() {
    const h = F.hand, png = images[h.film_file], arm = h.arm, sc = h.scale * FW;
    const [ax, ay] = arm.axis, nx = ay, ny = -ax;       // n points from the lower edge of the forearm to the upper edge
    const slabLen = arm.slab_len, slabW = arm.slab[1] - arm.slab[0];
    const reach = (Math.hypot(W, H) + 200) / sc;        // PNG px; long enough to leave the frame from any corner
    const lower = forearmOutline(arm.p1, arm.dir_lower, arm.axis, -1, reach, 1.7);
    const upper = forearmOutline(arm.p2, arm.dir_upper, arm.axis, 1, reach, 4.1);

    const pad = 4;
    const left = h.tip[0] * sc + pad, top = h.tip[1] * sc + pad;
    const far = lower.concat(upper);
    const cw = Math.ceil(left + (Math.max(...far.map((p) => p[0])) - h.tip[0]) * sc + pad);
    const ch = Math.ceil(top + (Math.max(...far.map((p) => p[1])) - h.tip[1]) * sc + pad);
    const toSprite = [sc, 0, 0, sc, left - h.tip[0] * sc, top - h.tip[1] * sc];  // PNG px on the sprite

    // the forearm: outline first, cloth inside it
    const arming = document.createElement('canvas');
    arming.width = cw; arming.height = ch;
    const f = arming.getContext('2d');
    f.setTransform(...toSprite);
    f.filter = `blur(${SLEEVE_SOFT * FW}px)`;
    f.fillStyle = 'rgb(0,0,0)';
    f.beginPath();
    lower.forEach((p, i) => (i ? f.lineTo(p[0], p[1]) : f.moveTo(p[0], p[1])));
    upper.slice().reverse().forEach((p) => f.lineTo(p[0], p[1]));
    f.closePath();
    f.fill();
    f.filter = 'none';
    f.globalCompositeOperation = 'source-in';

    const tile = sleeveCloth(png, arm), k = arm.width / slabW;
    // along-arm space: x from the cut toward the elbow, y across from the lower edge up
    const inArm = (g) => { g.translate(arm.p1[0], arm.p1[1]); g.transform(ax, ay, nx, ny, 0, 0); };
    const cloth = (g, stretch, shift) => {
      g.scale(stretch, -k);                             // y down the tile runs from the upper edge to the lower
      g.translate(shift - slabLen, -slabW);             // the pattern carries on from the cross-section through p1
      g.fillStyle = g.createPattern(tile, 'repeat');
      g.fillRect(-reach, -reach, reach * 3, reach * 3);
    };
    f.save(); inArm(f); cloth(f, 1, 0); f.restore();

    const second = document.createElement('canvas');
    second.width = cw; second.height = ch;
    const g = second.getContext('2d');
    g.setTransform(...toSprite);
    inArm(g);
    g.save(); cloth(g, SLEEVE_RELENGTH, 83); g.restore();
    const fadeIn = g.createLinearGradient(0, 0, SLEEVE_TURN, 0);
    fadeIn.addColorStop(0, 'rgba(0,0,0,0)'); fadeIn.addColorStop(1, `rgba(0,0,0,${SLEEVE_BLEND})`);
    g.globalCompositeOperation = 'destination-in';
    g.fillStyle = fadeIn;
    g.fillRect(-reach, -reach, reach * 3, reach * 3);
    f.setTransform(1, 0, 0, 1, 0, 0);
    f.globalCompositeOperation = 'source-atop';
    f.drawImage(second, 0, 0);

    // a few soft folds at uneven spacing, starting away from the cut so the join still matches the PNG
    f.setTransform(...toSprite);
    inArm(f);
    const folds = f.createLinearGradient(0, 0, reach, 0);
    folds.addColorStop(0, 'rgba(0,0,0,0)');
    for (let u = SLEEVE_TURN, i = 0; u < reach; i++) {
      const dark = i % 2 ? 0.09 : 0.02;
      folds.addColorStop(Math.min(1, u / reach), `rgba(0,0,0,${dark})`);
      u += 190 + 130 * (0.5 + 0.5 * Math.sin(i * 2.4));
    }
    f.fillStyle = folds;
    f.fillRect(-reach, -reach, reach * 3, reach * 3);

    // the join: the forearm fades in over the last of the PNG, so the PNG's hard cut never shows as a line
    const W0 = png.naturalWidth, H0 = png.naturalHeight;
    f.setTransform(...toSprite);
    f.globalCompositeOperation = 'destination-in';
    const keep = document.createElement('canvas');
    keep.width = cw; keep.height = ch;
    const m = keep.getContext('2d');
    m.setTransform(...toSprite);
    m.fillRect(-5000, H0, 20000, 20000);                // everything past the cut stays whole
    m.fillRect(W0, -5000, 20000, 20000);
    for (const [x0, y0, x1, y1] of [[0, H0 - SLEEVE_FEATHER, 0, H0], [W0 - SLEEVE_FEATHER, 0, W0, 0]]) {
      const ramp = m.createLinearGradient(x0, y0, x1, y1);
      ramp.addColorStop(0, 'rgba(0,0,0,0)'); ramp.addColorStop(1, 'rgba(0,0,0,1)');
      m.fillStyle = ramp;
      m.fillRect(0, 0, W0, H0);
    }
    f.setTransform(1, 0, 0, 1, 0, 0);
    f.drawImage(keep, 0, 0);

    const canvas = document.createElement('canvas');
    canvas.width = cw; canvas.height = ch;
    const sprite = canvas.getContext('2d');
    sprite.imageSmoothingQuality = 'high';
    sprite.setTransform(...toSprite);
    sprite.drawImage(png, 0, 0);
    sprite.setTransform(1, 0, 0, 1, 0, 0);
    sprite.drawImage(arming, 0, 0);

    let shadow = null;
    if (skin.hand === 'dark') {                         // a shadow on a light board; on a dark board it would be invisible
      shadow = document.createElement('canvas');
      shadow.width = Math.ceil(cw / SHADOW_RES) + 2 * SHADOW_PAD; shadow.height = Math.ceil(ch / SHADOW_RES) + 2 * SHADOW_PAD;
      const q = shadow.getContext('2d');
      q.filter = `blur(${SHADOW_BLUR}px)`;
      q.drawImage(canvas, SHADOW_PAD, SHADOW_PAD, cw / SHADOW_RES, ch / SHADOW_RES);
      q.filter = 'none';
      q.globalCompositeOperation = 'source-in';
      q.fillStyle = 'rgb(0,0,0)';
      q.fillRect(0, 0, shadow.width, shadow.height);
    }
    handSprite = { canvas, shadow, ox: left, oy: top, cw, ch };
  }

  const glide = (u) => { u = clamp01(u); return u * u * u * (u * (6 * u - 15) + 10); };   // eased, no speed at either end
  for (const j of penJobs) {                               // where each job's pen comes down and comes up, in board px
    const a = penOf(j, j.t0), b = penOf(j, j.t1);
    j.downAt = [a.x, a.y]; j.upAt = [b.x, b.y];
  }
  const armDir = (() => {                                  // the forearm's direction on screen, from the hand toward the elbow
    const ax = F.hand.arm && F.hand.arm.axis;
    const len = ax ? Math.hypot(ax[0], ax[1]) : 0;
    return len > 0 && (ax[0] > 0.05 || ax[1] > 0.05) ? [ax[0] / len, ax[1] / len] : [0.6, 0.8];
  })();
  const screenOf = (p, cam) => [W / 2 + cam.s * (p[0] - cam.x), H / 2 + cam.s * (p[1] - cam.y)];
  const trip = (from, to) => Math.min(TRIP_MAX, Math.max(TRIP_MIN, Math.hypot(to[0] - from[0], to[1] - from[1]) / (HAND_CRUISE * FW)));

  /** The point straight back along the forearm where the whole hand, its shadow included, is out of the frame. */
  function outside(p) {
    const sp = handSprite;
    const margin = (sp ? Math.max(sp.ox, sp.oy) + SHADOW_PAD * SHADOW_RES : 120 * FW) + 24 * FW;
    const along = [[0, W], [1, H]].map(([i, edge]) => (armDir[i] > 0.05 ? (edge + margin - p[i]) / armDir[i] : Infinity));
    const s = Math.max(0, Math.min(...along));
    return [p[0] + armDir[0] * s, p[1] + armDir[1] * s];
  }

  /** The trip from out of frame onto j's first point, timed with the camera at j's start. */
  const inTripOf = (j) => { const p = screenOf(j.downAt, camAt(F.cams, j.t0)); return trip(outside(p), p); };

  /** Where the tip is at t, in screen px, how lifted (0-1), and whether the hand is on screen at all. */
  function handAt(t, cam) {
    let active = null, prev = null, next = null;
    for (const j of penJobs) {
      if (j.t0 <= t && t < j.t1 && (!active || j.t0 >= active.t0)) active = j;
      if (j.t1 <= t && (!prev || j.t1 >= prev.t1)) prev = j;
      if (j.t0 > t && (!next || j.t0 < next.t0)) next = j;
    }
    // Frame 0 is the clean board, hand included. The hand comes in from off the frame toward the first job: over its
    // natural trip when the job starts late enough, over all the time there is when that is at least TRIP_MIN, and
    // otherwise over TRIP_MIN from t = 0, closing on a pen that has already begun (checks.js warns about that case).
    const first = penJobs.length ? penJobs[0] : null;
    if (first && t < first.t1) {
      const natural = inTripOf(first);
      const start = first.t0 >= natural ? first.t0 - natural : 0;
      const end = first.t0 >= TRIP_MIN ? first.t0 : TRIP_MIN;
      if (t <= start) return { x: -W, y: -H, lift: 1, on: false };
      if (t < end) {
        const aim = t < first.t0 ? screenOf(first.downAt, cam) : (() => { const p = penOf(first, t); return screenOf([p.x, p.y], cam); })();
        const from = outside(screenOf(first.downAt, cam)), e = glide((t - start) / (end - start));
        return { x: lerp(from[0], aim[0], e), y: lerp(from[1], aim[1], e), lift: glide((end - t) / HOVER_RISE), on: true };
      }
    }
    if (active) {                                          // drawing: the tip is the pen
      const p = penOf(active, t), [x, y] = screenOf([p.x, p.y], cam);
      return { x, y, lift: p.lift, on: true };
    }
    const off = { x: -W, y: -H, lift: 1, on: false };
    // Trips are timed with the camera as it is at the job boundary, so whether the hand leaves cannot change mid-gap.
    const outTrip = (j) => { const p = screenOf(j.upAt, camAt(F.cams, j.t1)); return trip(p, outside(p)); };
    const inTrip = inTripOf;
    const withdraw = (j, dur) => {                         // the trip from the job's last point out of frame
      const p = screenOf(j.upAt, cam), q = outside(p), e = glide((t - j.t1) / dur);
      return { x: lerp(p[0], q[0], e), y: lerp(p[1], q[1], e), lift: glide((t - j.t1) / HOVER_RISE), on: true };
    };
    const arrive = (j, dur) => {                           // the trip from out of frame onto the job's first point
      const q = screenOf(j.downAt, cam), p = outside(q), e = glide((t - (j.t0 - dur)) / dur);
      return { x: lerp(p[0], q[0], e), y: lerp(p[1], q[1], e), lift: glide((j.t0 - t) / HOVER_RISE), on: true };
    };

    if (!prev && !next) return off;
    if (!prev) return off;                                 // before the first job: the entry above has handled it
    if (!next) {                                           // after the last job: it withdraws and stays out
      const dur = outTrip(prev);
      return t >= prev.t1 + dur ? off : withdraw(prev, dur);
    }
    const a = prev.t1, b = next.t0, gap = b - a;
    const out = outTrip(prev), back = inTrip(next);
    if (gap >= out + AWAY_MIN + back) {                    // a long idle board: out, away, back
      if (t < a + out) return withdraw(prev, out);
      if (t <= b - back) return off;
      return arrive(next, back);
    }
    // a short wait: it stays over the board, lifts, and moves across in time to touch down on the next job's first point.
    // It never dawdles past its cruise trip and never arrives late: a gap shorter than the trip makes it move faster,
    // which checks.js reports as a hand-trip warning when the speed would read as a jump.
    const p = screenOf(prev.upAt, cam), q = screenOf(next.downAt, cam);
    const fromCam = screenOf(prev.upAt, camAt(F.cams, a)), toCam = screenOf(next.downAt, camAt(F.cams, a));
    const span = Math.hypot(toCam[0] - fromCam[0], toCam[1] - fromCam[1]);
    const move = Math.min(gap, trip(fromCam, toCam));
    const e = glide((t - (b - move)) / move);
    const ramp = Math.min(HOVER_RISE, gap / 2);
    const peak = (HOVER_LOW + (1 - HOVER_LOW) * Math.min(1, span / (HOVER_FULL * FW))) * ramp / HOVER_RISE;
    const lift = peak * Math.min(glide((t - a) / ramp), glide((b - t) / ramp));
    return { x: lerp(p[0], q[0], e), y: lerp(p[1], q[1], e), lift, on: true };
  }

  /** Paints the hand: on the paper it sits exactly on the tip; lifted it rises and grows a little while its shadow
   *  slides away from it and fades. */
  function drawHand(hand) {
    if (!hand || !hand.on || !handSprite) return;
    const sp = handSprite, up = clamp01(hand.lift);
    c.setTransform(1, 0, 0, 1, 0, 0);
    c.imageSmoothingQuality = 'high';
    if (sp.shadow) {
      const k = SHADOW_RES * (1 + SHADOW_SPREAD * up);
      const sx = hand.x + (SHADOW_DX + SHADOW_DRIFT_X * up) * FW, sy = hand.y + (SHADOW_DY + SHADOW_DRIFT_Y * up) * FW;
      c.globalAlpha = SHADOW_ALPHA * (1 - SHADOW_FADE * up);
      c.drawImage(sp.shadow, sx - (sp.ox / SHADOW_RES + SHADOW_PAD) * k, sy - (sp.oy / SHADOW_RES + SHADOW_PAD) * k, sp.shadow.width * k, sp.shadow.height * k);
      c.globalAlpha = 1;
    }
    const g = 1 + HAND_GROW * up, hx = hand.x + RAISE_X * up * FW, hy = hand.y - RAISE_Y * up * FW;
    c.drawImage(sp.canvas, hx - sp.ox * g, hy - sp.oy * g, sp.cw * g, sp.ch * g);
  }

  function drawSubscribe(t) {
    if (!subscribeJob || t < subscribeJob.t0) return;
    const sub = F.subscribe, u = smooth((t - subscribeJob.t0) / SUBSCRIBE_IN);
    const w = sub.w * FW, h = sub.h * FW;
    const bottom = H > W ? 400 * H / 1920 : 44 * FW;           // clear of the vertical frame's lower UI
    const cx = W / 2, cy = H - bottom - h / 2;
    c.setTransform(1, 0, 0, 1, 0, 0);
    c.imageSmoothingQuality = 'high';
    c.globalAlpha = u;
    const k = 0.9 + 0.1 * u;
    c.drawImage(images[sub.film_file], cx - w * k / 2, cy - h * k / 2, w * k, h * k);
    c.globalAlpha = 1;
  }

  // ---------------------------------------------------------------- one frame

  let loaded = false, wanted = 0;

  /** Paints the frame for t. Nothing here reads a clock; what it paints is decided by t alone. */
  function draw(t) {
    wanted = t;
    if (!loaded) return;                                       // a seek before the masks decode paints when they have
    const cam = camAt(F.cams, t), view = viewOf(cam);
    c.setTransform(1, 0, 0, 1, 0, 0);
    c.globalAlpha = 1;
    c.fillStyle = skin.board;
    c.fillRect(0, 0, W, H);
    if (tracePattern) {
      c.setTransform(cam.s, 0, 0, cam.s, W / 2 - cam.s * cam.x, H / 2 - cam.s * cam.y);
      c.fillStyle = tracePattern;
      c.fillRect(view.x0, view.y0, view.x1 - view.x0, view.y1 - view.y0);
    }
    for (const b of boards) {
      if (b.x1 < view.x0 || b.x0 > view.x1 || b.y1 < view.y0 || b.y0 > view.y1) continue;
      syncBoard(b, t);
      drawBoardLayer(b, view, cam);
    }
    for (const j of paintOrder) {
      if (t < j.t0 || t >= j.t1) continue;
      const bb = j.bbox;
      if (bb[2] < view.x0 || bb[0] > view.x1 || bb[3] < view.y0 || bb[1] > view.y1) continue;
      setRasterTransform(c, cam, j.board.rs);
      if (j.kind === 'logo') paintJob(c, j, 0, smooth((t - j.t0) / (j.t1 - j.t0)));
      else paintJob(c, j, penOf(j, t).d, 1);
    }
    drawSubscribe(t);
    drawHand(handAt(t, cam));
  }

  // ---------------------------------------------------------------- start

  function load(path) {
    const im = new Image();
    im.src = path;
    return im.decode().then(() => { images[path] = im; }).catch(() => {
      throw new Error(`whiteboard runtime: could not load ${path}. Fix: rebuild the film (film.build copies every asset into film/assets).`);
    });
  }

  const paths = new Set([F.hand.film_file]);
  for (const j of allJobs) {
    if (j.ink && j.ink.mask) paths.add(j.ink.mask);
    if (j.fill) paths.add(j.fill.mask);
    if (j.kind === 'logo') paths.add(j.film_asset);
  }
  if (subscribeJob) paths.add(F.subscribe.film_file);

  const ready = Promise.all([...paths].map(load)).then(() => {
    buildHandSprite();
    if (skin.circuit_traces) tracePattern = c.createPattern(buildTraces(), 'repeat');
    loaded = true;
    draw(wanted);
  });
  root.__hf = root.__hf || {};
  root.__hf.buildReady = root.__hf.buildReady || {};
  root.__hf.buildReady.whiteboard = ready;

  root.WB = { draw, ready, boards, handAt: (t) => handAt(t, camAt(F.cams, t)) };
}(window));
