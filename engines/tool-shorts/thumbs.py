#!/usr/bin/env python3
"""Code-drawn 1080x1920 Short thumbnails in the film's own look, rendered by headless Chrome.

Needs: a Short folder with its own thumbs.py (a CONCEPTS list; copy examples/hello/thumbs.py), Google Chrome or
Chromium (CHROME = its binary) and ImageMagick (`montage`). It does not need the Short to be built.

    python3 -I thumbs.py <short dir>        # reads <short>/thumbs.py CONCEPTS -> <short>/out/thumbs/<key>.png + sheet.jpg

A concept is {"key", "lines": [(style, text)], "art": html, "text_top": px}. style: light | bold | tpill (the black pill; film.py already owns .pill). The art reuses
film.py's parts (phone, laptop, qr_svg) and its stylesheet, so a thumbnail matches the Short exactly.
"""
import html
import importlib.util
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import film  # noqa: E402

CHROME = os.environ.get("CHROME") or next((c for c in ("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                                                          shutil.which("google-chrome"), shutil.which("chromium"))
                                                if c and Path(c).exists()), "google-chrome")
FILM_CSS = re.search(r"<style>(.*?)</style>", film.TEMPLATE, re.S).group(1).replace("@@ACCENT@@", film.ACCENT).replace("@@FILL@@", film.FILL)
THUMB_CSS = """
      html, body { margin: 0; }
      #t { position: relative; width: 1080px; height: 1920px; overflow: hidden; font-family: "Helvetica Neue", Helvetica, Arial, sans-serif;
        background: radial-gradient(circle, rgba(0,0,0,0.09) 1.6px, transparent 1.8px) 0 0 / 44px 44px, radial-gradient(ellipse at 50% 45%, #FFFFFF 0%, #EDEDEA 78%); }
      .block { position: absolute; left: 70px; right: 70px; text-align: center; z-index: 5; }
      .light { font-size: 86px; font-weight: 400; color: #4A4A47; line-height: 1.08; }
      .bold { font-size: 150px; font-weight: 800; color: #111; letter-spacing: -3px; line-height: 1.0; }
      .tpill { display: inline-block; margin-top: 18px; background: #111; color: #fff; font-size: 104px; font-weight: 800; padding: 8px 40px 18px; border-radius: 22px; letter-spacing: -1px; }
      .art { position: absolute; left: 0; top: 0; width: 1080px; height: 1920px; }
      .art > * { position: absolute; }
"""


def page(c):
    rows = "".join(f'<div><span class="{st}">{html.escape(tx)}</span></div>' for st, tx in c["lines"])
    return (f'<!doctype html><html><head><meta charset="utf-8"><style>{FILM_CSS}{THUMB_CSS}</style></head><body>'
            f'<div id="t"><div class="art">{c["art"]}</div><div class="block" style="top:{c.get("text_top", 230)}px">{rows}</div></div></body></html>')


def build(ep):
    ep = Path(ep).resolve()
    spec = importlib.util.spec_from_file_location("short_thumbs", ep / "thumbs.py")
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    out = ep / "out" / "thumbs"
    out.mkdir(parents=True, exist_ok=True)
    pngs = []
    for c in m.CONCEPTS:
        h = out / f"{c['key']}.html"
        h.write_text(page(c))
        png = out / f"{c['key']}.png"
        subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=1",
                        "--window-size=1080,1920", f"--screenshot={png}", h.as_uri()], check=True, capture_output=True)
        pngs.append(png)
        print(png)
    subprocess.run(["montage", *map(str, pngs), "-tile", f"{len(pngs)}x1", "-geometry", "324x576+8+8", "-background", "#111",
                    str(out / "sheet.jpg")], check=True)
    print(out / "sheet.jpg")


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] in ("-h", "--help"):
        print(__doc__)
        raise SystemExit(0 if sys.argv[1:2] in (["-h"], ["--help"]) else 2)
    if not (Path(sys.argv[1]) / "thumbs.py").exists():
        raise SystemExit(f"{Path(sys.argv[1]) / 'thumbs.py'} is missing: write the Short's CONCEPTS there "
                         f"(copy {HERE / 'examples/hello/thumbs.py'}).")
    build(sys.argv[1])
