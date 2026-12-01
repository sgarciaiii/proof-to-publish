"""The film step: build/jobs.json plus traced art -> film/index.html, ready for HyperFrames.

    film.build(ep) -> Path to <ep>/film/index.html

Solves: packing one compiled timeline into a self-contained, picture-only composition (the audio is muxed by the master
step, so nothing here carries a track the mix replaces). Does not cover: compiling the scene, tracing, or rendering.
Failure mode if misapplied: building from a jobs.json older than the art it names; a re-trace needs a re-compile first.

The skin comes from jobs.json, so swapping a skin is a recompile and a rebuild, never a re-trace. Masks stay alpha-only:
the runtime tints them with the skin's colours while it draws.
"""
import json
import shutil
from pathlib import Path
from urllib.parse import quote

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ENGINE = Path(__file__).resolve().parent
GSAP_URL = "https://cdn.jsdelivr.net/npm/gsap@3.14.2/dist/gsap.min.js"

ALPHA_SOLID = 128            # a hand pixel with at least this alpha counts as hand
EDGE_FIT = 120               # PNG px of sleeve edge, counted back from the cut, the forearm direction is fitted to
CLOTH_MAX_CHROMA = 32        # RGB spread; the sleeve is grey, skin is not
SLAB_INSET = 4               # PNG px kept clear of the sleeve's edge in that band
SLAB_LEN = 150               # PNG px of real sleeve, running back from the cut, that the runtime repeats down the forearm

YOUTUBE_RED = (255, 0, 0, 255)   # rule: like and subscribe graphics are YouTube red and white, never skin-coloured
WHITE = (255, 255, 255, 255)
SUBSCRIBE_H = 84                 # px on a 1920-wide frame


def _read_json(path, what, fix):
    if not path.is_file():
        raise SystemExit(f"{what}: {path} does not exist. {fix}")
    try:
        return json.loads(path.read_text())
    except json.JSONDecodeError as e:
        raise SystemExit(f"{what}: {path} is not valid JSON ({e}). {fix}")


def measure_arm(png: Path) -> dict:
    """The forearm where the PNG cuts it off, so the runtime can carry the sleeve on from there.

    Returns, in PNG px: axis (unit vector along the forearm, away from the hand), p1 (where the lower edge meets the
    cut), p2 (where the upper edge meets it), dir_lower and dir_upper (unit vectors along those two edges at the cut), width (across the forearm at the cut), slab [r0, r1] and slab_len (the band
    of whole sleeve, r px across the forearm from p1, running slab_len back up it) and colour (that band's mean).
    """
    try:
        with Image.open(png) as im:
            rgba = np.asarray(im.convert("RGBA")).astype(np.float32)
    except OSError as e:
        raise SystemExit(f"hand {png.name}: cannot read {png} ({e}). Restore it from git in the engine's hands/ folder.")
    solid = rgba[..., 3] >= ALPHA_SOLID
    h, w = solid.shape
    bottom = np.nonzero(solid[-1])[0]
    right = np.nonzero(solid[:, -1])[0]
    if not len(bottom):
        raise SystemExit(f"hand {png.name}: nothing reaches the bottom edge, so there is no sleeve cut to extend. Fix: regenerate the hand with its sleeve running off the bottom right.")

    # lower edge: the left limit of the sleeve in the last rows; upper edge: the top limit in the last columns
    rows = np.arange(h - EDGE_FIT, h)
    lower_x = np.array([np.nonzero(solid[y])[0][0] if solid[y].any() else np.nan for y in rows])
    good = ~np.isnan(lower_x)
    slope_x_per_y = np.polyfit(rows[good], lower_x[good], 1)[0]
    lower_dir = np.array([slope_x_per_y, 1.0])
    p1 = np.array([float(bottom[0]), float(h)])

    if len(right):
        columns = np.arange(w - EDGE_FIT, w)
        upper_y = np.array([np.nonzero(solid[:, x])[0][0] if solid[:, x].any() else np.nan for x in columns])
        good = ~np.isnan(upper_y)
        slope_y_per_x = np.polyfit(columns[good], upper_y[good], 1)[0]
        upper_dir = np.array([1.0, slope_y_per_x])
        p2 = np.array([float(w), float(right[0])])
    else:  # the sleeve leaves through the bottom edge only
        upper_dir = lower_dir
        p2 = np.array([float(bottom[-1] + 1), float(h)])

    axis = lower_dir / np.hypot(*lower_dir) + upper_dir / np.hypot(*upper_dir)
    axis /= np.hypot(*axis)
    normal = np.array([axis[1], -axis[0]])  # from the lower edge across to the upper edge
    width = float((p2 - p1) @ normal)
    if width <= 0:
        raise SystemExit(f"hand {png.name}: the sleeve's edges do not make a forearm (width {width:.0f} px). Fix: regenerate the hand with its sleeve running off the bottom right.")

    cloth = solid & (rgba[..., :3].max(axis=-1) - rgba[..., :3].min(axis=-1) < CLOTH_MAX_CHROMA)

    def inside(u, r):
        """Is the point u px back up the forearm from p1, r px across it, solid grey sleeve (not skin, not board)?"""
        x, y = p1 - axis * u + normal * r
        return 0 <= int(x) < w and 0 <= int(y) < h and bool(cloth[int(y), int(x)])

    # the slab: the widest band of whole sleeve running SLAB_LEN back from the cross-section through p1
    run_start, best = None, (0, 0)
    for r in range(0, int(width) + 2):
        whole = all(inside(u, r) for u in range(3, SLAB_LEN, 4))
        if whole and run_start is None:
            run_start = r
        if run_start is not None and (not whole or r == int(width) + 1):
            if r - run_start > best[1] - best[0]:
                best = (run_start, r)
            run_start = None
    best = (best[0] + SLAB_INSET, best[1] - SLAB_INSET)   # the keyed edge is partly see-through; keep clear of it
    if best[1] - best[0] < width / 2:
        raise SystemExit(f"hand {png.name}: only {best[1] - best[0]} px of whole sleeve across a {width:.0f} px forearm behind the cut. Fix: regenerate the hand with more sleeve showing.")

    ys, xs = np.nonzero(solid)
    along = (xs - p1[0]) * axis[0] + (ys - p1[1]) * axis[1]
    across = (xs - p1[0]) * normal[0] + (ys - p1[1]) * normal[1]
    near = (along > -SLAB_LEN) & (along < 0) & (across > best[0]) & (across < best[1])
    colour = rgba[ys[near], xs[near]][:, :3].mean(axis=0)
    return {
        "axis": [round(float(v), 5) for v in axis],
        "p1": [round(float(v), 2) for v in p1],
        "p2": [round(float(v), 2) for v in p2],
        "dir_lower": [round(float(v), 5) for v in lower_dir / np.hypot(*lower_dir)],
        "dir_upper": [round(float(v), 5) for v in upper_dir / np.hypot(*upper_dir)],
        "width": round(width, 2),
        "slab": [best[0], best[1]],
        "slab_len": SLAB_LEN,
        "colour": [round(float(v), 1) for v in colour],
    }


def make_subscribe(path: Path) -> tuple[int, int]:
    """A YouTube-red pill with a white play mark and SUBSCRIBE in Inter. PNG, so no font loads in the browser."""
    ss = 2  # drawn at twice the frame size, so a smaller frame still gets clean edges
    h = SUBSCRIBE_H * ss
    font_file = ENGINE / "fonts" / "Inter-Bold.ttf"
    if not font_file.is_file():
        raise SystemExit(f"font file missing: {font_file}. Restore it from git in the engine's fonts/ folder.")
    font = ImageFont.truetype(str(font_file), int(h * 0.42))
    text = "SUBSCRIBE"
    mark_w = int(h * 0.58)
    pad = int(h * 0.36)
    w = pad + mark_w + int(h * 0.22) + int(font.getlength(text)) + pad
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, w - 1, h - 1], radius=h // 2, fill=YOUTUBE_RED)
    mark_h = int(mark_w * 0.72)
    mx, my = pad, (h - mark_h) // 2
    d.rounded_rectangle([mx, my, mx + mark_w, my + mark_h], radius=int(mark_h * 0.26), fill=WHITE)
    cx, cy, r = mx + mark_w / 2, my + mark_h / 2, mark_h * 0.26
    d.polygon([(cx - r * 0.8, cy - r), (cx - r * 0.8, cy + r), (cx + r, cy)], fill=YOUTUBE_RED)
    d.text((pad + mark_w + int(h * 0.22), h / 2), text, font=font, fill=WHITE, anchor="lm")
    im.save(path)
    return w // ss, h // ss


TEMPLATE = """<!doctype html>
<!-- GENERATED by whiteboard-engine/film.py from build/jobs.json. Edit scene.js and rebuild, never this. -->
<html lang="en" data-resolution="@@RESOLUTION@@">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=@@W@@, height=@@H@@" />
    <script src="@@GSAP@@"></script>
    <style>
      * { margin: 0; padding: 0; box-sizing: border-box; }
      html, body { width: @@W@@px; height: @@H@@px; overflow: hidden; background: @@BOARD@@; }
      #root { position: relative; width: 100%; height: 100%; }
      #stage { position: absolute; left: 0; top: 0; width: @@W@@px; height: @@H@@px; }
    </style>
  </head>
  <body>
    <div id="root" data-composition-id="main" data-start="0" data-duration="@@DUR@@" data-width="@@W@@" data-height="@@H@@">
      <canvas id="stage" class="clip" data-start="0" data-duration="@@DUR@@" data-track-index="0" width="@@W@@" height="@@H@@"></canvas>
    </div>
    <script src="assets/film-data.js"></script>
    <script src="assets/timeline.js"></script>
    <script src="assets/runtime.js"></script>
    <script>
      (function () {
        var clock = { t: 0 };
        var tl = gsap.timeline({ paused: true });
        tl.to(clock, { t: @@DUR@@, duration: @@DUR@@, ease: "none", onUpdate: function () { WB.draw(clock.t); } }, 0);
        window.__timelines = window.__timelines || {};
        window.__timelines["main"] = tl;
      })();
    </script>
  </body>
</html>
"""


def build(ep: Path) -> Path:
    ep = Path(ep)
    film = _read_json(ep / "build" / "jobs.json", "film", "Run the film step first (python3 -I build.py <ep> film).")
    for key in ("jobs", "cams", "dur", "frame", "skin"):
        if key not in film:
            raise SystemExit(f"film: {ep}/build/jobs.json has no {key!r}. Re-run the film step (python3 -I build.py <ep> film).")

    out = ep / "film"
    assets = out / "assets"
    if assets.exists():
        shutil.rmtree(assets)
    (assets / "art").mkdir(parents=True)
    (assets / "hand").mkdir()

    art = {}
    jobs = film["jobs"]
    for job in jobs:
        if job["kind"] not in ("art", "text") or job["src"] in art:
            continue
        src = job["src"]
        traced_dir = ep / "build" / "traced"
        traced = _read_json(traced_dir / f"{src}.json", f"film: traced art {src!r}", "Run the `trace` step for it.")
        art[src] = {k: traced.get(k) for k in ("w", "h", "strokes", "scribble", "pen_width", "scribble_width", "glyphs")}
        for kind in ("ink", "fill"):
            mask = traced_dir / f"{src}.{kind}.png"
            if kind == "fill" and not job.get("fill_role"):
                continue
            if not mask.is_file():
                raise SystemExit(f"film: traced art {src!r} has no {mask.name} in {traced_dir}. Fix: run the `trace` step for it.")
            shutil.copyfile(mask, assets / "art" / mask.name)

    logos = {}
    for job in jobs:
        if job["kind"] != "logo":
            continue
        asset = ep / job["asset"]
        if not asset.is_file():
            raise SystemExit(f"film: logo {job['id']!r} points at {asset}, which does not exist. Put the file there, or fix S.logo in scene.js.")
        if job["asset"] not in logos:
            (assets / "logos").mkdir(exist_ok=True)
            name = f"{len(logos)}-{asset.name}"
            shutil.copyfile(asset, assets / "logos" / name)
            logos[job["asset"]] = f"assets/logos/{quote(name)}"   # a URL: a # or ? in a filename must not cut it short
        job["film_asset"] = logos[job["asset"]]

    hands = _read_json(ENGINE / "hands" / "hands.json", "film: the hand list", "Restore it from git in the engine's hands/ folder.")
    name = film["skin"]["hand"]
    if name not in hands:
        raise SystemExit(f"film: the skin asks for hand {name!r}, which hands.json does not list ({', '.join(hands)}). Set the skin's hand to one of those.")
    variant = hands[name]
    png = ENGINE / "hands" / variant["file"]
    if not png.is_file():
        raise SystemExit(f"film: hand {name!r} points at {png}, which does not exist. Restore it from git in the engine's hands/ folder.")
    shutil.copyfile(png, assets / "hand" / variant["file"])
    hand = {"tip": variant["tip"], "scale": variant["scale"], "film_file": f"assets/hand/{variant['file']}", "arm": measure_arm(png)}

    subscribe = None
    if any(job["kind"] == "subscribe" for job in jobs):
        w, h = make_subscribe(assets / "subscribe.png")
        subscribe = {"film_file": "assets/subscribe.png", "w": w, "h": h}

    data = {
        "frame": film["frame"], "dur": film["dur"], "jobs": jobs, "cams": film["cams"], "skin": film["skin"],
        "art": art, "hand": hand, "subscribe": subscribe,
    }
    (assets / "film-data.js").write_text("window.FILM = " + json.dumps(data, separators=(",", ":")) + ";\n")
    for name in ("runtime.js", "timeline.js"):
        shutil.copyfile(ENGINE / "js" / name, assets / name)

    w, h = film["frame"]["w"], film["frame"]["h"]
    page = (TEMPLATE.replace("@@GSAP@@", GSAP_URL).replace("@@W@@", str(w)).replace("@@H@@", str(h))
            .replace("@@DUR@@", f"{film['dur']:.3f}").replace("@@BOARD@@", film["skin"]["board"])
            .replace("@@RESOLUTION@@", "portrait" if h > w else "landscape"))
    index = out / "index.html"
    index.write_text(page)
    return index
