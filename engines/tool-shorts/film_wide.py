"""beats.json -> film/index.html at 1920x1080: the tool-Short look, landscape, for long-forms.

A plan opts in with WIDE = True (build.py routes to this file; film.py stays the vertical page, untouched). Same kinetic
type and off-white canvas. The differences a long-form needs:

- Type and card share the frame side by side (zone "left"/"right" + layout "right"/"left"), or stacked (zone "low" +
  layout "top"), or type alone (zone "center"). Plans alternate these so the frame is not one layout for ten minutes.
- Cards seam in one direction: entry from the right, exit to the left, so the film has a current.
- Cards live in the Short's components.py and draw in the same 1080x860 design box as the vertical cards.

Generated: edit plan.py, components.py or this file, never index.html.
"""
if __name__ == "__main__":                            # a module, not a command: say so before the imports
    import sys as _sys
    print(__doc__)
    print("This is a module of the tool-shorts engine; run it through build.py (python3 -I build.py --help).")
    _sys.exit(0 if _sys.argv[1:2] in (["-h"], ["--help"]) else 2)

import html
import json
import shutil
from pathlib import Path

from film import ACCENT, FILL, Page, esc, local_components, project_files, push, tokens

W, H = 1920, 1080
BOX_W, BOX_H = 1080, 860
ZONES = {"left": (50, 200, 700, 680), "right": (1170, 200, 700, 680), "low": (120, 800, 1680, 240), "center": (200, 240, 1520, 600)}
LAYOUTS = {"right": (800, 110, 1.0), "left": (40, 110, 1.0), "top": (490, 24, 0.87)}
ENTRY_X, EXIT_X = 90, -90
MIN_GROUP = 1.0


def chunks(words, cap=5):
    """on-screen groups: break after , . ? ! or at `cap` words. words = [((word, style), time)]."""
    g, cur = [], []
    for w in words:
        cur.append(w)
        if len(cur) >= cap or w[0][0][-1] in ",.?!":
            g.append(cur); cur = []
    if cur:
        g.append(cur)
    if len(g) > 1 and len(g[-1]) == 1 and len(g[-2]) < cap:   # no orphan word
        last = g.pop()
        g[-1] += last
    return g


def kinetic(pg, c):
    words = tokens(c["text"])
    t0, t_end, t1 = c["t0"], c["end_at"], c["t1"]
    wts = [len(w) + 3 for w, _ in words]
    tot, acc, times = sum(wts), 0.0, []
    for x in wts:                                   # each word lands as the narrator reaches it (character-weighted)
        times.append(t0 + (t_end - t0) * acc / tot)
        acc += x
    x0, y0, w, h = ZONES[c["zone"]]
    raw = chunks(list(zip(words, times)), cap=5 if c["zone"] in ("left", "right") else 7)
    groups = []                                     # a group that would flash by rides with the next one
    for i, grp in enumerate(raw):
        nxt = raw[i + 1][0][1] if i + 1 < len(raw) else t1
        if groups and groups[-1][-1] == "short":
            groups[-1] = groups[-1][0] + grp, "short" if nxt - groups[-1][0][0][1] < MIN_GROUP else "ok"
        else:
            groups.append((grp, "short" if nxt - grp[0][1] < MIN_GROUP else "ok"))
    groups = [g for g, _ in groups]
    if len(groups) > 1 and t1 - groups[-1][0][1] < MIN_GROUP:
        last = groups.pop()
        groups[-1] += last
    zcls = " kc" if c["zone"] == "center" else ""
    for gi, grp in enumerate(groups):
        g0 = grp[0][1] - 0.05
        opening = gi == 0 and t0 < 0.5              # frame 0 is the feed thumbnail: the hook is already there
        if opening:
            g0 = 0.0
        g1 = groups[gi + 1][0][1] - 0.06 if gi + 1 < len(groups) else t1
        span = (g1 - g0) * 0.55                     # all words in by 55% of the window, so the whole phrase reads
        n = len(grp)
        grp = [(wd, g0 + span * k / max(1, n - 1) if n > 1 else g0) for k, (wd, _) in enumerate(grp)]
        cid = pg.uid("k")
        spans = "".join(f'<span id="{cid}-{wi}" class="w {st}">{esc(wd)}</span>' for wi, ((wd, st), _) in enumerate(grp))
        pg.clip(cid, g0, g1, 2, spans, cls="ktype" + zcls, style=f"left:{x0}px;width:{w}px;top:{y0}px;height:{h}px")
        for wi, (_, at) in enumerate(grp):
            if opening:
                continue
            pg.t(f'tl.fromTo("#{cid}-{wi}", {{ opacity: 0, y: 22 }}, {{ opacity: 1, y: 0, duration: 0.22, ease: "power3.out" }}, {max(g0, at - 0.04):.3f});')
        push(pg, cid, g0, g1, 1.03)
        pg.fade_out(f"#{cid}", g1 - 0.14, 0.12)


def visual(pg, c, extra):
    cid = pg.uid("v")
    x, y, s = LAYOUTS[c.get("layout", "right")]
    inner = extra[c["kind"]](pg, c, cid)
    inner = f'<div class="box" style="transform:scale({s})">{inner}</div>'
    pg.clip(cid, c["t0"], c["t1"], 1, inner, cls="vis", style=f"left:{x}px;top:{y}px;width:{BOX_W * s:.0f}px;height:{BOX_H * s:.0f}px")
    pg.t(f'tl.fromTo("#{cid}", {{ opacity: 0, x: {ENTRY_X} }}, {{ opacity: 1, x: 0, duration: 0.38, ease: "power4.out" }}, {c["t0"]:.3f});')
    pg.t(f'tl.to("#{cid}", {{ opacity: 0, x: {EXIT_X}, duration: 0.2, ease: "power4.in" }}, {c["t1"] - 0.2:.3f});')
    push(pg, cid, c["t0"], c["t1"], 1.03)


def counter(pg, ep, beats):
    """a plan's FEATURES = {shot key: label} draws "3 of 17 Models" top-left, from that shot until the next feature or STOPS shot."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("wide_plan", Path(ep) / "plan.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    feats, stops = getattr(m, "FEATURES", {}), getattr(m, "STOPS", ())
    n, cur = 0, None
    marks = []
    for b in beats:
        if b["key"] in feats:
            n += 1
            marks.append([b["t0"], None, n, feats[b["key"]]])
        elif b["key"] in stops and marks and marks[-1][1] is None:
            marks[-1][1] = b["t0"]
        if b["key"] in feats and len(marks) > 1 and marks[-2][1] is None:
            marks[-2][1] = b["t0"]
    for t0, t1, k, label in marks:
        cid = pg.uid("c")
        pg.clip(cid, t0 + 0.1, t1 if t1 else beats[-1]["t1"], 4, f'<b>{k}</b> of {len(feats)} &nbsp;{esc(label)}', cls="wcount")
        pg.fade_in(f"#{cid}", t0 + 0.1, 0.2)


def build(ep, watermark=""):
    ep = Path(ep)
    data = json.loads((ep / "beats.json").read_text())
    DUR, beats = data["dur"], data["beats"]
    film = ep / "film"
    project_files(film, ep.name, data["title"])
    pg = Page()
    extra, css = local_components(ep)
    for b in beats:
        for c in b["cards"]:
            kinetic(pg, c) if c["reg"] == "K" else visual(pg, c, extra)
    counter(pg, ep, beats)
    pg.clip("end-fade", DUR - 0.5, DUR, 6, '<div id="end-fade-k"></div>', style="inset:0;width:auto")
    pg.t(f'tl.fromTo("#end-fade-k", {{ opacity: 0 }}, {{ opacity: 1, duration: 0.45, ease: "power1.in" }}, {DUR - 0.5:.3f});')
    shutil.copyfile(ep / "vo" / "vo.wav", film / "assets/vo.wav")
    audio = f'      <audio id="vo" class="clip" data-start="0" data-duration="{DUR}" data-track-index="8" data-volume="1" src="assets/vo.wav"></audio>'
    page = (TEMPLATE.replace("@@CLIPS@@", "\n".join(pg.clips)).replace("@@AUDIO@@", audio)
            .replace("@@TWEENS@@", "\n      ".join(pg.tw)).replace("@@DUR@@", f"{DUR}").replace("@@ACCENT@@", ACCENT).replace("@@FILL@@", FILL)
            .replace("@@TITLE@@", html.escape(data["title"])).replace("@@LOCALCSS@@", css))
    (film / "index.html").write_text(page)
    print(f"index.html: {len(pg.clips)} clips, {len(pg.tw)} tweens, {DUR} s")


TEMPLATE = """<!doctype html>
<!-- GENERATED by engines/tool-shorts/film_wide.py from ../beats.json (@@TITLE@@). Edit plan.py / components.py, never this. -->
<html lang="en" data-resolution="landscape">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=1920, height=1080" />
    <script src="https://cdn.jsdelivr.net/npm/gsap@3.14.2/dist/gsap.min.js"></script>
    <style>
      * { margin: 0; padding: 0; box-sizing: border-box; }
      html, body { width: 1920px; height: 1080px; overflow: hidden; background: #F6F6F3; }
      #root { position: relative; width: 100%; height: 100%; font-family: "Helvetica Neue", Helvetica, Arial, sans-serif; color: #111;
        background: radial-gradient(circle, rgba(0,0,0,0.09) 1.6px, transparent 1.8px) 0 0 / 44px 44px, radial-gradient(ellipse at 50% 45%, #FFFFFF 0%, #F1F1EE 75%); }
      .clip { position: absolute; }
      .ktype { display: flex; flex-wrap: wrap; justify-content: center; align-content: center; align-items: baseline; gap: 6px 16px; text-align: center; z-index: 3; }
      .w { display: inline-block; line-height: 1.08; }
      .w.light { font-size: 58px; font-weight: 400; color: #62625B; }
      .w.bold { font-size: 90px; font-weight: 800; color: #111; letter-spacing: -1.5px; }
      .w.ital { font-size: 72px; font-weight: 600; font-style: italic; color: #111; }
      .kc .w.light { font-size: 76px; } .kc .w.bold { font-size: 124px; letter-spacing: -3px; } .kc .w.ital { font-size: 96px; }
      .wcount { left: 44px; top: 36px; font-size: 34px; color: #62625B; background: #fff; border-radius: 30px; padding: 10px 26px; box-shadow: 0 8px 20px rgba(0,0,0,0.08); z-index: 4; white-space: nowrap; } .wcount b { color: #B4532F; }
      .vis { z-index: 1; }
      .box { position: absolute; left: 0; top: 0; width: 1080px; height: 860px; transform-origin: 0 0; }
      #end-fade-k { position: absolute; inset: 0; background: #000; }
@@LOCALCSS@@
    </style>
  </head>
  <body>
    <div id="root" data-composition-id="main" data-start="0" data-duration="@@DUR@@" data-width="1920" data-height="1080">
@@CLIPS@@
@@AUDIO@@
    </div>
    <script>
      (function () {
        var tl = gsap.timeline({ paused: true });
      @@TWEENS@@
        tl.set({}, {}, @@DUR@@);
        window.__timelines = window.__timelines || {};
        window.__timelines["main"] = tl;
      })();
    </script>
  </body>
</html>
"""
