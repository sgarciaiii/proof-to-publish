"""Needs: a built project (build.py <project> timeline film), its film/thumbs/thumbs.js (+ concepts.json), Google
Chrome or Chromium (CHROME = its binary) and ImageMagick 7.

Thumbnails, drawn in code with the same capsule kit as the film, so the characters match the film exactly (an image
generator cannot promise that, and often draws hands wrong). Every concept is a function in the project's
film/thumbs/thumbs.js: it draws on a 1920x1080 canvas and returns its words as DOM. Headless Chrome renders the page
at 1280x720 (the canvas scaled 2/3).

    python3 -I thumbs.py <project dir> <output folder> A B C
-> <output>/thumbnails/concept-<X>-<slug>.png + .jpg + .json (pixels measured with ImageMagick, never assumed)
   film/thumbs/concepts.json names each concept: {"A": {"slug": "...", "why": "..."}}

Vertical Shorts (1080x1920, drawn straight on a portrait canvas): the concepts are film/thumbs/shorts.js,
window.SatireShortThumbs[<short name>](K, S, U), U = portrait helpers (room with a floor where you put it, dark).
    python3 -I thumbs.py <project dir> <output folder> --vertical <short name> [...]
-> <output>/shorts/thumbnails/<short name>.png + .json (basename = the Short's MP4)

Needs Google Chrome (or Chromium; set CHROME to its binary) and ImageMagick 7 (`magick`).
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

CHROME = os.environ.get("CHROME") or next((c for c in ("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                                                          shutil.which("google-chrome"), shutil.which("chromium"))
                                                if c and Path(c).exists()), "google-chrome")


def _rel(path, ep):
    try:
        return str(path.relative_to(ep.parent))
    except ValueError:
        return str(path)
PAGE = """<!doctype html>
<html><head><meta charset="utf-8">
<style>
  @font-face { font-family: "Comic Sans MS"; src: local("Comic Sans MS Bold"); font-weight: 700; }
  @font-face { font-family: "SatireMarker"; src: local("Marker Felt"), local("MarkerFelt-Wide"); }
  html, body { margin: 0; width: 1280px; height: 720px; overflow: hidden; background: #000; }
  #stage { position: absolute; left: 0; top: 0; width: 1920px; height: 1080px; transform: scale(0.6666667); transform-origin: 0 0; font-family: "Comic Sans MS"; }
  canvas { position: absolute; inset: 0; }
  .word { position: absolute; white-space: nowrap; font-weight: 700; color: #F5F3EE; line-height: 1;
          text-shadow: 0 8px 0 rgba(0,0,0,0.6), 0 0 46px rgba(0,0,0,0.75); }
</style></head><body><div id="stage"><canvas id="c" width="1920" height="1080"></canvas></div>
<script src="../assets/js/capsule.factory.js"></script>
<script src="../assets/js/satirekit.js"></script>
<script src="thumbs.js"></script>
<script>
  const id = new URLSearchParams(location.search).get("c");
  const K = window.HouseDrawn.capsule(document.getElementById("c"), { FPS: 30 }), S = window.SatireKit(K);
  const words = window.SatireThumbs[id](K, S) || [];
  for (const w of words) { const d = document.createElement("div"); d.className = "word"; d.style.cssText += w.style; d.innerHTML = w.text; document.getElementById("stage").appendChild(d); }
</script></body></html>
"""


def build(ep, lib, ids):
    ep, lib = Path(ep).resolve(), Path(lib)
    tdir = ep / "film" / "thumbs"
    (tdir / "thumb.html").write_text(PAGE)
    meta = json.loads((tdir / "concepts.json").read_text())      # {id: {"slug":..., "why":...}}
    out = lib / "thumbnails"
    out.mkdir(parents=True, exist_ok=True)
    for i in ids:
        png = out / f"concept-{i}-{meta[i]['slug']}.png"
        subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=1",
                        "--window-size=1280,720", "--virtual-time-budget=4000", "--allow-file-access-from-files",
                        f"--screenshot={png}", (tdir / "thumb.html").as_uri() + f"?c={i}"], check=True, capture_output=True)
        jpg = png.with_suffix(".jpg")
        subprocess.run(["magick", str(png), "-quality", "90", str(jpg)], check=True)
        w, h = subprocess.run(["magick", "identify", "-format", "%w %h", str(jpg)], capture_output=True, text=True, check=True).stdout.split()
        png.with_suffix(".json").write_text(json.dumps({"concept": i, "file": jpg.name, "width": int(w), "height": int(h),
                                                        "engine": "code-drawn (capsule kit + satirekit.js), headless Chrome",
                                                        "why": meta[i]["why"], "source": _rel(tdir, ep)}, indent=1))
        print(f"[{i}] {jpg.name}: {w}x{h}")


PAGE_V = """<!doctype html>
<html><head><meta charset="utf-8">
<style>
  @font-face { font-family: "Comic Sans MS"; src: local("Comic Sans MS Bold"); font-weight: 700; }
  @font-face { font-family: "SatireMarker"; src: local("Marker Felt"), local("MarkerFelt-Wide"); }
  @font-face { font-family: "SatireScript"; src: local("Snell Roundhand"), local("SnellRoundhand"); }
  @font-face { font-family: "SatireMono"; src: local("Courier New Bold"), local("Courier New"); font-weight: 700; }
  html, body { margin: 0; width: 1080px; height: 1920px; overflow: hidden; background: #000; }
  #stage { position: absolute; left: 0; top: 0; width: 1080px; height: 1920px; font-family: "Comic Sans MS"; }
  canvas { position: absolute; inset: 0; }
  .word { position: absolute; white-space: nowrap; font-weight: 700; color: #F5F3EE; line-height: 1;
          text-shadow: 0 8px 0 rgba(0,0,0,0.6), 0 0 46px rgba(0,0,0,0.75); }
</style></head><body><div id="stage"><canvas id="c" width="1080" height="1920"></canvas></div>
<script src="../assets/js/capsule.factory.js"></script>
<script src="../assets/js/satirekit.js"></script>
<script src="shorts.js"></script>
<script>
  const id = new URLSearchParams(location.search).get("c");
  const K = window.HouseDrawn.capsule(document.getElementById("c"), { FPS: 30 }), S = window.SatireKit(K), c = K.ctx;
  const U = {
    // the kit's room, re-staged for portrait: its floor line is fixed at y 851, so the floor goes where the concept says
    room(floor, cx = 540, cy = floor * 0.6) {
      const g = c.createRadialGradient(cx, cy, 60, cx, cy, 1300);
      g.addColorStop(0, "#2C2A2F"); g.addColorStop(0.55, K.PAL.wall); g.addColorStop(1, K.PAL.wallEdge);
      c.fillStyle = g; c.fillRect(0, 0, 1080, 1920);
      c.fillStyle = K.PAL.floor; c.fillRect(0, floor, 1080, 1920 - floor);
      K.chalk([[-20, floor], [1100, floor]], "pfloor", { w: 3, al: 0.55, amt: 0.8 });
    },
    dark(a) { c.save(); c.fillStyle = `rgba(0,0,0,${a})`; c.fillRect(0, 0, 1080, 1920); c.restore(); },
    vignette() { c.save(); const v = c.createRadialGradient(540, 860, 500, 540, 860, 1250); v.addColorStop(0, "rgba(0,0,0,0)"); v.addColorStop(1, "rgba(0,0,0,0.6)"); c.fillStyle = v; c.fillRect(0, 0, 1080, 1920); c.restore(); },
  };
  const words = window.SatireShortThumbs[id](K, S, U) || [];
  for (const w of words) { const d = document.createElement("div"); d.className = "word"; d.style.cssText += w.style; d.innerHTML = w.text; document.getElementById("stage").appendChild(d); }
</script></body></html>
"""


def build_vertical(ep, lib, names):
    """One 1080x1920 PNG per Short, basename = the Short's MP4, into <library>/shorts/thumbnails/, + a measured sidecar."""
    ep, lib = Path(ep).resolve(), Path(lib)
    tdir = ep / "film" / "thumbs"
    (tdir / "thumb-v.html").write_text(PAGE_V)
    out = lib / "shorts" / "thumbnails"
    out.mkdir(parents=True, exist_ok=True)
    for n in names:
        png = out / f"{n}.png"
        subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=1",
                        "--window-size=1080,1920", "--virtual-time-budget=4000", "--allow-file-access-from-files",
                        f"--screenshot={png}", (tdir / "thumb-v.html").as_uri() + f"?c={n}"], check=True, capture_output=True)
        w, h = subprocess.run(["magick", "identify", "-format", "%w %h", str(png)], capture_output=True, text=True, check=True).stdout.split()
        png.with_suffix(".json").write_text(json.dumps({"short": n, "file": png.name, "width": int(w), "height": int(h),
                                                        "engine": "code-drawn (capsule kit + satirekit.js), headless Chrome",
                                                        "source": _rel(tdir / "shorts.js", ep)}, indent=1))
        print(f"[{n}] {png}: {w}x{h}")


if __name__ == "__main__":
    if len(sys.argv) < 3 or sys.argv[1] in ("-h", "--help"):
        print(__doc__)
        raise SystemExit(0 if sys.argv[1:2] in (["-h"], ["--help"]) else 2)
    if not (Path(sys.argv[1]) / "film" / "index.html").exists():
        raise SystemExit(f"{sys.argv[1]}/film/index.html is missing: run `build.py {sys.argv[1]} timeline film` first.")
    if "--vertical" in sys.argv:
        i = sys.argv.index("--vertical")
        build_vertical(sys.argv[1], sys.argv[2], sys.argv[i + 1:])
    else:
        build(sys.argv[1], sys.argv[2], sys.argv[3:])
