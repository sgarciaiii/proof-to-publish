"""Words that write on by hand: real Inter, traced glyph by glyph.

    labels.trace_label(text, out_dir, id, size) -> dict

Same shape as trace.trace_image plus "size" (the font px asked for) and "glyphs":
[[start_stroke, end_stroke), ...] in reading order, one per non-blank character,
end exclusive. The ink mask is
the font's own rendering, not a re-drawn skeleton, and it comes from a bundled
file, so the font cannot silently fall back.
"""
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ENGINE = Path(__file__).resolve().parent
if str(ENGINE) not in sys.path:
    sys.path.insert(0, str(ENGINE))  # ahead of the stdlib's own module called `trace`

import trace  # noqa: E402

FONT_FILE = ENGINE / "fonts" / "Inter-Bold.ttf"
SPUR_FACTOR = 0  # a glyph's short arms are real (the bar of a t): keep them, or the reveal pen must be far wider


def load_font(size: int) -> ImageFont.FreeTypeFont:
    if not FONT_FILE.is_file():
        raise SystemExit(
            f"font file missing: fonts/{FONT_FILE.name} (looked at {FONT_FILE}). "
            f"Restore it from git in the engine's fonts/ folder; labels never fall back to another font."
        )
    return ImageFont.truetype(str(FONT_FILE), size)


def pad(size: int) -> int:
    return math.ceil(size * 0.2)


def trace_label(text: str, out_dir: Path, id: str, size: int) -> dict:
    font = load_font(size)
    if not text.strip():
        raise SystemExit(f"label {id!r}: the text is blank, so there is nothing to write. Give it some words.")
    margin = pad(size)
    ascent, descent = font.getmetrics()
    w = math.ceil(font.getlength(text)) + 2 * margin
    h = ascent + descent + 2 * margin
    baseline = margin + ascent

    mask = np.zeros((h, w), np.float32)
    strokes, glyphs = [], []
    for i, char in enumerate(text):
        if char.isspace():
            continue
        # where this glyph lands once everything before it, kerning included, is set
        x = margin + font.getlength(text[:i + 1]) - font.getlength(char)
        canvas = Image.new("L", (w, h), 0)
        ImageDraw.Draw(canvas).text((x, baseline), char, font=font, fill=255, anchor="ls")
        coverage = np.asarray(canvas, np.float32) / 255
        mask = np.maximum(mask, coverage)
        drawn = coverage >= 0.5
        if not drawn.any():
            raise SystemExit(
                f"label {id!r}: {char!r} draws nothing at size {size} in {FONT_FILE.name}. "
                f"Raise the size or remove the character."
            )
        ordered = trace.order_strokes(trace.strokes_from_mask(drawn, SPUR_FACTOR))
        glyphs.append([len(strokes), len(strokes) + len(ordered)])
        strokes += ordered

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    trace.write_mask(out_dir / f"{id}.ink.png", mask)
    trace.write_mask(out_dir / f"{id}.fill.png", np.zeros((h, w), np.float32))
    return {
        "id": id,
        "w": w,
        "h": h,
        "size": size,
        "strokes": trace.as_lists(strokes),
        "fill_role": None,
        "scribble": [],
        "glyphs": glyphs,
        "pen_width": trace.reveal_width(mask > 0, strokes, w, h),
        "scribble_width": 0,
    }
