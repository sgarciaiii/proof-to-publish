#!/usr/bin/env python3
"""Write a JSON provenance sidecar next to a generated thumbnail.

Records MEASURED pixel dimensions, never the engine's claim. This exists because
some generators (agy, for one) report the size you asked for rather than the size
they produced. A sidecar that echoed the request would be worse than none.
"""
import argparse, json, subprocess, sys
from pathlib import Path

THUMB_W, THUMB_H = 1280, 720


def measure(path: Path):
    """Return (w, h, how) using ffprobe, falling back to Pillow."""
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "v:0",
             "-show_entries", "stream=width,height", "-of", "csv=p=0:s=x", str(path)],
            capture_output=True, text=True, check=True).stdout.strip()
        w, h = (int(v) for v in out.split("x")[:2])
        return w, h, "ffprobe"
    except Exception:
        pass
    try:
        from PIL import Image
        with Image.open(path) as im:
            return im.width, im.height, "pillow"
    except Exception as e:
        print(f"ERROR: could not measure {path}: {e}", file=sys.stderr)
        return None, None, "failed"


def main():
    ap = argparse.ArgumentParser(description="Write a thumbnail provenance sidecar.")
    ap.add_argument("image")
    ap.add_argument("--slot", required=True, choices=[chr(c) for c in range(ord("A"), ord("Z") + 1)])
    ap.add_argument("--engine", required=True,
                    help="footage | agy | flow | flux | thumbnail.py")
    ap.add_argument("--model", default="", help="e.g. nano-banana, flux-2-klein-4b")
    ap.add_argument("--channel", required=True, help="channel slug from channels.json")
    ap.add_argument("--prompt", default="", help="the exact prompt used (empty for footage)")
    ap.add_argument("--refs", nargs="*", default=[], help="reference assets fed in")
    ap.add_argument("--browse-promise", default="", help="the browse-promise line, if the pipeline supplied one")
    ap.add_argument("--vidiq-comps", nargs="*", default=[], help="competing video IDs checked against (optional)")
    ap.add_argument("--source-timestamp", default="",
                    help="footage engine: the timestamp the frame came from")
    ap.add_argument("--notes", default="")
    ap.add_argument("--date", required=True, help="YYYY-MM-DD (no clock reads)")
    a = ap.parse_args()

    img = Path(a.image)
    if not img.exists():
        print(f"ERROR: {img} does not exist", file=sys.stderr)
        return 2

    w, h, how = measure(img)
    under = bool(w and h and (w < THUMB_W or h < THUMB_H))

    rec = {
        "file": img.name,
        "thumb_slot": a.slot,
        "channel": a.channel,
        "engine": a.engine,
        "model": a.model,
        "prompt": a.prompt,
        "refs": a.refs,
        "browse_promise": a.browse_promise,
        "vidiq_comps": a.vidiq_comps,
        "source_timestamp": a.source_timestamp,
        "measured": {
            "width": w, "height": h, "method": how,
            "meets_1280x720": (not under) if w else None,
            "_note": "MEASURED from the file. Never the engine's self-report.",
        },
        "notes": a.notes,
        "created": a.date,
    }
    out = img.with_suffix(img.suffix + ".json")
    out.write_text(json.dumps(rec, indent=2) + "\n")
    print(f"sidecar -> {out}")
    print(f"  measured {w}x{h} via {how}")
    if under:
        print(f"  *** UNDER SPEC: below {THUMB_W}x{THUMB_H}. Regenerate or upscale deliberately. ***")
    return 0


if __name__ == "__main__":
    sys.exit(main())
