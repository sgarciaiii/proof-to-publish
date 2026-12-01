"""A labelled contact sheet of the film for review: one frame per shot, late in the shot (its cards are in), plus any
extra moments the plan names in SHEET_AT. Frames come from `hyperframes snapshot` (the real runtime), never a mock.
    -> out/frames/at-<t>s.png and out/sheet.jpg
"""
if __name__ == "__main__":                            # a module, not a command: say so before the sibling imports
    import sys as _sys
    print(__doc__)
    print("This is a module of the satire engine; run it through build.py (python3 -I build.py --help).")
    _sys.exit(0 if _sys.argv[1:2] in (["-h"], ["--help"]) else 2)

import importlib.util
import json
import os
import subprocess
from pathlib import Path

HF = "hyperframes@0.8.185"
FONT = os.environ.get("MONTAGE_FONT", "/System/Library/Fonts/Supplemental/Arial.ttf")


def font_args():
    """ImageMagick's montage needs an explicit font file for labels on some systems (macOS); MONTAGE_FONT overrides."""
    return ["-font", FONT] if Path(FONT).exists() else []


def build(ep, extra=()):
    ep = Path(ep)
    data = json.loads((ep / "beats.json").read_text())
    spec = importlib.util.spec_from_file_location("plan", ep / "plan.py")
    plan = importlib.util.module_from_spec(spec); spec.loader.exec_module(plan)
    marks = []
    for b in data["beats"]:
        t = round(b["t0"] + 0.78 * (b["t1"] - b["t0"]), 2)
        marks.append((t, f'{b["beat"]:02d} {b["key"]}'))
    for t, label in list(getattr(plan, "SHEET_AT", [])) + list(extra):
        marks.append((round(t, 2), label))
    marks.sort()
    frames = ep / "out" / "frames"
    frames.mkdir(parents=True, exist_ok=True)
    subprocess.run(["npx", "--yes", HF, "snapshot", "--at", ",".join(f"{t:g}" for t, _ in marks), "--keep", "--no-end",
                    "--describe", "false", "-o", str(frames)], cwd=ep / "film", check=True)
    args = []
    for t, label in marks:
        f = frames / f"at-{t:g}s.png"
        if f.exists():
            args += ["-label", f"{label}  {t:.2f}s", str(f)]
    subprocess.run(["montage", *args, "-tile", "4x", "-geometry", "640x360+6+6", *font_args(), "-pointsize", "22", "-fill", "#eee",
                    "-background", "#111", str(ep / "out" / "sheet.jpg")], check=True)
    print(f"sheet: {len(args) // 3} frames -> {ep / 'out' / 'sheet.jpg'}")
