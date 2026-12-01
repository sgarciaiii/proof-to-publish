#!/usr/bin/env python3
"""Frozen-footage check: prove every video clip in a HyperFrames composition actually has CONTENT in it.

Needs: ffmpeg (required). Reads a HyperFrames composition (index.html with <video data-start
data-duration data-media-start> clips); no HyperFrames install is needed to run the check itself.

WHY
---
A clip can sit on frozen source (a stalled screen recording, a paused window) while every structure
check, snapshot, layout pass and contrast pass comes back clean. Without this, only the rendered
master exposes it, after the render time is spent.

The blind spot is structural: motion-density-check.py counts "a playing video IS motion" and adds the
clip's whole span to the motion timeline. That is right for its question (does the SCREEN change?) and
exactly wrong for this one. A `<video>` whose source window happens to be frozen satisfies the motion
gate by construction. This check is that gate's complement: motion-density asks whether the composition
animates, this asks whether the FOOTAGE moves. A passing structure check says nothing about whether a
clip has content in it.

WHAT IT MEASURES
----------------
For each `<video>` clip, ffmpeg's `mpdecimate` filter runs over the clip's exact source window,
`[data-media-start, data-media-start + data-duration]` (the window that will actually render, not the
whole file), and the surviving (non-duplicate) frames are counted. Unique frames / second is the score.

THRESHOLDS ARE MEASURED, NOT CHOSEN
-----------------------------------
Calibrated on a real 29-clip build where the frozen clips were already known:

    frozen clip           0.17 uniq/s
    lowest LEGITIMATE     6.02 uniq/s   (a slow pan)
    typical live footage  20-30 uniq/s  (~every frame unique at 30fps)

So the fail line sits at 1.0: a wide margin under the real defect and a 6x margin over the lowest
healthy clip. Anything under 3.0 warns rather than fails, because a deliberately slow beat can
legitimately live there, and a gate that fails correct builds gets ignored within two uses.

Sub-compositions: mounted `data-composition-src` files are scanned too. A sub-composition's relative
src resolves against its own folder first, then against the project root (HyperFrames inlines the
sub-composition into the index document, so a root-relative src is what renders). Without that
fallback the gate reports "0 clips measured" and passes vacuously.

USAGE
-----
    python3 tools/frozen-footage-check.py <path/to/index.html> [--min-uniq 1.0] [--warn-uniq 3.0]

Exits 1 when any clip is below --min-uniq, so it can gate a render. Exit 2 = cannot check.
"""
from __future__ import annotations

import argparse
import pathlib
import re
import shutil
import subprocess
import sys

VIDEO_TAG = re.compile(r"<video\b[^>]*>", re.I)
SUBCOMP = re.compile(r'<div\b[^>]*data-composition-src="([^"]+)"[^>]*>', re.I)


def attr(tag: str, name: str):
    m = re.search(rf'\b{name}="([^"]*)"', tag, re.I)
    return m.group(1) if m else None


def clips_in(html: str, root: pathlib.Path, label: str = "", project: pathlib.Path | None = None):
    """Every <video> clip in this file, with its media window and resolved path."""
    out = []
    for tag in VIDEO_TAG.findall(html):
        src = attr(tag, "src")
        if not src:
            continue  # a <video> fed by JS/<source> is out of scope; nothing to seek
        dur = attr(tag, "data-duration")
        if not dur:
            continue  # no rendered window == nothing to measure
        media_start = float(attr(tag, "data-media-start") or 0.0)
        path = root / src
        if not path.exists() and project is not None and (project / src).exists():
            path = project / src
        out.append({
            "id": attr(tag, "id") or "(no id)",
            "label": label,
            "src": src,
            "path": path,
            "media_start": media_start,
            "duration": float(dur),
        })
    return out


def collect(comp: pathlib.Path):
    """Clips from the composition plus every mounted sub-composition."""
    html = comp.read_text()
    found = clips_in(html, comp.parent)
    for src in SUBCOMP.findall(html):
        f = comp.parent / src
        if not f.exists():
            print(f"   warn: sub-composition not found, not scanned: {src}", file=sys.stderr)
            continue
        found += clips_in(f.read_text(), f.parent, label=src, project=comp.parent)
    return found


def unique_frames(path: pathlib.Path, start: float, dur: float):
    """Non-duplicate frames in [start, start+dur), via mpdecimate. None on error."""
    p = subprocess.run(
        ["ffmpeg", "-nostdin", "-ss", f"{start}", "-t", f"{dur}", "-i", str(path),
         "-vf", "mpdecimate", "-an", "-f", "null", "-"],
        capture_output=True, text=True,
    )
    frames = re.findall(r"frame=\s*(\d+)", p.stderr)
    if not frames:
        return None
    return int(frames[-1])


def main() -> int:
    ap = argparse.ArgumentParser(description='Needs: ffmpeg (required). Standard library only; HyperFrames itself is not needed.\n\nProve every <video> clip in a HyperFrames composition has moving content.', formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("comp", help="Path to the composition index.html")
    ap.add_argument("--min-uniq", type=float, default=1.0,
                    help="Fail below this many unique frames/sec (default 1.0)")
    ap.add_argument("--warn-uniq", type=float, default=3.0,
                    help="Warn below this many unique frames/sec (default 3.0)")
    a = ap.parse_args()

    if not shutil.which("ffmpeg"):
        print("FAIL  ffmpeg not on PATH: cannot measure footage.", file=sys.stderr)
        return 2

    comp = pathlib.Path(a.comp)
    if not comp.exists():
        print(f"FAIL  composition not found: {comp}", file=sys.stderr)
        return 2

    clips = collect(comp)
    if not clips:
        print("OK  no <video> clips to check (nothing to freeze).")
        return 0

    failed, warned, unreadable = [], [], []
    print(f"{'clip':10} {'source':22} {'mstart':>8} {'dur':>6} {'uniq':>6} {'uniq/s':>8}")
    rows = []
    for c in clips:
        if not c["path"].exists():
            unreadable.append((c, "media file not found"))
            continue
        n = unique_frames(c["path"], c["media_start"], c["duration"])
        if n is None:
            unreadable.append((c, "ffmpeg produced no frame count"))
            continue
        rate = n / c["duration"] if c["duration"] else 0.0
        rows.append((c, n, rate))

    for c, n, rate in sorted(rows, key=lambda r: r[2]):
        if rate < a.min_uniq:
            mark, bucket = "  <<< FROZEN", failed
        elif rate < a.warn_uniq:
            mark, bucket = "  <- low", warned
        else:
            mark, bucket = "", None
        if bucket is not None:
            bucket.append((c, n, rate))
        print(f"{c['id']:10} {c['src'][:22]:22} {c['media_start']:8.2f} "
              f"{c['duration']:6.2f} {n:6d} {rate:8.2f}{mark}")

    for c, why in unreadable:
        print(f"   warn: {c['id']} ({c['src']}) not measured: {why}", file=sys.stderr)

    print()
    if failed:
        total = sum(c["duration"] for c, _, _ in failed)
        print(f"FAIL  {len(failed)} of {len(rows)} clip(s) sit on FROZEN source "
              f"({total:.1f}s of dead screen):")
        for c, n, rate in failed:
            where = f" in {c['label']}" if c["label"] else ""
            print(f"   {c['id']}{where}: {c['src']} @ {c['media_start']:.2f}s "
                  f"for {c['duration']:.2f}s: {n} unique frame(s), {rate:.2f}/s")
        print("\n   Fix: move data-media-start to a live part of the source, pick a")
        print("        different take, or cut the beat. Do NOT render over this:")
        print("        the render is the only other thing that catches it.")
        return 1

    if not rows:
        print("CANNOT CHECK  every clip was unreadable; that is not a pass.")
        return 2
    if warned:
        print(f"WARN  {len(warned)} clip(s) under {a.warn_uniq}/s: verify they are "
              f"deliberately slow, not stalled.")
    print(f"OK  {len(rows)} clip(s) measured, none below {a.min_uniq} unique frames/sec.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
