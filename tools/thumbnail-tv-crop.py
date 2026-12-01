#!/usr/bin/env python3
"""
Thumbnail TV Crop — the 50% test, made mechanical
==================================================
Needs: the Python package Pillow (required; in requirements.txt and requirements-video.txt).

The YouTube TV interface shows only the TOP PORTION of a recommended video's
thumbnail on the home and suggested rows. The viewer must press DOWN on the
remote to reveal the full tile + title. So anything load-bearing in the bottom
half is invisible to a TV viewer deciding whether to press down at all.

This renders a 3-panel contact sheet so `/youtube-thumbnail-review` LOOKS at the
truncated tile instead of imagining it:

  A  full thumbnail                 (reference)
  B  top 50%, full resolution       (what TV shows before the press-down)
  C  top 50% at browse-tile scale   (what actually READS at that size)

Panel C downsamples to tile width then upscales back for viewing — detail
destroyed by the downsample stays destroyed, which is the entire point. A tile
that survives C is legible at browse size; one that doesn't, isn't.

CAVEAT ON THE 50%: that fraction is the prescribed practical test, NOT a
measured YouTube spec. YouTube publishes no truncation ratio and it varies by
TV app version and row type. Treat 50% as a deliberately conservative proxy.
Override with --fraction if a real measurement ever lands.

Usage
-----
  python3 tools/thumbnail-tv-crop.py path/to/thumb.png
  python3 tools/thumbnail-tv-crop.py thumb.png --out /tmp/tv-check.png --fraction 0.5
"""
import argparse
import sys
from pathlib import Path


# Browse-tile widths the review skill already reasons about.
TILE_W_16_9 = 120   # 120x68 mobile browse tile
TILE_W_9_16 = 120   # ~120x213 vertical shelf tile
PAD = 16
LABEL_H = 22
BG = (18, 18, 22)
FG = (235, 235, 240)
RULE = (240, 90, 60)


def _label(draw, xy, text):
    draw.text(xy, text, fill=FG)


def build_sheet(src: Path, out: Path, fraction: float) -> dict:
    from PIL import Image, ImageDraw  # deferred: --help works without Pillow

    img = Image.open(src).convert("RGB")
    w, h = img.size
    ratio = w / h
    is_vertical = ratio < 1.0
    tile_w = TILE_W_9_16 if is_vertical else TILE_W_16_9

    crop_h = max(1, int(h * fraction))
    top = img.crop((0, 0, w, crop_h))

    # Panel C: destroy detail at tile scale, then upscale for human/model viewing.
    tile_h = max(1, round(crop_h * tile_w / w))
    shrunk = top.resize((tile_w, tile_h), Image.LANCZOS)
    # Upscale with NEAREST so we view exactly the surviving pixels, not invented ones.
    view_w = w
    view_h = max(1, round(tile_h * view_w / tile_w))
    tiny = shrunk.resize((view_w, view_h), Image.NEAREST)

    panels = [
        (f"A  FULL {w}x{h}  (reference)", img),
        (f"B  TOP {int(fraction*100)}%  {w}x{crop_h}  (what TV shows before press-down)", top),
        (f"C  TOP {int(fraction*100)}% AT {tile_w}x{tile_h} TILE  (what actually reads)", tiny),
    ]

    sheet_w = w + PAD * 2
    sheet_h = PAD + sum(p[1].size[1] + LABEL_H + PAD for p in panels)
    sheet = Image.new("RGB", (sheet_w, sheet_h), BG)
    draw = ImageDraw.Draw(sheet)

    y = PAD
    for text, panel in panels:
        _label(draw, (PAD, y), text)
        y += LABEL_H
        sheet.paste(panel, (PAD, y))
        # Red rule marking the truncation line on the full reference panel.
        if panel is img:
            draw.line([(PAD, y + crop_h), (PAD + w, y + crop_h)], fill=RULE, width=3)
        y += panel.size[1] + PAD

    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out)
    return {
        "source": str(src),
        "source_size": f"{w}x{h}",
        "orientation": "vertical (9:16-ish)" if is_vertical else "horizontal (16:9-ish)",
        "fraction": fraction,
        "crop_size": f"{w}x{crop_h}",
        "tile_size": f"{tile_w}x{tile_h}",
        "sheet": str(out),
    }


def main():
    ap = argparse.ArgumentParser(description='Needs: the Python package Pillow (required; in requirements.txt and requirements-video.txt).\n\nRender the TV 50%% test as a viewable contact sheet.', formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("image", type=Path, help="thumbnail image (PNG/JPG)")
    ap.add_argument("--out", type=Path, default=None, help="output sheet path")
    ap.add_argument("--fraction", type=float, default=0.5,
                    help="visible top fraction on TV (default 0.5; NOT a published spec)")
    a = ap.parse_args()

    if not a.image.is_file():
        sys.exit(f"ERROR: not a file: {str(a.image)!r} "
                 f"(empty arg or directory? an unquoted/unset shell var lands here)")
    if not 0.05 <= a.fraction <= 0.95:
        sys.exit(f"ERROR: --fraction must be between 0.05 and 0.95, got {a.fraction}")

    out = a.out or a.image.with_name(a.image.stem + "-tvcheck.png")
    try:
        info = build_sheet(a.image, out, a.fraction)
    except OSError as e:
        sys.exit(f"ERROR: could not read {a.image} as an image: {e}")
    for k, v in info.items():
        print(f"{k:<14} {v}")


if __name__ == "__main__":
    main()
