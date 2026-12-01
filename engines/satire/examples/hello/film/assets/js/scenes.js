// hello: the canvas drawing of every shot in ../../../plan.py, as a pure function of time.
// draw(K, b, T, u): K = the capsule kit, b = the shot (key, ev = named moments in shot seconds, vo = [[t0, t1], ...] of
// its narrator lines), T = seconds into the shot, u = T / its length. Words are DOM (the plan's cards), never drawn here.
(function () {
  let S = null;
  const W = 1920, H = 1080;
  const push = (K, u, z = 1.04) => K.camera(W / 2, H / 2, 1 + (z - 1) * S.sine(u));

  const DRAW = {
    // a dark room, one capsule person at a desk who looks up when the first line ends
    intro(K, b, T, u) {
      push(K, u);
      K.room('night');
      K.desk(700, K.FLOOR, 520, { screen: 'prompt', dir: -1 });
      K.creator(980, K.FLOOR, 430, { pose: 'stand', face: T >= (b.ev.look ?? 99) ? 'wow' : 'neutral', key: 'me', dir: -1 });
    },

    // two drawn files on a blank stage; the chalk stickman arrives for the punchline
    idea(K, b, T, u) {
      push(K, u, 1.03);
      K.room('night', { window: false, clock: false });
      S.fileIcon(520, 380, 180, 'f1');
      S.fileIcon(780, 380, 180, 'f2');
      const g = S.clamp((T - (b.ev.guru ?? 99)) / 0.4);
      if (g > 0) S.stickGuru(1300 + (1 - S.ease(g)) * 300, K.FLOOR, 640, { pose: 'open', face: 'shock', dir: -1, key: 'guru', al: g });
    },

    // the end card's embers
    end(K) { K.endCardArt(); },
  };

  window.SatireScenes = {
    draw(K, b, T, u) {
      if (!S) S = window.SatireKit(K);
      (DRAW[b.key] || ((K) => K.blank()))(K, b, T, u);
    },
  };
})();
