#!/usr/bin/env python3
"""
Needs: Google Chrome or Chromium (required; found automatically on macOS and Linux, or set
CHROME_PATH / pass --chrome). The starter templates load the Inter font from Google Fonts, so a
render without internet falls back to a system sans-serif. No Python packages beyond the standard library.

Thumbnail generator: one render engine for every thumbnail format.

Reads an HTML template, substitutes {{VARS}}, and renders it to a PNG with headless Chrome at an
exact pixel size. This is a GENERATOR, not a locked look: pick or write the layout that wins each
video's click (one-second read, three elements at most) instead of defaulting to one template.

Templates live in tools/thumbnail-templates/ (or --templates-dir, or a path to any .html file).
Each declares its native size with a `<!-- size: WxH -->` comment on line 1 (--width/--height override).
Starter templates: short-text (1080x1920), longform-text (1280x720), longform-face (1280x720).

Usage
-----
  # Shorts (1080x1920) text thumbnail
  python3 tools/thumbnail.py short-text --out render.png \
      --var HEADLINE='THE <span class="hl">ONE</span> SETTING' --var GHOST=ONE \
      --var ACCENT='#FFC83D'

  # Long-form (1280x720) with a face or product photo composited in
  python3 tools/thumbnail.py longform-face --out thumb.png --face ~/Pictures/reaction.png \
      --logo ~/Pictures/logo.png --var WORDMARK='MY CHANNEL' \
      --var HEADLINE='IT <span class="hl">BROKE</span>' --var SUBLINE='Here is why'

  # Any hand-written card
  python3 tools/thumbnail.py path/to/card.html --out card.png --width 1080 --height 1920

Template variables
------------------
- Values are injected as RAW HTML (so you can wrap words in <span class="hl">...</span>).
  Trusted, local use only.
- A token written {{VAR|default text}} uses "default text" when --var VAR is absent; {{VAR}} becomes "".
- --face IMAGE sets FACE (file:// URL), FACE_BG (a CSS url() value) and clears FACE_EMPTY.
- --logo IMAGE sets LOGO (file:// URL) and LOGO_DISPLAY to "block" (the starters hide the logo otherwise).
- The starters also read ACCENT, ACCENT_2 (highlight colours), BASE (background), MUTED (subline)
  and TEXT (headline, chip and wordmark colour).
- Light or dark ground: when BASE is a hex or rgb() colour, its luminance decides the defaults of
  everything you did NOT pass: TEXT (#111114 on a light BASE, #ffffff on a dark one), MUTED,
  GHOST_COLOR (the faint background word), TEXT_SHADOW (none on light), ACCENT/ACCENT_2 (a dark
  orange on light, since the yellow default vanishes on white) and BASE_RGB (the photo scrim in
  longform-face). Any of them passed with --var wins. A BASE it cannot parse keeps the dark defaults
  and says so.

  python3 tools/thumbnail.py longform-text --out t.png --var BASE='#F7F5F0' --var HEADLINE='ONE PAN'
  python3 tools/thumbnail.py longform-text --out t.png --var BASE='#F7F5F0' --var TEXT='#1B3A5C'
"""

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile

TEMPLATES_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "thumbnail-templates")

CHROME_CANDIDATES = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/Applications/Google Chrome Canary.app/Contents/MacOS/Google Chrome Canary",
]
CHROME_ON_PATH = ["google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome"]

SIZE_RE = re.compile(r"<!--\s*size:\s*(\d+)\s*[xX]\s*(\d+)\s*-->")
# Matches {{VAR}} or {{VAR|default text that may contain spaces}}
TOKEN_RE = re.compile(r"\{\{\s*([A-Z0-9_]+)\s*(?:\|([^}]*))?\}\}")


def find_chrome(explicit=None):
    for cand in (explicit, os.environ.get("CHROME_PATH")):
        if cand:
            if os.path.isfile(cand) or shutil.which(cand):
                return shutil.which(cand) or cand
            sys.exit(f"ERROR: Chrome not found at {cand!r}.")
    for path in CHROME_CANDIDATES:
        if os.path.isfile(path):
            return path
    for name in CHROME_ON_PATH:
        found = shutil.which(name)
        if found:
            return found
    sys.exit("ERROR: Google Chrome or Chromium not found. Install it, or set CHROME_PATH / pass --chrome.")


def resolve_template(name, templates_dir):
    # Accept a bare name ("short-text") or a path to an .html file.
    if name.endswith(".html") and os.path.isfile(os.path.expanduser(name)):
        return os.path.abspath(os.path.expanduser(name))
    candidate = os.path.join(templates_dir, name + ".html")
    if os.path.isfile(candidate):
        return candidate
    available = sorted(
        f[:-5] for f in os.listdir(templates_dir) if f.endswith(".html")
    ) if os.path.isdir(templates_dir) else []
    sys.exit(f"ERROR: template '{name}' not found. Available: {', '.join(available) or '(none)'}")


DARK_GROUND = {"TEXT": "#ffffff", "MUTED": "#B8B8C4", "GHOST_COLOR": "#ffffff",
               "TEXT_SHADOW": "0 4px 24px rgba(0,0,0,0.6)", "ACCENT": "#FFC83D", "ACCENT_2": "#FFE08A"}
LIGHT_GROUND = {"TEXT": "#111114", "MUTED": "#4A4A55", "GHOST_COLOR": "#000000",
                "TEXT_SHADOW": "none", "ACCENT": "#D9480F", "ACCENT_2": "#F08C4F"}


def parse_color(value):
    """'#abc', '#aabbcc', '#aabbccdd', 'rgb(r,g,b)' / 'rgba(...)' -> (r, g, b) ints, else None."""
    v = (value or "").strip().lower()
    m = re.fullmatch(r"#([0-9a-f]{3}|[0-9a-f]{6}|[0-9a-f]{8})", v)
    if m:
        h = m.group(1)
        if len(h) == 3:
            h = "".join(c * 2 for c in h)
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    m = re.fullmatch(r"rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*(?:,[^)]*)?\)", v)
    if m:
        return tuple(min(255, int(x)) for x in m.groups())
    return None


def relative_luminance(rgb):
    """WCAG relative luminance, 0 (black) .. 1 (white)."""
    def ch(c):
        c = c / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (ch(c) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def ground_defaults(html, variables):
    """Fill TEXT / MUTED / GHOST_COLOR / TEXT_SHADOW / ACCENT / ACCENT_2 / BASE_RGB from BASE's
    luminance, for every one the caller did not pass. Returns a note describing the choice."""
    base = variables.get("BASE")
    if base is None:
        m = re.search(r"\{\{\s*BASE\s*\|([^}]*)\}\}", html)
        base = m.group(1) if m else None
    if base is None:
        return None
    rgb = parse_color(base)
    if rgb is None:
        return f"BASE {base!r} is not a hex or rgb() colour: using the dark-ground defaults (white text)"
    # Light when dark text out-contrasts white text on this ground (crossover ~0.18).
    light = relative_luminance(rgb) > 0.179
    for key, val in (LIGHT_GROUND if light else DARK_GROUND).items():
        variables.setdefault(key, val)
    variables.setdefault("BASE_RGB", ",".join(str(c) for c in rgb))
    return f"BASE {base} is {'light' if light else 'dark'}: TEXT {variables['TEXT']}"


def substitute(html, variables):
    def repl(m):
        key, default = m.group(1), m.group(2)
        if key in variables:
            return variables[key]
        return default if default is not None else ""
    return TOKEN_RE.sub(repl, html)


def native_size(html):
    m = SIZE_RE.search(html)
    if m:
        return int(m.group(1)), int(m.group(2))
    return 1280, 720  # sane default


def file_url(path, flag):
    p = os.path.abspath(os.path.expanduser(path))
    if not os.path.isfile(p):
        sys.exit(f"ERROR: {flag} image not found: {p}")
    return "file://" + p


def main():
    p = argparse.ArgumentParser(
        description=("Needs: Google Chrome or Chromium (required; CHROME_PATH or --chrome). Internet for the Inter\n"
                     "webfont (optional; falls back to a system sans-serif). Standard library only.\n\n"
                     "Thumbnail generator (HTML template -> PNG via headless Chrome).\n"
                     "Colours: --var BASE=... ACCENT=... ACCENT_2=... MUTED=... TEXT=... ; on a light BASE the\n"
                     "defaults for TEXT (dark), MUTED, ACCENT and the ghost word switch automatically."),
        formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("template", help="Template name (e.g. short-text, longform-face) or path to an .html file")
    p.add_argument("--out", required=True, help="Output PNG path")
    p.add_argument("--var", action="append", default=[], metavar="KEY=VALUE",
                   help="Template variable (repeatable). VALUE may contain raw HTML.")
    p.add_argument("--face", help="Local image to composite as FACE / FACE_BG (photo layouts)")
    p.add_argument("--logo", help="Local image to show as LOGO (starters hide the logo slot without it)")
    p.add_argument("--width", type=int, help="Override render width (px)")
    p.add_argument("--height", type=int, help="Override render height (px)")
    p.add_argument("--templates-dir", default=TEMPLATES_DIR, help="Folder of named templates")
    p.add_argument("--chrome", help="Path to the Chrome/Chromium binary (default: auto, or CHROME_PATH)")
    args = p.parse_args()

    template_path = resolve_template(args.template, args.templates_dir)
    template_dir = os.path.dirname(template_path)

    with open(template_path, "r", encoding="utf-8") as f:
        html = f.read()

    variables = {}
    for pair in args.var:
        if "=" not in pair:
            sys.exit(f"ERROR: --var must be KEY=VALUE, got: {pair}")
        key, value = pair.split("=", 1)
        variables[key.strip()] = value

    if args.face:
        face_url = file_url(args.face, "--face")
        variables["FACE"] = face_url
        variables["FACE_BG"] = f'url("{face_url}")'   # CSS background-image value
        variables["FACE_EMPTY"] = ""                   # hide the placeholder label
    if args.logo:
        variables["LOGO"] = file_url(args.logo, "--logo")
        variables["LOGO_DISPLAY"] = "block"

    width, height = native_size(html)
    if args.width:
        width = args.width
    if args.height:
        height = args.height

    note = ground_defaults(html, variables)
    rendered = substitute(html, variables)

    out_abs = os.path.abspath(os.path.expanduser(args.out))
    os.makedirs(os.path.dirname(out_abs) or ".", exist_ok=True)

    chrome = find_chrome(args.chrome)

    # Write the temp HTML INSIDE the template's folder so relative assets beside it resolve.
    fd, tmp_path = tempfile.mkstemp(suffix=".html", dir=template_dir, prefix=".thumb-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as tf:
            tf.write(rendered)
        cmd = [
            chrome, "--headless", "--disable-gpu", "--hide-scrollbars",
            "--force-device-scale-factor=1",
            f"--window-size={width},{height}",
            # Let pending network work (the webfont fetch) settle before the capture. Without this,
            # headless Chrome screenshots the moment the page counts as loaded, and the webfont is a
            # race it can lose. With `&display=block` a lost race ships a BLANK headline (text laid out,
            # never painted), so templates must use `&display=swap`: a lost race then costs the
            # fallback typeface instead of the whole headline. This budget stops the race from being
            # lost in the first place; headless --screenshot has no document.fonts.ready hook.
            "--virtual-time-budget=5000",
            f"--screenshot={out_abs}",
            "file://" + tmp_path,
        ]
        if os.path.exists(out_abs):
            os.remove(out_abs)  # so a stale file from an earlier run can't pass as this render
        result = subprocess.run(cmd, capture_output=True, text=True)
        if not os.path.isfile(out_abs):
            sys.stderr.write(result.stderr[-2000:] + "\n")
            sys.exit("ERROR: Chrome did not write the screenshot.")
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)

    print(f"OK  {args.template}  {width}x{height}  ->  {out_abs}" + (f"  ({note})" if note else ""))


if __name__ == "__main__":
    main()
