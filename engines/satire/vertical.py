"""Vertical Shorts (1080x1920) from a project's own drawing code, never a crop of its 16:9 MP4.

A Short is a window [start, end] of the long-form. Its page, <project>/film-v-<name>/index.html, is generated from the
same beats.json + scenes.js as the film and re-composes every shot for portrait:

  - the canvas: each shot shows one or more WINDOWS onto the 1920x1080 design, (sx, sy, sw, sh) drawn at scale k with
    its top-left at (dx, dy) on the 1080x1920 frame. One kit instance draws every window in design coordinates: the
    page pre-multiplies the window's transform into the canvas's setTransform, clips to the window, and runs the
    shot's drawing again for each window (the kit only ever sets absolute transforms, so this is exact, and sharp at
    any k: the drawing is re-rasterised at portrait size, not scaled up from 1920x1080 pixels);
  - the words: every card on screen in the window is either placed IN a window (its plan style, moved with the
    drawing it sits on, optionally adjusted) or FREE (re-laid in portrait coordinates at phone size), or dropped;
  - the clock: the long-form timeline is built exactly as the film's (every card tween at its long-form time) and the
    Short's root timeline scrubs it from start to end (gsap tweenFromTo), so every state at the Short's frame 0 is the
    film's state at `start`. Only the cards' DOM windows (data-start/-duration) are rebased to the Short's 0.

The windows and card placements live in the project's shorts.py (SHORTS = {name: short(...)}); nothing about a
particular project is written here. Steps (build.py): vertical <name> (page + check), vsheet <name> (review stills with
the phone's UI zones drawn on), vrender <name> (picture), vfinish <name> (audio window + rebased SRT +
burned captions + plan.json entry, into the library's shorts/ folder).

shorts.py may also set: LIBRARY (output folder; else $SHORTS_LIBRARY, else <project>/out/library), CAPTIONS (the
caption colour flags passed to tools/shorts-cutter.py), CAPTION_FIX ({spoken line: caption text}), CHANNEL (a label
written into plan.json).
"""
if __name__ == "__main__":                            # a module, not a command: say so before the sibling imports
    import sys as _sys
    print(__doc__)
    print("This is a module of the satire engine; run it through build.py (python3 -I build.py --help).")
    _sys.exit(0 if _sys.argv[1:2] in (["-h"], ["--help"]) else 2)

import importlib.util
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import film
from sheet import font_args

ENGINE = Path(__file__).resolve().parent
TEMPLATE_ROOT = ENGINE.parents[1]                 # the repo root: tools/shorts-cutter.py lives there
SHORTS_CUTTER = TEMPLATE_ROOT / "tools" / "shorts-cutter.py"
HF = "hyperframes@0.8.185"
PW, PH = 1080, 1920
CAPTIONS = ["--highlight", "1AF0AA", "--base", "FFFFFF", "--bg", "06070C"]   # default caption colours; shorts.py CAPTIONS overrides
SAFE = dict(x0=80, x1=950, y0=270, y1=1200)      # must-read band; 1200-1528 is the burned caption band
FLOOR_PX = 34                                    # phone legibility floor (final pixels)


# ---- the vocabulary a project's shorts.py is written in -------------------------------------------------------------
def win(sx, sy, sw, sh, dx, dy, k, soft=True):
    """Show design region (sx, sy, sw, sh) at scale k with its top-left at (dx, dy) on the portrait frame."""
    return [sx, sy, sw, sh, dx, dy, k, soft]


def full(k, cx, cy, top=96, bot=984, px=515, py=735, soft=True):
    """A full-width window (no side seams): design point (cx, cy) lands on portrait (px, py), the centre of the
    must-read band shifted off the right-hand action rail. top/bot bound the design rows shown."""
    sx = cx - px / k
    return win(round(sx, 1), top, round(PW / k, 1), bot - top, 0, round(py - (cy - top) * k, 1), k, soft)


def free(css, text=None):
    """Re-lay the card in portrait coordinates (replaces its plan style). text: only to turn an arrow the new layout
    points elsewhere (the words stay the plan's)."""
    return {"free": css, "text": text}


def add(css, w=0, text=None):
    """Keep the card in window w, appending css to its plan style (design coordinates; later declarations win)."""
    return {"win": w, "add": css, "text": text}


DROP = {"drop": True}


def LS(key, i=0, off=0.0):
    return ("ls", key, i, off)                   # narrator line i of shot `key` starts (+off)


def LE(key, i=0, off=0.0):
    return ("le", key, i, off)                   # ... ends (+off)


def SS(key, off=0.0):
    return ("ss", key, off)                      # shot `key` starts (+off)


def SE(key, off=0.0):
    return ("se", key, off)                      # shot `key` ends (+off)


def CS(cid, off=0.0):
    return ("cs", cid, off)                      # card `cid` appears (+off)


def short(start, end, shots, title, css="", thumb=None, hold_last=None):
    """start/end: time refs (above) or long-form seconds. shots: {shot key: {"win": [windows], "cards": {id: spec}}}.
    hold_last: keep drawing this shot past its end (the Short ends on its hold, not on the next shot)."""
    return dict(start=start, end=end, shots=shots, title=title, css=css, thumb=thumb, hold_last=hold_last)


def library(ep, shorts):
    """Where finished Shorts go: shorts.py LIBRARY, else $SHORTS_LIBRARY, else <project>/out/library."""
    lib = getattr(shorts, "LIBRARY", None) or os.environ.get("SHORTS_LIBRARY")
    return Path(lib).expanduser() if lib else Path(ep) / "out" / "library"


# ---- loading ---------------------------------------------------------------------------------------------------------
def _mod(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def load(ep, name):
    ep = Path(ep).resolve()
    data = json.loads((ep / "beats.json").read_text())
    shorts = _mod(ep / "shorts.py", "shorts")
    if name not in shorts.SHORTS:
        raise SystemExit(f"{ep.name}/shorts.py has no short {name!r} (has: {', '.join(shorts.SHORTS)})")
    return ep, data, shorts, shorts.SHORTS[name]


def resolve(ref, beats):
    if isinstance(ref, (int, float)):
        return float(ref)
    by = {b["key"]: b for b in beats}
    kind = ref[0]
    if kind in ("ls", "le"):
        _, key, i, off = ref
        v = by[key]["vo"][i]
        return round((v["t0"] if kind == "ls" else v["t1"]) + off, 3)
    if kind in ("ss", "se"):
        _, key, off = ref
        return round((by[key]["t0"] if kind == "ss" else by[key]["t1"]) + off, 3)
    if kind == "cs":
        _, cid, off = ref
        for b in beats:
            for c in b["cards"]:
                if c["id"] == cid:
                    return round(c["t0"] + off, 3)
        raise SystemExit(f"no card {cid}")
    raise SystemExit(f"bad time ref {ref}")


def window_of(sh, beats):
    s0, s1 = resolve(sh["start"], beats), resolve(sh["end"], beats)
    shots = [b for b in beats if b["t1"] > s0 and b["t0"] < s1]
    if sh.get("hold_last"):                                  # the Short ends on this shot's hold: nothing after it
        last = next(b["beat"] for b in beats if b["key"] == sh["hold_last"])
        shots = [b for b in shots if b["beat"] <= last]
    return s0, s1, shots


# ---- the page ----------------------------------------------------------------------------------------------------------
def _font_px(style, cls, reg, css=""):
    m = re.findall(r"font-size:\s*(\d+(?:\.\d+)?)px", style or "")
    if m:
        return float(m[-1])
    for c, px in re.findall(r"\.([\w-]+)[^{}]*\{[^}]*?font-size:\s*(\d+)px", css or "")[::-1]:   # the Short's own rules win
        if c in (cls or "").split():
            return float(px)
    for c, px in (("w-script", 104), ("w-marker", 86), ("w-didot", 86), ("w-serif", 78), ("big", 74), ("step", 52),
                  ("lab", 36), ("chk", 46), ("rcpt", 36), ("sticky", 38), ("meterk", 40), ("ctx", 32)):
        if c in (cls or "").split():
            return px
    return {"A": 54, "G": 46, "M": 46, "L": 44}.get(reg, 44)


def build(ep, name, check=True):
    ep, data, shorts, sh = load(ep, name)
    beats, DUR = data["beats"], data["dur"]
    s0, s1, shots = window_of(sh, beats)
    D = round(s1 - s0, 3)
    plan = _mod(ep / "plan.py", "plan")
    out = ep / f"film-v-{name}"
    film.project_files(out, f"{ep.name}-v-{name}", f"{data['title']}: {name}")
    film.copy_js(ep, out)
    shutil.copyfile(ep / "film/assets/js/scenes.js", out / "assets/js/scenes.js")

    lay, wins, frees, tw, warn = {}, [], [], [], []
    for b in shots:
        spec = sh["shots"].get(b["key"])
        if spec is None:
            raise SystemExit(f"short {name}: shot {b['key']} ({b['t0']}-{b['t1']}) is in the window but has no layout")
        ws = spec["win"]
        lay[b["beat"]] = ws
        boxes = [[] for _ in ws]
        for c in b["cards"]:
            if c["t1"] <= s0 or c["t0"] >= s1:
                continue
            cs = spec.get("cards", {}).get(c["id"], {})
            if cs.get("drop"):
                continue
            if cs.get("text"):
                c = dict(c, text=cs["text"])
            a, z = max(c["t0"], s0), min(c["t1"], s1)
            hold = c["t1"] >= s1 - 0.4                                # still up at the end: keep it to the last frame
            if hold:
                z = s1
            if "free" in cs:
                clip, t = film.card(c, style=cs["free"], start=a - s0, dur=z - a, cls=" vfree", hold=hold)
                frees.append(clip)
                px, where = _font_px(cs["free"], c.get("cls"), c["reg"], sh.get("css", "")), "free"
            else:
                w = cs.get("win", 0)
                st = (c.get("style") or "") + (";" + cs["add"] if cs.get("add") else "")
                clip, t = film.card(c, style=st, start=a - s0, dur=z - a, hold=hold)
                boxes[w].append(clip)
                px, where = _font_px(st, c.get("cls"), c["reg"], sh.get("css", "")) * ws[w][6], f"win {w}"
            tw.extend(t)
            if c.get("anim") != "flood" and px < FLOOR_PX:
                warn.append(f"{c['id']} {c['text'][:30]!r}: {px:.0f} px ({where}) is under the {FLOOR_PX} px floor")
        for i, (sx, sy, sw, swh, dx, dy, k, soft) in enumerate(ws):
            wins.append(f'      <div class="vwin" id="vw{b["beat"]:02d}-{i}" data-layout-allow-overflow style="left:{dx}px;top:{dy}px;width:{sw * k:.1f}px;height:{swh * k:.1f}px">'
                        f'<div class="vdes" data-layout-allow-overflow style="transform:scale({k}) translate({-sx}px,{-sy}px)">\n'
                        + "\n".join(boxes[i]) + "\n      </div></div>")

    vo = [dict(v, shot=b["key"]) for b in shots for v in b["vo"] if v["t0"] >= s0 - 0.01 and v["t1"] <= s1 + 0.01]
    cut = [v["text"] for b in shots for v in b["vo"] if (v["t0"] < s0 - 0.01 < v["t1"]) or (v["t0"] < s1 + 0.01 < v["t1"])]
    if cut:
        raise SystemExit(f"short {name}: the window cuts a narrator line: {cut}")

    base_css = film.TEMPLATE.split("<style>")[1].split("@@CSS@@")[0]
    if base_css.count("width: 1920px; height: 1080px") != 1:
        raise SystemExit("film.TEMPLATE changed shape: expected one 1920x1080 body rule")
    base_css = base_css.replace("width: 1920px; height: 1080px", f"width: {PW}px; height: {PH}px")
    hold = next((b for b in beats if b["key"] == sh["hold_last"]), None) if sh.get("hold_last") else None
    vlay = {"s0": s0, "s1": s1, "dur": DUR, "beats": [b["beat"] for b in shots], "win": lay,
            "hold": hold["beat"] if hold else None}
    (out / "assets/js/vlayout.js").write_text("window.SATIRE_VLAYOUT = " + json.dumps(vlay) + ";\n")
    page = (VTEMPLATE.replace("@@BASECSS@@", base_css).replace("@@CSS@@", getattr(plan, "CSS", "") + sh.get("css", ""))
            .replace("@@WINS@@", "\n".join(wins)).replace("@@FREE@@", "\n".join(frees))
            .replace("@@TWEENS@@", "\n      ".join(tw)).replace("@@D@@", f"{D}").replace("@@DUR@@", f"{DUR}")
            .replace("@@S0@@", f"{s0}").replace("@@S1@@", f"{s1}").replace("@@TITLE@@", f"{data['title']}: {name}"))
    (out / "index.html").write_text(page)
    audio_window(ep, name, s0, s1, out / "assets/audio.wav")
    print(f"film-v-{name}/index.html: {s0:.3f}-{s1:.3f} s of the long-form ({D:.2f} s), shots "
          f"{', '.join(b['key'] for b in shots)}; {len(vo)} narrator lines")
    for w in warn:
        print("  ⚠ " + w)
    if check:
        subprocess.run(["npx", "--yes", HF, "check"], cwd=out, check=True)
    return out


def audio_window(ep, name, s0, s1, dest, fade_in=0.12, fade_out=0.45):
    """The Short's sound: the project's mastered mix (out/final.mp4, -14 LUFS) from s0 to s1, short fades at both ends.
    .wav for the preview page; .m4a (AAC 256k) for the delivery mux."""
    src = ep / "out" / "final.mp4"
    D = s1 - s0
    af = f"afade=t=in:st=0:d={fade_in},afade=t=out:st={D - fade_out:.3f}:d={fade_out}"
    dest = Path(dest)
    codec = ["-c:a", "pcm_s16le"] if dest.suffix == ".wav" else ["-c:a", "aac", "-b:a", "256k"]
    subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-ss", f"{s0:.3f}", "-t", f"{D:.3f}", "-i", str(src),
                    "-vn", "-ac", "2", "-ar", "48000", "-af", af, *codec, str(dest)], check=True)
    return dest


def sheet(ep, name, times=None):
    """Review stills of the vertical page (the real runtime), each with the Shorts UI zones (red: top 14%, bottom 20%,
    right 12%) and the burned caption band (amber, y 1200-1528) drawn on -> out/v-<name>/sheet.jpg."""
    ep, data, shorts, sh = load(ep, name)
    s0, s1, shots = window_of(sh, data["beats"])
    if not times:
        times = sorted({round(max(b["t0"], s0) + 0.8 * (min(b["t1"], s1) - max(b["t0"], s0)) - s0, 2) for b in shots}
                       | {0.0, round(s1 - s0 - 0.05, 2)})
    odir = ep / "out" / f"v-{name}" / "snaps"
    if odir.exists():
        shutil.rmtree(odir)
    odir.mkdir(parents=True)
    subprocess.run(["npx", "--yes", HF, "snapshot", "--at", ",".join(f"{t:g}" for t in times), "--keep", "--no-end",
                    "--describe", "false", "-o", str(odir)], cwd=ep / f"film-v-{name}", check=True, capture_output=True)
    args = []
    for t in times:
        f = odir / f"at-{t:g}s.png"
        if not f.exists():
            continue
        g = odir / f"z-{t:g}.png"
        subprocess.run(["magick", str(f), "-fill", "rgba(255,0,0,0.28)", "-draw", "rectangle 0,0 1080,269",
                        "-draw", "rectangle 0,1536 1080,1920", "-draw", "rectangle 951,269 1080,1536",
                        "-fill", "rgba(255,170,0,0.18)", "-draw", "rectangle 0,1200 950,1528",
                        "-stroke", "rgba(0,255,255,0.6)", "-fill", "none", "-draw", "rectangle 80,270 950,1200", str(g)], check=True)
        args += ["-label", f"{t:.2f}s (lf {s0 + t:.2f})", str(g)]
    sheet_path = ep / "out" / f"v-{name}" / "sheet.jpg"
    subprocess.run(["montage", *args, "-tile", "6x", "-geometry", "360x640+6+6", *font_args(),
                    "-pointsize", "20", "-fill", "#eee", "-background", "#111", str(sheet_path)], check=True)
    print(f"sheet: {len(args) // 3} stills -> {sheet_path}")
    return sheet_path


def render(ep, name):
    """Picture only (the delivery sound is muxed at vfinish). Keep the project on a local internal disk: renders from
    some external drives fail with ENOENT. Two workers, so other renders can share the machine."""
    ep = Path(ep).resolve()
    o = ep / "out" / f"v-{name}"
    o.mkdir(parents=True, exist_ok=True)
    subprocess.run(["npx", "--yes", HF, "render", "-o", str(o / "render.mp4"), "--quality", "delivery", "--workers", "2"],
                   cwd=ep / f"film-v-{name}", check=True)
    return o / "render.mp4"


def srt(ep, name, s0, s1, beats, fixes):
    """One cue per narrator line inside the window, rebased to the Short's 0 (narrator lines only: no effect captions),
    proofread through the project's CAPTION_FIX, the tail cue clamped inside the Short."""
    D = s1 - s0
    ts = lambda s: f"{int(s // 3600):02d}:{int(s % 3600 // 60):02d}:{int(s % 60):02d},{int(round(s % 1 * 1000)):03d}"
    cues = []
    for b in beats:
        for v in b["vo"]:
            if v["t0"] >= s0 - 0.01 and v["t1"] <= s1 + 0.01:
                a, z = max(0.0, v["t0"] - s0), min(D - 0.05, v["t1"] - s0)
                cues.append((a, z, fixes.get(v["text"], v.get("shown", v["text"]))))
    return "\n".join(f"{i}\n{ts(a)} --> {ts(z)}\n{t}\n" for i, (a, z, t) in enumerate(cues, 1)), cues


def finish(ep, name):
    """render.mp4 + the audio window + the rebased SRT -> <library>/shorts/<name>.mp4 (captions burned in the CAPTIONS colours
    by tools/shorts-cutter.py passthrough), and this Short's entry in <library>/shorts/plan.json."""
    ep, data, shorts, sh = load(ep, name)
    beats = data["beats"]
    s0, s1, shots = window_of(sh, beats)
    D = round(s1 - s0, 3)
    o = ep / "out" / f"v-{name}"
    m4a = audio_window(ep, name, s0, s1, o / "audio.m4a")
    text, cues = srt(ep, name, s0, s1, beats, getattr(shorts, "CAPTION_FIX", {}))
    lib = library(ep, shorts) / "shorts"
    (lib / "captions").mkdir(parents=True, exist_ok=True)
    srt_path = lib / "captions" / f"{name}.srt"
    srt_path.write_text(text)
    (o / f"{name}.srt").write_text(text)
    if not SHORTS_CUTTER.exists():
        raise SystemExit(f"vfinish needs {SHORTS_CUTTER} (it burns the captions); it is not there")
    subprocess.run(["python3", str(SHORTS_CUTTER), str(o / "render.mp4"), "--mode", "passthrough",
                    "--start", "0", "--end", f"{D}", "--srt", str(srt_path), "--audio", str(m4a), *getattr(shorts, "CAPTIONS", CAPTIONS),
                    "--name", name, "--out-dir", str(lib)], check=True)
    write_plan(ep, name)
    print(f"{lib / (name + '.mp4')}: {D:.2f} s, {len(cues)} caption cues; plan.json updated")


def write_plan(ep, name):
    """This Short's entry in <library>/shorts/plan.json: its window in the long-form, the script lines it spans (the
    narrator's, as captioned, and the on-screen ones: bubbles, asides, labels), its title and its files."""
    ep, data, shorts, sh = load(ep, name)
    beats = data["beats"]
    s0, s1, shots = window_of(sh, beats)
    _, cues = srt(ep, name, s0, s1, beats, getattr(shorts, "CAPTION_FIX", {}))
    on_screen = []
    for b in shots:
        for c in b["cards"]:
            spec = sh["shots"].get(b["key"], {}).get("cards", {}).get(c["id"], {})
            if c["t1"] > s0 and c["t0"] < s1 and not spec.get("drop") and c.get("anim") != "flood" and not c.get("raw"):
                on_screen.append({"G": "bubble", "M": "bubble", "A": "aside"}.get(c["reg"], "label") + ": " + " ".join(c["text"].split()))
    lib = library(ep, shorts) / "shorts"
    pj = lib / "plan.json"
    pl = json.loads(pj.read_text()) if pj.exists() else {}
    pl[name] = {"channel": getattr(shorts, "CHANNEL", ""), "parent": data["title"],
                "window": {"start": s0, "end": s1}, "duration": round(s1 - s0, 3),
                "lines": [c[2] for c in cues], "on_screen": on_screen, "shots": [b["key"] for b in shots],
                "title": sh["title"], "video": f"{name}.mp4", "thumbnail": f"thumbnails/{name}.png",
                "captions": f"captions/{name}.srt"}
    pj.write_text(json.dumps(pl, indent=1, ensure_ascii=False) + "\n")


VTEMPLATE = """<!doctype html>
<!-- GENERATED by engines/satire/vertical.py from ../beats.json + ../shorts.py (@@TITLE@@). Edit those, never this. -->
<html lang="en" data-resolution="portrait">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=1080, height=1920" />
    <script src="https://cdn.jsdelivr.net/npm/gsap@3.14.2/dist/gsap.min.js"></script>
    <style>@@BASECSS@@
      .vwin { position: absolute; overflow: hidden; z-index: 2; }
      .vdes { position: absolute; left: 0; top: 0; width: 1920px; height: 1080px; transform-origin: 0 0; }
      .vfree { white-space: normal; }
@@CSS@@
    </style>
  </head>
  <body>
    <div id="root" data-composition-id="main" data-start="0" data-duration="@@D@@" data-width="1080" data-height="1920">
      <canvas id="art" class="clip" data-start="0" data-duration="@@D@@" data-track-index="0" data-layout-allow-overflow width="1080" height="1920"></canvas>
@@WINS@@
@@FREE@@
      <audio id="vo" class="clip" data-start="0" data-duration="@@D@@" data-track-index="8" data-volume="1" src="assets/audio.wav"></audio>
    </div>
    <script src="assets/js/capsule.factory.js"></script>
    <script src="assets/js/beats.js"></script>
    <script src="assets/js/vlayout.js"></script>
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
        var BEATS = window.SATIRE_BEATS, V = window.SATIRE_VLAYOUT, DUR = @@DUR@@, BG = "#070707", SOFT = 80;
        var cv = document.getElementById("art"), ctx = cv.getContext("2d");
        // every absolute transform the kit sets is pre-multiplied by the current window's (design -> portrait)
        var P = CanvasRenderingContext2D.prototype, rawSet = P.setTransform, rawGet = P.getTransform, BASE = new DOMMatrix();
        ctx.setTransform = function (a, b, c, d, e, f) {
          var m = typeof a === "object" ? DOMMatrix.fromMatrix(a) : new DOMMatrix([a, b, c, d, e, f]), r = BASE.multiply(m);
          rawSet.call(ctx, r.a, r.b, r.c, r.d, r.e, r.f);
        };
        ctx.resetTransform = function () { ctx.setTransform(1, 0, 0, 1, 0, 0); };
        ctx.getTransform = function () { return BASE.inverse().multiply(rawGet.call(ctx)); };
        var K = window.HouseDrawn.capsule(cv, { FPS: 30, W: 1920, H: 1080 });
        // the kit's post() = vignette + letterbox bars; portrait keeps the vignette and drops the bars, so a window may
        // show design rows above 96 or below 984 (the room carries on there)
        K.STYLE.post = function () {
          var c = K.ctx; c.save(); c.setTransform(1, 0, 0, 1, 0, 0);
          var v = c.createRadialGradient(960, 540, 1080 * 0.35, 960, 540, 1920 * 0.62);
          v.addColorStop(0, "rgba(0,0,0,0)"); v.addColorStop(1, "rgba(0,0,0,0.55)");
          c.fillStyle = v; c.fillRect(-1920, -1080, 5760, 3240); c.restore();
        };
        var byBeat = {}; BEATS.forEach(function (b) { byBeat[b.beat] = b; });
        var SHOTS = V.beats.map(function (n) { return byBeat[n]; });
        function shotAt(t) {
          if (V.hold != null && t >= byBeat[V.hold].t0) return byBeat[V.hold];
          var b = SHOTS[0];
          for (var i = 0; i < SHOTS.length; i++) if (t >= SHOTS[i].t0) b = SHOTS[i];
          return b;
        }
        function fade(x, y, w, h, vertical, toward) {         // soften a window edge into the field
          var g = vertical ? ctx.createLinearGradient(0, y, 0, y + h) : ctx.createLinearGradient(x, 0, x + w, 0);
          g.addColorStop(toward ? 1 : 0, "rgba(7,7,7,1)"); g.addColorStop(toward ? 0 : 1, "rgba(7,7,7,0)");
          ctx.fillStyle = g; ctx.fillRect(x, y, w, h);
        }
        function render(t) {
          var b = shotAt(t), T = t - b.t0, u = T / (b.t1 - b.t0);
          BASE = new DOMMatrix(); rawSet.call(ctx, 1, 0, 0, 1, 0, 0);
          ctx.fillStyle = BG; ctx.fillRect(0, 0, 1080, 1920);
          (V.win[b.beat] || []).forEach(function (w) {
            var sx = w[0], sy = w[1], sw = w[2], sh = w[3], dx = w[4], dy = w[5], k = w[6], ww = sw * k, wh = sh * k;
            ctx.save(); rawSet.call(ctx, 1, 0, 0, 1, 0, 0); ctx.beginPath(); ctx.rect(dx, dy, ww, wh); ctx.clip();
            BASE = new DOMMatrix().translateSelf(dx, dy).scaleSelf(k, k).translateSelf(-sx, -sy);
            window.SATIRE_VIEW = [sx, sy, sx + sw, sy + sh];      // a scene may skip costly drawing wholly outside this window
            K.frame(t, function () { window.SatireScenes.draw(K, b, T, u); });
            window.SATIRE_VIEW = null;
            BASE = new DOMMatrix(); rawSet.call(ctx, 1, 0, 0, 1, 0, 0);
            if (w[7]) {
              if (dy > 0) fade(dx, dy, ww, SOFT, true, false);
              if (dy + wh < 1920) fade(dx, dy + wh - SOFT, ww, SOFT, true, true);
              if (dx > 0) fade(dx, dy, SOFT, wh, false, false);
              if (dx + ww < 1080) fade(dx + ww - SOFT, dy, SOFT, wh, false, true);
            }
            ctx.restore();
          });
        }
        var tl = gsap.timeline({ paused: true });
        var clock = { t: 0 };
        tl.to(clock, { t: DUR, duration: DUR, ease: "none", onUpdate: function () { render(clock.t); } }, 0);
      @@TWEENS@@
        // the Short is the long-form's clock scrubbed from @@S0@@ to @@S1@@: frame 0 is the film's frame at @@S0@@
        var main = gsap.timeline({ paused: true });
        main.add(tl.tweenFromTo(@@S0@@, @@S1@@, { ease: "none" }), 0);
        render(@@S0@@);
        window.__timelines = window.__timelines || {};
        window.__timelines["main"] = main;
      })();
    </script>
  </body>
</html>
"""
