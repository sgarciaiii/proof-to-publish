"""beats.json -> <project>/film/index.html (HyperFrames root composition).

  - one full-frame <canvas> clip, drawn by the capsule kit (vendor/capsule.factory.js) through the project's
    film/assets/js/scenes.js,
    driven by ONE linear clock tween (every frame is a function of t alone);
  - every word as its own timed DOM clip with a stable id (Studio-editable), animated on its child span;
  - the narration as one <audio id="vo"> clip, so the Studio preview and the render carry the voice. The FINAL sound
    (narration + ducked music + effects) is mixed by mix.py and replaces the render's audio at the master.
Generated: edit plan.py / scenes.js / this file, never index.html.
"""
if __name__ == "__main__":                            # a module, not a command: say so before the sibling imports
    import sys as _sys
    print(__doc__)
    print("This is a module of the satire engine; run it through build.py (python3 -I build.py --help).")
    _sys.exit(0 if _sys.argv[1:2] in (["-h"], ["--help"]) else 2)

import html
import json
import shutil
from pathlib import Path

ENGINE = Path(__file__).resolve().parent
KIT = ENGINE / "vendor" / "capsule.factory.js"
PROTO = ENGINE / "proto"          # the two HyperFrames project files every film folder needs (CLI pinned in package.json)


def esc(s):
    return "<br>".join(html.escape(x, quote=True) for x in s.split("\n"))


def project_files(film, pid, title):
    """The HyperFrames project files every film folder needs (pinned CLI 0.8.185), copied once."""
    (film / "assets/js").mkdir(parents=True, exist_ok=True)
    for f in ("hyperframes.json", "package.json"):
        if not (film / f).exists():
            shutil.copyfile(PROTO / f, film / f)
    if not (film / "meta.json").exists():
        (film / "meta.json").write_text(json.dumps({"id": pid, "name": title}, indent=2) + "\n")


def copy_js(ep, film):
    """The drawing code (kit, satirekit; the project's scenes.js stays where it is) and the shot clock, beats.js."""
    beats = json.loads((ep / "beats.json").read_text())["beats"]
    shutil.copyfile(KIT, film / "assets/js/capsule.factory.js")
    shutil.copyfile(ENGINE / "satirekit.js", film / "assets/js/satirekit.js")
    slim = [{"beat": b["beat"], "key": b["key"], "t0": b["t0"], "t1": b["t1"], "ev": b["ev"],
             "vo": [[f["t0"] - b["t0"], f["t1"] - b["t0"]] for f in b["vo"]]} for b in beats]
    (film / "assets/js/beats.js").write_text("window.SATIRE_BEATS = " + json.dumps(slim) + ";\n")


def card(c, style=None, start=None, dur=None, cls="", hold=False):
    """One plan card -> (its DOM clip, its GSAP tweens). The 16:9 film calls it with the defaults; the vertical Shorts
    (vertical.py) re-place it: `style` replaces the plan's style, `start`/`dur` are the clip's window on the Short's
    clock (the tweens stay on the long-form clock, which the Short scrubs), `cls` adds classes, and `hold` drops the
    exit fade (a card still on screen when the Short ends stays readable to the last frame)."""
    tw = []

    def tween(s):
        tw.append(s)

    cid, t0, t1, reg = c["id"], c["t0"], c["t1"], c["reg"]
    sp = f"#{cid} > span"
    anim = c.get("anim", "fade")
    body = c["text"] if c.get("raw") else esc(c["text"])     # raw: the plan wrote HTML on purpose
    if anim == "type":
        inner = f'<span id="{cid}-x"></span>'
    elif anim == "count":
        first = {"pct": f'{c["from"]}%', "k": str(c["from"])}.get(c.get("fmt"), str(c["from"]))
        inner = f'<span id="{cid}-x">{esc(first)}</span>'
    elif anim == "strike":
        inner = f'<span>{body}<i class="strike" id="{cid}-k"></i></span>'
    elif anim == "flood":
        inner = body                                          # many absolutely placed spans, already built
    else:
        inner = f"<span>{body}</span>"
    st = c.get("style") if style is None else style
    style = f' style="{st}"' if st else ""
    attrs = c.get("attrs", "")
    if anim == "flood":                                       # texture, overlapping on purpose: not reading text
        attrs += " data-layout-allow-overlap data-layout-ignore"
    s0, d0 = (t0, t1 - t0) if start is None else (start, dur)
    clip = (f'      <div id="{cid}" class="clip t reg-{reg} {c.get("cls", "")}{cls}" data-start="{s0:.3f}" '
            f'data-duration="{d0:.3f}" data-track-index="{ {"A": 3, "G": 2, "M": 2, "L": 4}.get(reg, 5) }"{style}{attrs}>{inner}</div>')
    if anim == "fade":
        tween(f'tl.fromTo("{sp}", {{ opacity: 0 }}, {{ opacity: 1, duration: 0.25, ease: "power2.out" }}, {t0:.3f});')
    elif anim == "pop":
        tween(f'tl.fromTo("{sp}", {{ opacity: 0, scale: 0.55 }}, {{ opacity: 1, scale: 1, duration: 0.3, ease: "back.out(1.7)" }}, {t0:.3f});')
    elif anim == "slam":
        tween(f'tl.fromTo("{sp}", {{ opacity: 0, scale: 1.8 }}, {{ opacity: 1, scale: 1, duration: 0.2, ease: "power3.out" }}, {t0:.3f});')
    elif anim == "stamp":
        r = c.get("rot", -8)
        tween(f'tl.fromTo("{sp}", {{ opacity: 0, scale: 2.6, rotation: {r - 14} }}, {{ opacity: 1, scale: 1, rotation: {r}, duration: 0.16, ease: "power4.in" }}, {t0:.3f});')
    elif anim == "drop":
        tween(f'tl.fromTo("{sp}", {{ opacity: 0, y: -90 }}, {{ opacity: 1, y: 0, duration: 0.35, ease: "power3.out" }}, {t0:.3f});')
    elif anim == "type":
        txt, d = json.dumps(c["text"]), c.get("type_d", max(0.3, 0.045 * len(c["text"])))
        tween(f'tl.to({{ p: 0 }}, {{ p: 1, duration: {d:.3f}, ease: "none", onUpdate() {{ const s = {txt}; '
              f'document.getElementById("{cid}-x").textContent = s.slice(0, Math.round(this.progress() * s.length)); }} }}, {t0:.3f});')
    elif anim == "count":
        a, z, d = c["from"], c["to"], c.get("count_d", 0.8)
        fmt = c.get("fmt", "int")
        tween(f'tl.to({{ p: 0 }}, {{ p: 1, duration: {d:.3f}, ease: "power2.out", onUpdate() {{ const v = {a} + ({z} - {a}) * this.progress(); '
              f'document.getElementById("{cid}-x").textContent = window.satireFmt(v, "{fmt}"); }} }}, {t0:.3f});')
    elif anim == "strike":
        tween(f'tl.fromTo("{sp}", {{ opacity: 0 }}, {{ opacity: 1, duration: 0.2, ease: "power2.out" }}, {t0:.3f});')
        tween(f'tl.fromTo("#{cid}-k", {{ scaleX: 0 }}, {{ scaleX: 1, duration: 0.22, ease: "power2.out" }}, {c["strike_at"]:.3f});')
    elif anim == "flood":                                     # stagger in DOM order (the plan seeded the order)
        tween(f'tl.fromTo("{sp}", {{ scale: 0.3 }}, {{ scale: 1, duration: 0.18, ease: "back.out(1.6)", stagger: {c.get("each", 0.03)} }}, {t0:.3f});')
        tween(f'tl.fromTo("#{cid}", {{ opacity: 0 }}, {{ opacity: 1, duration: 0.05 }}, {t0:.3f});')
    if c.get("set_at") is not None:                           # swap one element's text at a moment (3 views -> 4)
        d, el, new = t1 - t0, c["set_id"], json.dumps(c["set_text"])
        tween(f'tl.to({{ p: 0 }}, {{ p: 1, duration: {d:.3f}, ease: "none", onUpdate() {{ const t = {t0:.3f} + this.progress() * {d:.3f}, '
              f'e = document.getElementById("{el}"); if (!e.dataset.was) e.dataset.was = e.textContent; '
              f'e.textContent = t >= {c["set_at"]:.3f} ? {new} : e.dataset.was; }} }}, {t0:.3f});')
    if not hold and not c.get("keep") and reg not in ("T", "D", "C") and anim != "none":
        tween(f'tl.to("{sp}", {{ opacity: 0, duration: 0.18, ease: "power2.in" }}, {t1 - 0.18:.3f});')
    return clip, tw


def build(ep, extra_css=""):
    ep = Path(ep)
    data = json.loads((ep / "beats.json").read_text())
    DUR, beats = data["dur"], data["beats"]
    film = ep / "film"
    project_files(film, ep.name, data["title"])
    clips, tw = [], []

    def tween(s):
        tw.append(s)

    for b in beats:
        for c in b["cards"]:
            clip, t = card(c)
            clips.append(clip)
            tw.extend(t)

    # the last 0.6 s fade to black
    clips.append(f'      <div id="end-fade" class="clip" data-start="{DUR - 0.6:.3f}" data-duration="0.6" data-track-index="6" '
                 f'style="position:absolute;inset:0;z-index:5"><div id="end-fade-k" style="position:absolute;inset:0;background:#000"></div></div>')
    tween(f'tl.fromTo("#end-fade-k", {{ opacity: 0 }}, {{ opacity: 1, duration: 0.55, ease: "power1.in" }}, {DUR - 0.6:.3f});')

    copy_js(ep, film)
    shutil.copyfile(ep / "vo" / "vo.wav", film / "assets/vo.wav")
    audio = f'      <audio id="vo" class="clip" data-start="0" data-duration="{DUR}" data-track-index="8" data-volume="1" src="assets/vo.wav"></audio>'
    page = (TEMPLATE.replace("@@CLIPS@@", "\n".join(clips)).replace("@@AUDIO@@", audio)
            .replace("@@TWEENS@@", "\n      ".join(tw)).replace("@@DUR@@", f"{DUR}").replace("@@CSS@@", extra_css)
            .replace("@@TITLE@@", html.escape(data["title"])))
    (film / "index.html").write_text(page)
    print(f"index.html: {len(clips)} visual clips, {len(tw)} tweens, {DUR} s")


TEMPLATE = """<!doctype html>
<!-- GENERATED by engines/satire/film.py from ../beats.json (@@TITLE@@). Edit plan.py / scenes.js, never this. -->
<html lang="en" data-resolution="landscape">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=1920, height=1080" />
    <script src="https://cdn.jsdelivr.net/npm/gsap@3.14.2/dist/gsap.min.js"></script>
    <style>
      @font-face { font-family: "Comic Sans MS"; src: local("Comic Sans MS"); font-weight: 400; }
      @font-face { font-family: "Comic Sans MS"; src: local("Comic Sans MS Bold"); font-weight: 700; }
      * { margin: 0; padding: 0; box-sizing: border-box; }
      html, body { margin: 0; width: 1920px; height: 1080px; overflow: hidden; background: #000; }
      #root { position: relative; width: 100%; height: 100%; font-family: "Comic Sans MS"; }
      #art { position: absolute; inset: 0; width: 100%; height: 100%; display: block; z-index: 0; }
      .t { position: absolute; white-space: nowrap; z-index: 2; }
      .t > span { display: inline-block; position: relative; }
      .reg-A { font-size: 54px; color: rgba(227, 220, 206, 0.86); }   /* 54: the critic measured 44 at the phone's reading floor */
      .reg-G, .reg-M { font-size: 46px; color: #141214; }
      .reg-G > span, .reg-M > span { background: #EBE9E3; border-radius: 30px; padding: 12px 30px 18px; box-shadow: 0 6px 0 rgba(0, 0, 0, 0.35); }
      .reg-M > span { background: #F0D8C2; }
      .reg-G > span::after, .reg-M > span::after { content: ""; position: absolute; bottom: -26px; left: var(--tail, 44px);
        border-left: 14px solid transparent; border-right: 14px solid transparent; border-top: 28px solid #EBE9E3; }
      .reg-M > span::after { border-top-color: #F0D8C2; }
      .tail-r > span::after { left: auto; right: var(--tail, 44px); }
      .reg-L { font-weight: 700; font-size: 44px; color: #E3DCCE; }
      .reg-T { top: 330px; left: 0; right: 0; text-align: center; font-size: 210px; font-weight: 700; color: #EBE9E3; text-shadow: 0 0 30px rgba(235, 233, 227, 0.25); }
      .reg-D { top: 640px; left: 0; right: 0; text-align: center; font-size: 60px; color: #EBE9E3; }
      .reg-C { top: 730px; left: 0; right: 0; text-align: center; font-size: 60px; font-weight: 700; color: #F24B35; }
      .strike { position: absolute; left: -6%; right: -6%; top: 52%; height: 10px; border-radius: 6px; background: #F24B35; transform-origin: left center; }
      .center { left: 0; right: 0; text-align: center; }
@@CSS@@
    </style>
  </head>
  <body>
    <div id="root" data-composition-id="main" data-start="0" data-duration="@@DUR@@" data-width="1920" data-height="1080">
      <canvas id="art" class="clip" data-start="0" data-duration="@@DUR@@" data-track-index="0" data-layout-allow-overflow width="1920" height="1080"></canvas>
@@CLIPS@@
@@AUDIO@@
    </div>
    <script src="assets/js/capsule.factory.js"></script>
    <script src="assets/js/beats.js"></script>
    <script src="assets/js/satirekit.js"></script>
    <script src="assets/js/scenes.js"></script>
    <script>
      window.satireFmt = function (v, f) {
        if (f === "k") return v >= 1e6 ? (v / 1e6).toFixed(1) + "M" : v >= 1e3 ? (v >= 1e4 ? Math.round(v / 1e3) : (v / 1e3).toFixed(1)) + "K" : String(Math.round(v));
        if (f === "money") return "$" + Math.round(v).toLocaleString("en-US");
        if (f === "pct") return Math.round(v) + "%";
        return Math.round(v).toLocaleString("en-US");
      };
      (function () {
        var BEATS = window.SATIRE_BEATS, DUR = @@DUR@@;
        var K = window.HouseDrawn.capsule(document.getElementById("art"), { FPS: 30 });
        function render(t) {
          var b = BEATS[BEATS.length - 1];
          for (var i = 0; i < BEATS.length; i++) if (t < BEATS[i].t1) { b = BEATS[i]; break; }
          var T = t - b.t0, u = T / (b.t1 - b.t0);
          K.frame(t, function () { window.SatireScenes.draw(K, b, T, u); });
        }
        var tl = gsap.timeline({ paused: true });
        var clock = { t: 0 };
        tl.to(clock, { t: DUR, duration: DUR, ease: "none", onUpdate: function () { render(clock.t); } }, 0);
      @@TWEENS@@
        render(0);
        window.__timelines = window.__timelines || {};
        window.__timelines["main"] = tl;
      })();
    </script>
  </body>
</html>
"""
