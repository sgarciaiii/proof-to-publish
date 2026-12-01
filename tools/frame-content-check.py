#!/usr/bin/env python3
"""frame-content-check: the POST-RENDER gate. Scan an ENCODED video for screens with nothing on them
and for frozen picture. Exit non-zero on either, so a render cannot pass on exit codes alone.

Needs: ffmpeg + ffprobe (required); Python packages Pillow and numpy (required).

WHY
  - A render can exit 0, pass every pre-render structure check, and still be one frozen frame for
    minutes. Only frames pulled from the encoded file show that.
  - A "late-entrance hole": a card's container is on screen while its text is scheduled seconds later,
    so the viewer sees only the background glow. A composition-level motion check is blind to this
    (it measures whether visible elements CHANGE, and an empty container changes fine). A 2 fps scan
    of the export finds it.
  Pre-render gates look at the composition. This one looks at the pixels that ship.

WHAT IT MEASURES (per sampled frame, downscaled to 480x270)
  max    brightest channel value. Only an ambient glow on screen  =>  max < --empty-max (160).
  std    pixel spread. A dark REAL screenshot (terminal, dark-theme app) has max < 160 too, but its
         std is higher than a bare glow. Empty := max < empty-max AND std < --empty-std.
         Dark-but-real frames are reported as DARK (warning), never as a failure.
  frozen measured SEPARATELY by ffmpeg's `freezedetect` at FULL resolution (n=-60dB), never on the
         downscaled samples: at 480x270 a slow push-in moves sub-pixel and x264 emits skip blocks, so
         downscaled diffs read exactly 0.0 on healthy footage. Any hold >= --frozen-warn (3s) is
         REPORTED (a static list card is a design question, not a defect); a hold >= --frozen-run
         (20s) FAILS (the stuck-render class).

USAGE
  python3 tools/frame-content-check.py <video.mp4> [--fps 2] [--min-run 2.0] [--frozen-warn 3.0]
      [--frozen-run 20.0] [--empty-max 160] [--empty-std 14] [--allow 366-369,169.5-195] [--json]
  --allow: comma-separated second ranges that are empty/dark BY DESIGN (an end card that is the joke,
           a deliberate black hold). Allowed runs are printed but do not fail the gate. Every allow is
           a decision: write down why, don't hide a hole behind it.
  Exit 0 = no unallowed empty run >= min-run and no frozen hold >= frozen-run. Exit 1 otherwise.
  Exit 2 = could not extract frames (bad path / unreadable file / missing ffmpeg). That is NOT a pass.
"""
import argparse
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile


def dur_hint(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                       capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return 0.0


def parse_allow(s):
    out = []
    for part in (s or "").split(","):
        part = part.strip()
        if not part:
            continue
        a, b = part.split("-")
        out.append((float(a), float(b)))
    return out


def allowed(a, b, allow):
    return any(a >= x - 0.01 and b <= y + 0.01 for x, y in allow)


def main():
    ap = argparse.ArgumentParser(description='Needs: ffmpeg + ffprobe (required); Python packages Pillow and numpy (required,\nrequirements-video.txt).\n\nPost-render gate: empty-screen and frozen-picture scan of an encoded video.', formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("--fps", type=float, default=2.0)
    ap.add_argument("--min-run", type=float, default=2.0, help="empty run length (s) that fails")
    ap.add_argument("--frozen-warn", type=float, default=3.0, help="frozen hold length (s) that is reported")
    ap.add_argument("--frozen-run", type=float, default=20.0, help="frozen hold length (s) that FAILS (stuck-render class)")
    ap.add_argument("--empty-max", type=int, default=160)
    ap.add_argument("--empty-std", type=float, default=14.0)
    ap.add_argument("--allow", default="", help="by-design ranges, e.g. 366-369,169.5-195")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    try:
        from PIL import Image
        import numpy as np
    except ImportError:
        print("needs Pillow + numpy (pip3 install pillow numpy)", file=sys.stderr)
        return 2
    if not shutil.which("ffmpeg"):
        print("needs ffmpeg on PATH", file=sys.stderr)
        return 2
    if not os.path.isfile(args.video):
        print(f"not a file: {args.video}", file=sys.stderr)
        return 2
    tmp = tempfile.mkdtemp(prefix="fcc_")
    try:
        r = subprocess.run(["ffmpeg", "-v", "error", "-i", args.video, "-vf", f"fps={args.fps},scale=480:270",
                            os.path.join(tmp, "f_%06d.png")], capture_output=True, text=True)
        frames = sorted(glob.glob(os.path.join(tmp, "f_*.png")))
        if r.returncode != 0 or not frames:
            print("frame extraction failed:", r.stderr.strip()[:300], file=sys.stderr)
            return 2
        step = 1.0 / args.fps
        rows = []
        for i, f in enumerate(frames):
            a = np.asarray(Image.open(f).convert("RGB"), dtype=np.float32)
            mx = float(a.max())
            sd = float(a.std())
            empty = mx < args.empty_max and sd < args.empty_std
            dark = mx < args.empty_max and not empty
            rows.append((i * step, mx, sd, None, empty, dark))
        allow = parse_allow(args.allow)

        def runs(flag_idx):
            out = []
            cur = None
            for t, *rest in rows:
                v = rest[flag_idx]
                if v and cur is None:
                    cur = [t, t]
                elif v:
                    cur[1] = t
                elif cur is not None:
                    out.append((cur[0], cur[1] + step))
                    cur = None
            if cur is not None:
                out.append((cur[0], cur[1] + step))
            return out

        empty_runs = [(a, b) for a, b in runs(3) if b - a >= args.min_run]
        dark_runs = [(a, b) for a, b in runs(4) if b - a >= args.min_run]
        # frozen picture: full-resolution freezedetect (noise floor -60dB), holds >= frozen-warn reported
        fz = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", args.video, "-an",
                             "-vf", f"freezedetect=n=-60dB:d={args.frozen_warn}", "-f", "null", "-"],
                            capture_output=True, text=True).stderr
        starts = [float(x) for x in re.findall(r"freeze_start: ([0-9.]+)", fz)]
        ends = [float(x) for x in re.findall(r"freeze_end: ([0-9.]+)", fz)]
        frozen = list(zip(starts, ends + [dur_hint(args.video)] * (len(starts) - len(ends))))
        fails = [(a, b) for a, b in empty_runs if not allowed(a, b, allow)]
        fz_fails = [(a, b) for a, b in frozen if b - a >= args.frozen_run and not allowed(a, b, allow)]
        dur = len(rows) * step
        if args.json:
            print(json.dumps({"duration": dur, "sampled": len(rows), "empty_runs": empty_runs, "dark_runs": dark_runs,
                              "frozen_runs": frozen, "failing_empty": fails, "failing_frozen": fz_fails}, indent=1))
        else:
            print(f"frame-content-check: {os.path.basename(args.video)}: {len(rows)} frames @ {args.fps} fps over {dur:.1f}s")

            def show(label, rs, allow_mark=True):
                if not rs:
                    print(f"  {label}: none")
                    return
                print(f"  {label}:")
                for a, b in rs:
                    tag = "  (allowed)" if allow_mark and allowed(a, b, allow) else ""
                    print(f"    {a:7.1f} -> {b:7.1f}  {b - a:5.1f}s{tag}")

            show(f"EMPTY runs >= {args.min_run}s  (max<{args.empty_max} & std<{args.empty_std}: glow/black only)", empty_runs)
            show(f"DARK runs >= {args.min_run}s   (max<{args.empty_max} but textured: real dark content, check by eye)", dark_runs, False)
            show(f"FROZEN holds >= {args.frozen_warn}s (full-res freezedetect; FAIL at >= {args.frozen_run}s)", frozen)
            if fails or fz_fails:
                print(f"FAIL: {len(fails)} empty + {len(fz_fails)} frozen run(s) not on the allow list. "
                      "Fix the composition or name the allow.")
            else:
                print("OK: no unallowed empty or frozen runs. (DARK runs still need eyes: a dark screenshot "
                      "is fine, a dark nothing is not.)")
        return 1 if (fails or fz_fails) else 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
