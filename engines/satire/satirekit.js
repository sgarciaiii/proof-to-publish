// Satire drawing helpers on top of the capsule kit (K = HouseDrawn.capsule(canvas), vendor/capsule.factory.js). Shared by
// every project's scenes.js. Same rules as the kit: flat fills, chalk prop lines with a FIXED wobble per key, no words on
// the canvas (every word is DOM), everything a pure function of time. Copied into film/assets/js by film.py.
window.SatireKit = function (K) {
  const g = () => K.ctx, P = K.PAL, TAU = Math.PI * 2;
  const clamp = (x, a = 0, b = 1) => (x < a ? a : x > b ? b : x);
  const ease = (x) => 1 - Math.pow(1 - clamp(x), 2);            // power2.out
  const easeIn = (x) => Math.pow(clamp(x), 2);
  const sine = (x) => 0.5 - 0.5 * Math.cos(Math.PI * clamp(x));
  const back = (x, s = 1.7) => { x = clamp(x) - 1; return 1 + (s + 1) * x * x * x + s * x * x; };
  const lerp = (a, b, k) => a + (b - a) * k;
  const TEAL = '#1AF0AA', PURPLE = '#710FC4', CARD = '#C79A64', CARD_D = '#8B6A47';

  // No headphones by default: the kit's K.creator draws headphones around the neck unless told not to. Every K.creator
  // call made after SatireKit is created defaults to phones: false; a call can still pass phones: true.
  if (!K.__noPhones) {
    const creatorWithPhones = K.creator;
    K.creator = (x, y, h, o = {}) => creatorWithPhones(x, y, h, Object.assign({ phones: false }, o));
    K.__noPhones = true;
  }

  // extra poses (joints in units of h, origin at the feet, facing +x; same rig as the kit's POSES)
  const ST = K.STAND_LEGS, SE = K.SEAT_LEGS;
  Object.assign(K.POSES, {
    'arms-up':  { hip: [0, -0.27], top: [0, -1.0], legs: [[[-0.04, -0.29], [-0.06, -0.17], [-0.08, -0.05]], [[0.04, -0.29], [0.06, -0.17], [0.08, -0.05]]],
                  arms: [[[-0.07, -0.70], [-0.20, -0.86], [-0.27, -1.04]], [[0.07, -0.70], [0.20, -0.86], [0.27, -1.04]]] },
    'hold-up':  { hip: [0, -0.27], top: [0.02, -1.0], legs: ST,
                  arms: [[[0.04, -0.68], [0.17, -0.70], [0.29, -0.78]], [[0.09, -0.68], [0.24, -0.74], [0.36, -0.86]]] },
    'point':    { hip: [0, -0.27], top: [0.02, -1.0], legs: ST,
                  arms: [[[-0.06, -0.66], [-0.08, -0.52], [-0.085, -0.38]], [[0.08, -0.70], [0.25, -0.72], [0.42, -0.76]]] },
    'presenter':{ hip: [0, -0.27], top: [0.01, -1.0], legs: ST,
                  arms: [[[-0.06, -0.66], [-0.14, -0.55], [-0.08, -0.45]], [[0.08, -0.68], [0.22, -0.64], [0.34, -0.70]]] },
    // both arms go up the BACK of the body (x < 0) so they never cross the face, which sits on the +x side
    'sign-up':  { hip: [0, 0], top: [0.03, -0.70],
                  legs: [[[0.0, -0.04], [0.16, -0.24], [0.27, -0.04]], [[0.05, -0.04], [0.21, -0.25], [0.32, -0.04]]],
                  arms: [[[-0.07, -0.44], [-0.13, -0.64], [-0.11, -0.86]], [[-0.05, -0.44], [-0.10, -0.65], [-0.07, -0.87]]] },
    'typing-up':{ hip: [0, -0.31], top: [0.05, -1.0], legs: SE,
                  arms: [[[0.04, -0.70], [0.10, -0.86], [0.14, -1.02]], [[0.10, -0.70], [0.20, -0.86], [0.27, -1.03]]] },
    // arms up BEHIND the head (x well back of the face, which sits on the +x side)
    'bike':     { hip: [0, -0.62], top: [0.10, -1.30],
                  legs: [[[0.0, -0.64], [0.14, -0.50], [0.08, -0.28]], [[0.04, -0.64], [0.20, -0.46], [0.18, -0.20]]],
                  arms: [[[0.0, -1.00], [-0.14, -1.12], [-0.20, -1.32]], [[0.03, -1.00], [-0.10, -1.14], [-0.13, -1.35]]] },
    'bike-hold':{ hip: [0, -0.62], top: [0.14, -1.28],
                  legs: [[[0.0, -0.64], [0.14, -0.50], [0.08, -0.28]], [[0.04, -0.64], [0.20, -0.46], [0.18, -0.20]]],
                  arms: [[[0.08, -1.00], [0.24, -0.94], [0.38, -0.92]], [[0.14, -1.00], [0.30, -0.94], [0.44, -0.92]]] },
  });

  // the face-on laptop of the kit's screenClose (same framing), with a custom panel. Returns the panel box.
  function laptopFace(fill, o = {}) {
    const c = g(), W = K.W, H = K.H, LB = K.LB;
    const gr = c.createLinearGradient(0, LB, 0, H - LB); gr.addColorStop(0, '#1F1D21'); gr.addColorStop(1, '#121113');
    c.fillStyle = gr; c.fillRect(-W, -H, W * 3, H * 3);
    const lx = W / 2 - 600, ly = LB + 60, lw = 1200, lh = 700, Pn = { x: W / 2 - 560, y: ly + 35, w: 1120, h: 630 };
    K.glowAt(W / 2, ly + lh / 2, 900, o.glow ?? P.screen, o.glowAl ?? 0.16);
    K.chalk([[lx - 70, ly + lh + 6], [lx + lw + 70, ly + lh + 6], [lx + lw + 230, H - LB + 10], [lx - 230, H - LB + 10]], 'kbd', { closed: true, fill: '#2F2E33', w: 4 });
    for (let r = 0; r < 3; r++) { const yy = ly + lh + 40 + r * 34, sp = 90 + r * 50; K.chalk([[lx - sp + 120, yy], [lx + lw + sp - 120, yy]], 'kr' + r, { w: 2, c: P.lineDim, al: 0.7 }); }
    K.chalk(K.rrectPts(lx, ly, lw, lh, 30), 'bezel', { closed: true, fill: '#1E1F24', w: 4 });
    c.save(); c.beginPath(); c.rect(Pn.x, Pn.y, Pn.w, Pn.h); c.clip();
    c.fillStyle = o.bg ?? '#0F1219'; c.fillRect(Pn.x, Pn.y, Pn.w, Pn.h);
    fill && fill(Pn);
    c.restore();
    return Pn;
  }

  // a small laptop face-on at any size: box (x, y) top-left of the screen, w wide (16:10-ish). fill(panel)
  function miniLaptop(x, y, w, fill, key, o = {}) {
    const c = g(), h = w * 0.6, pad = w * 0.04;
    K.glowAt(x + w / 2, y + h / 2, w * 0.9, o.glow ?? P.screen, o.glowAl ?? 0.14);
    K.chalk([[x - w * 0.06, y + h + 6], [x + w * 1.06, y + h + 6], [x + w * 1.16, y + h + w * 0.12], [x - w * 0.16, y + h + w * 0.12]], key + 'k', { closed: true, fill: '#2F2E33', w: 3 });
    K.chalk(K.rrectPts(x - pad, y - pad, w + pad * 2, h + pad * 2, 16), key + 'b', { closed: true, fill: '#1E1F24', w: 3 });
    c.save(); c.beginPath(); c.rect(x, y, w, h); c.clip(); c.fillStyle = o.bg ?? '#0F1219'; c.fillRect(x, y, w, h);
    fill && fill({ x, y, w, h }); c.restore();
    return { x, y, w, h };
  }

  // the tiny sad film (the kit's 'video' screen state, at any rect): a dark room, a slumped guy, his shadow
  function miniFilm(r, o = {}) {
    const c = g();
    const mg = c.createRadialGradient(r.x + r.w / 2, r.y + r.h * 0.45, 4, r.x + r.w / 2, r.y + r.h * 0.45, r.w * 0.65);
    mg.addColorStop(0, '#2C2A2F'); mg.addColorStop(1, '#141315'); c.fillStyle = mg; c.fillRect(r.x, r.y, r.w, r.h);
    if (o.sunset) { const s = c.createLinearGradient(0, r.y, 0, r.y + r.h); s.addColorStop(0, '#2A1715'); s.addColorStop(1, '#94522F'); c.fillStyle = s; c.globalAlpha = 0.85; c.fillRect(r.x, r.y, r.w, r.h); c.globalAlpha = 1; }
    const fy = r.y + r.h * 0.82;
    c.strokeStyle = 'rgba(166,166,170,0.5)'; c.lineWidth = Math.max(1, r.w / 400); c.beginPath(); c.moveTo(r.x, fy); c.lineTo(r.x + r.w, fy); c.stroke();
    if (o.window !== false) { c.strokeStyle = 'rgba(166,166,170,0.55)'; c.lineWidth = Math.max(1, r.w / 300); c.strokeRect(r.x + r.w * 0.7, r.y + r.h * 0.14, r.w * 0.2, r.h * 0.3); c.fillStyle = '#C3C0BD'; c.beginPath(); c.arc(r.x + r.w * 0.76, r.y + r.h * 0.22, r.w * 0.025, 0, TAU); c.fill(); }
    if (o.shadow !== false) K.shadow(r.x + r.w * 0.34, fy, r.h * 0.62, { pose: 'stand', dir: 1 });
    K.creator(r.x + r.w * 0.55, fy, r.h * 0.40, { pose: 'floor-sit', face: 'sad', phones: false, key: o.key ?? 'mf', blink: false });
  }

  // the guru: the creator plus a lanyard and badge (he teaches the course)
  function guru(x, y, h, o = {}) {
    const r = K.creator(x, y, h, Object.assign({ key: 'guru', face: 'smug' }, o));
    // the strap starts at the NECK (0.30 of the way down the body from the top of the head), never across the face
    const c = g(), [tx, ty] = r.top, [hx, hy] = r.hip, along = (k) => [tx + (hx - tx) * k, ty + (hy - ty) * k];
    const [nx, ny] = along(0.30), [bx, by0] = along(0.50), by = by0, bw = h * 0.085, bh = h * 0.11;
    c.save(); c.strokeStyle = '#7A2E25'; c.lineWidth = h * 0.012; c.lineCap = 'round';
    c.beginPath(); c.moveTo(nx - h * 0.09, ny); c.lineTo(bx, by); c.lineTo(nx + h * 0.09, ny); c.stroke();
    c.fillStyle = '#EBE9E3'; c.strokeStyle = P.outline; c.lineWidth = h * 0.006;
    c.beginPath(); c.roundRect(bx - bw / 2, by, bw, bh, h * 0.012); c.fill(); c.stroke();
    c.fillStyle = P.red; c.fillRect(bx - bw / 2, by, bw, bh * 0.28);
    c.restore();
    return r;
  }

  // Ma: the creator without headphones, a bun on top, round glasses
  function ma(x, y, h, o = {}) {
    const c = g(), dir = o.dir ?? -1;
    const r = K.creator(x, y, h, Object.assign({ key: 'ma', phones: false, face: 'neutral', dir }, o));
    const [hx, hy] = r.head;
    c.save(); c.fillStyle = '#B8B1A6'; c.strokeStyle = P.outline; c.lineWidth = h * 0.012;
    c.beginPath(); c.arc(hx - dir * h * 0.02, hy - h * 0.15, h * 0.065, 0, TAU); c.fill(); c.stroke();
    const [fx, fy] = r.face, off = dir * 0.035 * h;
    c.lineWidth = h * 0.008; c.strokeStyle = '#2B2A2F';
    for (const s of [-1, 1]) { c.beginPath(); c.arc(fx + off + s * 0.04 * h, fy, 0.03 * h, 0, TAU); c.stroke(); }
    c.beginPath(); c.moveTo(fx + off - 0.01 * h, fy); c.lineTo(fx + off + 0.01 * h, fy); c.stroke();
    c.restore();
    return r;
  }

  // a Claude helper: a small pill with a teal sheen and dot eyes (not a logo, not a mark)
  function helper(x, y, h, o = {}) {
    const c = g(), dir = o.dir ?? 1, tilt = o.tilt ?? 0;
    c.save(); c.translate(x, y); c.rotate(tilt);
    const bw = h * 0.5;
    K.glowAt(0, -h * 0.5, h * 0.9, TEAL, o.glow ?? 0.18);
    K.tube([[0, -bw / 2], [0, -h + bw / 2]], bw + h * 0.05, P.outline);
    K.tube([[0, -bw / 2], [0, -h + bw / 2]], bw, '#BDEFE0');
    K.capFace(dir * h * 0.04, -h * 0.66, h * 1.6, o.face ?? 'neutral', dir);
    c.restore();
  }

  // THE HAND: a cream cartoon hand with fingers, the only thing in these films that has them.
  //  (x, y) = wrist, ang = direction the fingers point, s = palm length. pose: open | point | thumbs | grab
  //  Drawn as a sleeve cuff, a squarish palm and long tube fingers with an outline, so it reads as a HAND at phone size.
  function hand(x, y, s, ang = 0, pose = 'open', o = {}) {
    const c = g(), ol = Math.max(3, s * 0.06), fw = s * 0.19, fill = P.cream;
    // o.flip mirrors it (a hand coming in from the RIGHT): rotating 180 deg instead would turn a thumbs-up into a thumbs-down
    c.save(); c.translate(x, y); if (o.flip) c.scale(-1, 1); c.rotate(ang);
    const finger = (bx, by, len, a, w = fw) => { const ex = bx + Math.cos(a) * len, ey = by + Math.sin(a) * len; K.tube([[bx, by], [ex, ey]], w + ol * 2, P.outline); K.tube([[bx, by], [ex, ey]], w, fill); };
    if (o.cuff !== false) { c.fillStyle = '#4A3A6A'; c.strokeStyle = P.outline; c.lineWidth = ol; c.beginPath(); c.roundRect(-s * 1.0, -s * 0.36, s * 0.66, s * 0.72, s * 0.1); c.fill(); c.stroke(); }
    const palm = () => { c.fillStyle = fill; c.strokeStyle = P.outline; c.lineWidth = ol; c.beginPath(); c.roundRect(-s * 0.36, -s * 0.36, s * 0.8, s * 0.72, s * 0.2); c.fill(); c.stroke(); };
    if (pose === 'thumbs') {                                         // a fist, knuckles forward, the thumb straight up
      palm();
      for (const dy of [-0.24, -0.08, 0.08, 0.24]) finger(s * 0.38, s * dy, s * 0.12, 0, fw * 0.9);
      finger(s * 0.05, -s * 0.32, s * 0.5, -Math.PI / 2, fw * 1.1);
    } else if (pose === 'point') {
      for (const dy of [-0.06, 0.1, 0.25]) finger(s * 0.36, s * dy, s * 0.14, 0.4, fw * 0.95);
      finger(s * 0.38, -s * 0.22, s * 0.68, -0.05);
      palm();
      finger(s * 0.05, -s * 0.34, s * 0.28, -0.7);
    } else if (pose === 'grab') {
      for (const [dy, l] of [[-0.26, 0.4], [-0.09, 0.46], [0.08, 0.44], [0.24, 0.36]]) finger(s * 0.36, s * dy, s * l, 0.75);
      palm();
      finger(s * 0.0, -s * 0.34, s * 0.36, -0.55);
    } else {
      for (const [dy, l, a] of [[-0.27, 0.5, -0.2], [-0.09, 0.6, -0.06], [0.09, 0.57, 0.06], [0.26, 0.45, 0.2]]) finger(s * 0.36, s * dy, s * l, a);
      palm();
      finger(s * 0.0, -s * 0.34, s * 0.42, -1.0, fw * 1.05);
    }
    c.restore();
  }

  // a mouse pointer: white arrow, dark outline. (x, y) = the tip
  function cursor(x, y, s = 1, o = {}) {
    const c = g(); c.save(); c.translate(x, y); c.scale(s, s);
    if (o.glow) K.glowAt(10, 20, 70, TEAL, 0.35);
    c.beginPath(); c.moveTo(0, 0); c.lineTo(0, 50); c.lineTo(12, 39); c.lineTo(21, 58); c.lineTo(29, 54); c.lineTo(20, 36); c.lineTo(36, 36); c.closePath();
    c.fillStyle = '#F5F3EE'; c.fill(); c.lineWidth = 3.5; c.strokeStyle = '#141214'; c.lineJoin = 'round'; c.stroke();
    c.restore();
  }

  // a padlock; k = 0 open (shackle raised) .. 1 shut
  function padlock(x, y, s, k, key) {
    const c = g(), lift = (1 - clamp(k)) * s * 0.35;
    c.save(); c.strokeStyle = '#A6A6AA'; c.lineWidth = s * 0.12; c.lineCap = 'round';
    c.beginPath(); c.moveTo(x - s * 0.28, y - s * 0.1 - lift * (k < 1 ? 1 : 0)); c.arc(x, y - s * 0.38 - lift, s * 0.28, Math.PI, 0); c.lineTo(x + s * 0.28, y - s * 0.1 - lift); c.stroke();
    c.restore();
    K.chalk(K.rrectPts(x - s * 0.45, y - s * 0.15, s * 0.9, s * 0.75, s * 0.12), key, { closed: true, fill: '#6B5A3A', w: 3, c: '#D9C48A', al: 0.95 });
    c.save(); c.fillStyle = '#2A1A10'; c.beginPath(); c.arc(x, y + s * 0.15, s * 0.09, 0, TAU); c.fill(); c.fillRect(x - s * 0.035, y + s * 0.15, s * 0.07, s * 0.2); c.restore();
  }

  // a bicycle side-on, facing +x. (x, y) = ground under the bottom bracket. phase turns the wheels, bar = handlebar angle
  function bicycle(x, y, s, phase = 0, bar = 0, key = 'bk') {
    const c = g(), r = s * 0.42, wb = s * 1.05;
    const rear = [x - wb * 0.45, y - r], front = [x + wb * 0.55, y - r], bb = [x, y - r * 0.95], seat = [x - s * 0.12, y - s * 0.95], head = [x + wb * 0.45, y - s * 0.95];
    for (const [i, w] of [rear, front].entries()) {
      K.chalk(K.ellipsePts(w[0], w[1], r, r, 0, 48), key + 'w' + i, { closed: true, w: 6, c: '#C9C6C0', al: 1 });
      c.save(); c.strokeStyle = 'rgba(201,198,192,0.45)'; c.lineWidth = 2;
      for (let k = 0; k < 6; k++) { const a = phase * TAU + k * TAU / 6; c.beginPath(); c.moveTo(w[0], w[1]); c.lineTo(w[0] + Math.cos(a) * r, w[1] + Math.sin(a) * r); c.stroke(); }
      c.restore();
    }
    c.save(); c.strokeStyle = '#B5432F'; c.lineWidth = s * 0.05; c.lineCap = 'round'; c.lineJoin = 'round';
    c.beginPath(); c.moveTo(rear[0], rear[1]); c.lineTo(bb[0], bb[1]); c.lineTo(seat[0], seat[1]); c.lineTo(rear[0], rear[1]); c.moveTo(bb[0], bb[1]); c.lineTo(head[0], head[1]); c.lineTo(seat[0] + s * 0.05, seat[1] + s * 0.03); c.moveTo(head[0], head[1]); c.lineTo(front[0], front[1]); c.stroke();
    c.strokeStyle = '#2B2A2F'; c.lineWidth = s * 0.06; c.beginPath(); c.moveTo(seat[0] - s * 0.1, seat[1] - s * 0.02); c.lineTo(seat[0] + s * 0.1, seat[1] - s * 0.02); c.stroke();
    c.translate(head[0], head[1] - s * 0.05); c.rotate(bar); c.strokeStyle = '#C9C6C0'; c.lineWidth = s * 0.04;
    c.beginPath(); c.moveTo(0, s * 0.05); c.lineTo(0, -s * 0.1); c.lineTo(-s * 0.12, -s * 0.14); c.stroke();
    c.restore();
    return { seat, head, grips: [head[0] - s * 0.12 * Math.cos(bar), head[1] - s * 0.19] };
  }

  // a document icon with a folded corner. (x, y) top-left, w wide
  function fileIcon(x, y, w, key, o = {}) {
    const h = w * 1.28, f = w * 0.26;
    K.chalk([[x, y], [x + w - f, y], [x + w, y + f], [x + w, y + h], [x, y + h]], key, { closed: true, fill: o.fill ?? '#EBE9E3', w: 3, c: o.line ?? '#59575D', al: 1 });
    K.chalk([[x + w - f, y], [x + w - f, y + f], [x + w, y + f]], key + 'f', { w: 3, c: '#59575D', al: 1 });
    if (o.lines !== false) { const c = g(); c.save(); c.fillStyle = 'rgba(42,26,16,0.35)'; for (let i = 0; i < 4; i++) c.fillRect(x + w * 0.16, y + h * (0.38 + i * 0.13), w * (i === 3 ? 0.4 : 0.66), Math.max(2, w * 0.05)); c.restore(); }
    return { x, y, w, h };
  }

  // back-of-head audience capsules in rows (the crowd watching from in front)
  function crowd(x0, x1, y, rows, size, key, o = {}) {
    const c = g(), R = K.RNG('crowd', key);
    for (let r = 0; r < rows; r++) {
      const s = size * (1 - r * 0.12), yy = y - r * size * 0.42, n = Math.floor((x1 - x0) / (s * 0.62));
      for (let i = 0; i < n; i++) {
        const x = x0 + (i + 0.5 + (r % 2) * 0.5) * (x1 - x0) / n + R.r(-6, 6), h = s * R.r(0.9, 1.1);
        c.save(); c.globalAlpha = o.al ?? 1;
        K.tube([[x, yy], [x, yy - h * 0.55]], h * 0.42 + 4, P.outline); K.tube([[x, yy], [x, yy - h * 0.55]], h * 0.42, o.fill ?? '#5A5650');
        c.restore();
      }
    }
  }

  // a chalk arrow from a to b
  function arrow(ax, ay, bx, by, key, o = {}) {
    K.chalk([[ax, ay], [bx, by]], key, { w: o.w ?? 5, c: o.c ?? P.line, al: 1 });
    const a = Math.atan2(by - ay, bx - ax), L = o.head ?? 22;
    K.chalk([[bx - Math.cos(a - 0.5) * L, by - Math.sin(a - 0.5) * L], [bx, by], [bx - Math.cos(a + 0.5) * L, by - Math.sin(a + 0.5) * L]], key + 'h', { w: o.w ?? 5, c: o.c ?? P.line, al: 1 });
  }

  // a chalk circle drawn on over k (0..1), for circling the punchline
  function circleOn(cx, cy, rx, ry, k, key, o = {}) {
    const pts = []; for (let i = 0; i <= 60; i++) { const a = -2.6 + i / 60 * TAU * 1.08; pts.push([cx + Math.cos(a) * rx * (1 + 0.03 * Math.sin(i)), cy + Math.sin(a) * ry]); }
    const Q = K.subPath(K.still(pts, false, 2.2, key), clamp(k));
    if (Q.length < 2) return;
    const c = g(); c.save(); c.strokeStyle = o.c ?? P.red; c.lineWidth = o.w ?? 8; c.lineCap = 'round'; c.lineJoin = 'round'; K.trace(Q, false); c.stroke(); c.restore();
  }

  // THE VIDEO: a cream chalk STICKMAN whose head is a video screen, the face inside it and a red watch bar along the
  // bottom. Drawn in the stickman proportions (470 units tall), so it reads as a different kind of thing from the capsule
  // people around it. (x, y) = feet, h = height px. o: dir (+1 faces +x), pose (a VPOSES name or {la, ra, ll, rl} angle pairs:
  // 0 = straight down, 90 = toward the facing side, 180 = up), face (grin | smug | sad | wow | hope | closed), watched 0..1
  // (the red bar), glow (0..1 halo), lean (deg), key (chalk wobble key: one per instance), al (alpha), screen(fn) draws
  // inside the screen INSTEAD of the face (gets the screen rect). Returns { head: screen rect, hands: { l, r } }.
  const VPOSES = {
    stand:  { la: [-14, -8], ra: [14, 8], ll: [-12, -4], rl: [12, 4] },
    open:   { la: [-60, -100], ra: [70, 115], ll: [-14, -6], rl: [14, 6] },
    fists:  { la: [-150, -175], ra: [150, 175], ll: [-14, -6], rl: [14, 6] },
    point:  { la: [-14, -8], ra: [95, 100], ll: [-12, -4], rl: [12, 4] },
    reach:  { la: [-20, -10], ra: [80, 70], ll: [-12, -4], rl: [16, 6] },
    shrug:  { la: [-80, -150], ra: [80, 150], ll: [-12, -4], rl: [12, 4] },
    slump:  { la: [-6, -2], ra: [6, 2], ll: [-8, -2], rl: [8, 2] },
    wave:   { la: [-14, -8], ra: [140, 175], ll: [-12, -4], rl: [12, 4] },
    walkA:  { la: [-28, -18], ra: [30, 45], ll: [-26, -12], rl: [28, 8] },
    walkB:  { la: [5, 10], ra: [-6, 4], ll: [-6, -32], rl: [6, 4] },
  };
  function videoMan(x, y, h, o = {}) {
    const c = g(), d = o.dir ?? 1, u = h / 470, key = o.key ?? 'vm', INKV = '#E3DCCE', lw = Math.max(3, 11 * u);
    const p = typeof o.pose === 'object' ? o.pose : (VPOSES[o.pose ?? 'stand'] ?? VPOSES.stand);
    const lean = (o.lean ?? 0) * Math.PI / 180, hipY = -132, neckY = hipY - 125, shY = neckY + 16;
    const rot = ([px, py]) => { const dx = px, dy = py - hipY; return [dx * Math.cos(lean) - dy * Math.sin(lean), hipY + dx * Math.sin(lean) + dy * Math.cos(lean)]; };
    const W = ([px, py]) => [x + d * px * u, y + py * u];
    const seg = (x0, y0, l1, a1, l2, a2) => {
      const r1 = a1 * Math.PI / 180, r2 = a2 * Math.PI / 180, ex = x0 + l1 * Math.sin(r1), ey = y0 + l1 * Math.cos(r1);
      return [[x0, y0], [ex, ey], [ex + l2 * Math.sin(r2), ey + l2 * Math.cos(r2)]];
    };
    const al = o.al ?? 1; if (al <= 0) return null;
    c.save(); c.globalAlpha = al;
    if (o.glow > 0) K.glowAt(x, y - 400 * u, 380 * u, TEAL, 0.35 * o.glow);
    const line = (P, k, up) => K.chalk(P.map((q) => W(up ? rot(q) : q)), key + k, { c: INKV, w: lw, al: 0.95, amt: 0.8 });
    line(seg(0, hipY, 68, p.ll[0], 66, p.ll[1]), 'll'); line(seg(0, hipY, 68, p.rl[0], 66, p.rl[1]), 'rl');
    line([[0, hipY], [0, neckY]], 'sp', true);
    const A1 = seg(0, shY, 62, p.la[0], 58, p.la[1]), A2 = seg(0, shY, 62, p.ra[0], 58, p.ra[1]);
    line(A1, 'la', true); line(A2, 'ra', true);
    // the screen head: 150 x 100 units, centred over the neck
    const hc = W(rot([4, neckY - 56])), hw = 150 * u, hh = 100 * u, R = { x: hc[0] - hw / 2, y: hc[1] - hh / 2, w: hw, h: hh };
    K.chalk(K.rrectPts(R.x, R.y, R.w, R.h, 14 * u), key + 'hd', { closed: true, fill: '#14161C', c: INKV, w: lw, al: 0.95, amt: 0.8 });
    c.save(); c.beginPath(); c.rect(R.x + 6 * u, R.y + 6 * u, R.w - 12 * u, R.h - 12 * u); c.clip();
    if (o.screen) o.screen(R);
    else {
      const cx = R.x + R.w / 2 + d * 5 * u, cy = R.y + R.h * 0.42, f = o.face ?? 'grin';
      c.fillStyle = INKV; c.strokeStyle = INKV; c.lineWidth = 5 * u; c.lineCap = 'round';
      for (const s of [-1, 1]) {
        const ex = cx + s * 22 * u, ey = cy - 6 * u;
        if (f === 'closed') { c.beginPath(); c.moveTo(ex - 8 * u, ey); c.quadraticCurveTo(ex, ey + 6 * u, ex + 8 * u, ey); c.stroke(); }
        else { c.beginPath(); c.arc(ex, ey, (f === 'wow' ? 7 : 5) * u, 0, TAU); c.fill(); }
      }
      const mx = cx, my = cy + 14 * u; c.beginPath();
      if (f === 'sad') { c.moveTo(mx - 18 * u, my + 9 * u); c.quadraticCurveTo(mx, my - 5 * u, mx + 18 * u, my + 9 * u); }
      else if (f === 'smug') { c.moveTo(mx - 16 * u, my + 4 * u); c.quadraticCurveTo(mx + 2 * u, my + 12 * u, mx + 20 * u, my - 4 * u); }
      else if (f === 'wow') { c.arc(mx, my + 4 * u, 7 * u, 0, TAU); }
      else if (f === 'hope') { c.moveTo(mx - 12 * u, my + 2 * u); c.quadraticCurveTo(mx, my + 9 * u, mx + 12 * u, my + 2 * u); }
      else if (f === 'closed') { c.moveTo(mx - 10 * u, my + 4 * u); c.lineTo(mx + 10 * u, my + 4 * u); }
      else { c.moveTo(mx - 20 * u, my - 2 * u); c.quadraticCurveTo(mx, my + 20 * u, mx + 20 * u, my - 2 * u); }
      c.stroke();
    }
    c.restore();
    // the watch bar: a grey track, the red played part and its dot
    const bx = R.x + 12 * u, by = R.y + R.h - 15 * u, bw = R.w - 24 * u, wv = clamp(o.watched ?? 0.03);
    c.fillStyle = 'rgba(227,220,206,0.28)'; c.fillRect(bx, by, bw, 5 * u);
    c.fillStyle = P.red; c.fillRect(bx, by, bw * wv, 5 * u);
    c.beginPath(); c.arc(bx + bw * wv, by + 2.5 * u, 6.5 * u, 0, TAU); c.fill();
    c.restore();
    return { head: R, hands: { l: W(rot(A1[2])), r: W(rot(A2[2])) } };
  }

  const INK = '#141214', CHALK = '#E3DCCE';
  // stickGuru: a chalk stickman with a round head and a tie, on a 470-unit rig, so he stands apart from the capsule people.
  // guru() above is the capsule version (a lanyard and badge).
  // (x, y) = feet, h = px for the kit's 470 units (the figure itself stands ~0.75 h tall).
  //  o: dir (+1 faces +x), pose (a GP name or {la, ra, ll, rl} angle pairs: 0 = straight down, 90 = toward the facing side,
  //  180 = up), face (grin | big | smug | flat | sad | shock), brows (up | frown | worry | puzzle), mask (0 beanie .. 1 down),
  //  lean (deg, toward the facing side), look (eye shift, units), key, al. Returns { head: [x, y], R, hands: { l, r } }.
  const GP = {
    stand:  { la: [-14, -8], ra: [14, 8], ll: [-12, -4], rl: [12, 4] },
    proud:  { la: [-55, 35], ra: [55, -35], ll: [-14, -6], rl: [14, 6] },
    open:   { la: [-60, -100], ra: [70, 115], ll: [-14, -6], rl: [14, 6] },
    holdup: { la: [-14, -8], ra: [125, 168], ll: [-12, -4], rl: [12, 4] },
    point:  { la: [-14, -8], ra: [95, 100], ll: [-12, -4], rl: [12, 4] },
    reach:  { la: [-20, -10], ra: [80, 72], ll: [-12, -4], rl: [16, 6] },
    hush:   { la: [-14, -8], ra: [70, 172], ll: [-12, -4], rl: [12, 4] },
    wave:   { la: [-14, -8], ra: [140, 178], ll: [-12, -4], rl: [12, 4] },
    shrug:  { la: [-80, -150], ra: [80, 150], ll: [-12, -4], rl: [12, 4] },
    carry:  { la: [48, 96], ra: [60, 100], ll: [-12, -4], rl: [12, 4] },
    look:   { la: [-30, -150], ra: [14, 8], ll: [-12, -4], rl: [12, 4] },
  };
  const mixPose = (a, b, k) => { const o = {}; for (const j of ['la', 'ra', 'll', 'rl']) o[j] = [lerp(a[j][0], b[j][0], k), lerp(a[j][1], b[j][1], k)]; return o; };
  const gpose = (n) => (typeof n === 'object' ? n : GP[n] ?? GP.stand);
  // a tiptoe / walk cycle at phase p (0..1) laid over a pose's arms
  const stickWalk = (base, p, amp = 24) => { const s = Math.sin(p * TAU), q = gpose(base); return { la: q.la, ra: q.ra, ll: [-amp * s, -amp * s * 0.4 - (s < 0 ? -18 * s : 0)], rl: [amp * s, amp * s * 0.4 + (s > 0 ? -18 * s : 0)] }; };

  function stickGuru(x, y, h, o = {}) {
    const c = K.ctx, d = o.dir ?? 1, u = h / 470, key = o.key ?? 'gu', lw = Math.max(3, 10 * u), al = o.al ?? 1;
    if (al <= 0) return null;
    const p = gpose(o.pose), lean = (o.lean ?? 0) * Math.PI / 180, hipY = -132, neckY = hipY - 125, shY = neckY + 16, R = 40;
    const rot = ([px, py]) => { const dx = px, dy = py - hipY; return [dx * Math.cos(lean) - dy * Math.sin(lean), hipY + dx * Math.sin(lean) + dy * Math.cos(lean)]; };
    const W = ([px, py]) => [x + d * px * u, y + py * u];
    const seg = (x0, y0, l1, a1, l2, a2) => { const r1 = a1 * Math.PI / 180, r2 = a2 * Math.PI / 180, ex = x0 + l1 * Math.sin(r1), ey = y0 + l1 * Math.cos(r1); return [[x0, y0], [ex, ey], [ex + l2 * Math.sin(r2), ey + l2 * Math.cos(r2)]]; };
    const line = (P, k, up, w = lw) => K.chalk(P.map((q) => W(up ? rot(q) : q)), key + k, { c: CHALK, w, al: 0.96, amt: 0.8 });
    c.save(); c.globalAlpha = al;
    const L1 = seg(0, hipY, 68, p.ll[0], 66, p.ll[1]), L2 = seg(0, hipY, 68, p.rl[0], 66, p.rl[1]);
    line(L1, 'll'); line(L2, 'rl');
    for (const [i, L] of [L1, L2].entries()) line([L[2], [L[2][0] + 26, L[2][1]]], 'ft' + i);          // flat feet, toward the facing side
    line([[0, hipY], [0, neckY]], 'sp', true);
    const A1 = seg(0, shY, 62, p.la[0], 58, p.la[1]), A2 = seg(0, shY, 62, p.ra[0], 58, p.ra[1]);
    line(A1, 'la', true); line(A2, 'ra', true);
    for (const [i, A] of [A1, A2].entries()) {                                                        // three-prong chalk hands
      const a = Math.atan2(A[2][1] - A[1][1], A[2][0] - A[1][0]);
      for (const da of [-0.6, 0, 0.6]) line([A[2], [A[2][0] + Math.cos(a + da) * 15, A[2][1] + Math.sin(a + da) * 15]], 'h' + i + da, true, lw * 0.6);
    }
    // the tie: a knot and a blade, filled
    const tie = [[-7, neckY + 2], [7, neckY + 2], [4, neckY + 13], [9, neckY + 62], [0, neckY + 76], [-9, neckY + 62], [-4, neckY + 13]].map((q) => W(rot(q)));
    c.fillStyle = CHALK; c.beginPath(); tie.forEach((q, i) => (i ? c.lineTo(q[0], q[1]) : c.moveTo(q[0], q[1]))); c.closePath(); c.fill();
    // the head
    const hc = W(rot([0, neckY - R - 1])), r = R * u, mk = clamp(o.mask ?? 0), lx = (o.look ?? 0) * u * d;
    K.chalk(K.ellipsePts(hc[0], hc[1], r, r, 0, 40), key + 'hd', { closed: true, fill: '#1B1A1D', c: CHALK, w: lw, al: 0.96, amt: 0.8 });
    c.strokeStyle = CHALK; c.fillStyle = CHALK; c.lineCap = 'round'; c.lineJoin = 'round';
    const f = o.face ?? 'grin', ex = hc[0] + lx, ey = hc[1] - 6 * u;
    if (mk < 0.6) {                                                                                   // the face
      c.lineWidth = 5.5 * u;
      for (const s of [-1, 1]) { c.beginPath(); c.arc(ex + s * 13 * u, ey, (f === 'shock' ? 7 : 4.6) * u, 0, TAU); c.fill(); }
      const mx = hc[0] + lx, my = hc[1]; c.beginPath();
      if (f === 'big') { c.moveTo(mx - 20 * u, my + 7 * u); c.quadraticCurveTo(mx, my + 38 * u, mx + 20 * u, my + 7 * u); c.closePath(); c.save(); c.fillStyle = '#0C0B0D'; c.fill(); c.restore(); }
      else if (f === 'smug') { c.moveTo(mx - 17 * u, my + 15 * u); c.quadraticCurveTo(mx + 2 * u, my + 25 * u, mx + 21 * u * d, my + 7 * u); }
      else if (f === 'flat') { c.moveTo(mx - 14 * u, my + 17 * u); c.lineTo(mx + 14 * u, my + 15 * u); }
      else if (f === 'sad') { c.moveTo(mx - 16 * u, my + 24 * u); c.quadraticCurveTo(mx, my + 11 * u, mx + 16 * u, my + 24 * u); }
      else if (f === 'shock') { c.arc(mx, my + 19 * u, 7 * u, 0, TAU); }
      else { c.moveTo(mx - 19 * u, my + 9 * u); c.quadraticCurveTo(mx, my + 30 * u, mx + 19 * u, my + 9 * u); }
      c.stroke();
      const BR = { up: [[-21, -20, -7, -24], [7, -24, 21, -20]], frown: [[-21, -24, -7, -17], [7, -17, 21, -24]], worry: [[-21, -17, -7, -24], [7, -24, 21, -17]], puzzle: [[-21, -18, -7, -19], [7, -27, 21, -21]] }[o.brows];
      if (BR) { c.lineWidth = 4 * u; for (const q of BR) { c.beginPath(); c.moveTo(hc[0] + lx + q[0] * u, hc[1] + q[1] * u); c.lineTo(hc[0] + lx + q[2] * u, hc[1] + q[3] * u); c.stroke(); } }
    }
    // the mask: knit, dark, a rolled brim. mk 0 = a beanie on the crown; mk 1 = over the whole head with an eye slot
    if (o.beanie !== false) {                                                                   // o.beanie: false = bare head (hair: true adds tufts)
    const bot = hc[1] + lerp(-r * 0.42, r * 0.98, mk), mr = r + 4 * u;
    c.save(); c.beginPath(); c.arc(hc[0], hc[1], mr, 0, TAU); c.clip();
    c.fillStyle = '#34353E'; c.fillRect(hc[0] - mr, hc[1] - mr, mr * 2, bot - (hc[1] - mr));
    c.strokeStyle = 'rgba(227,220,206,0.16)'; c.lineWidth = 2 * u;                                    // the knit
    for (let i = -4; i <= 4; i++) { c.beginPath(); c.moveTo(hc[0] + i * r * 0.24, hc[1] - mr); c.lineTo(hc[0] + i * r * 0.24, bot); c.stroke(); }
    c.restore();
    K.chalk(K.ellipsePts(hc[0], hc[1], mr, mr, 0, 40, Math.PI, TAU), key + 'mk', { c: CHALK, w: lw * 0.7, al: 0.9, amt: 0.8 });
    if (mk < 0.92) { c.fillStyle = '#4A4B57'; c.strokeStyle = CHALK; c.lineWidth = lw * 0.55; const hw = Math.sqrt(Math.max(0, mr * mr - Math.pow(bot - hc[1], 2))) + 3 * u; c.beginPath(); c.roundRect(hc[0] - hw, bot - 7 * u, hw * 2, 14 * u, 7 * u); c.fill(); c.stroke(); }
    }
    if (mk >= 0.6) {                                                                                  // the eye slot
      const k = clamp((mk - 0.6) / 0.3);
      c.save(); c.globalAlpha = al * k; c.fillStyle = '#1B1A1D'; c.strokeStyle = CHALK; c.lineWidth = lw * 0.5;
      c.beginPath(); c.roundRect(ex - 25 * u, ey - 10 * u, 50 * u, 20 * u, 10 * u); c.fill(); c.stroke();
      c.fillStyle = CHALK; for (const s of [-1, 1]) { c.beginPath(); c.arc(ex + s * 12 * u, ey, (f === 'shock' ? 6.5 : 4.6) * u, 0, TAU); c.fill(); }
      c.restore();
    } else if (mk <= 0.02 && o.hair) {                                                                // never used with the beanie on
      c.lineWidth = lw * 0.7; for (const [a, b2] of [[-8, -14], [0, -2], [8, 12]]) { c.beginPath(); c.moveTo(hc[0] + a * u, hc[1] - r); c.lineTo(hc[0] + b2 * u, hc[1] - r - 18 * u); c.stroke(); }
    }
    c.restore();
    return { head: hc, R: r, hands: { l: W(rot(A1[2])), r: W(rot(A2[2])) } };
  }

  // a camera crash zoom helper: zoom from 1 to z at (fx, fy), holding there, easing over d seconds from t0
  function crash(T, t0, d, fx, fy, z) {
    const k = T < t0 ? 0 : ease((T - t0) / d);
    K.camera(lerp(K.W / 2, fx, k), lerp(K.H / 2, fy, k), lerp(1, z, k));
  }

  return { clamp, ease, easeIn, sine, back, lerp, TEAL, PURPLE, CARD, CARD_D, laptopFace, miniLaptop, miniFilm, guru, ma, helper, hand,
           cursor, padlock, bicycle, fileIcon, crowd, arrow, circleOn, crash, videoMan, VPOSES, stickGuru, GP, mixPose, stickWalk };
};
