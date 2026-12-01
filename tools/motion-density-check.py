#!/usr/bin/env python3
"""Motion density check: enforce the stills density floor on a HyperFrames composition.

Needs: nothing outside Python. Reads a HyperFrames composition (index.html plus any mounted
data-composition-src files) as text; HyperFrames itself is not needed to run the check.

THE RULE
--------
No still or card beat sits longer than --max-gap seconds (default 4) without a visible change.

A rule in a checklist does not fire; a command does. A composition can pass `hyperframes check` with
zero errors and still sit motionless for most of its runtime: that check validates structure, timing
attributes, contrast and overlap, and has no opinion about whether anything MOVES.

WHAT COUNTS AS MOTION
---------------------
  - tl.from / tl.to / tl.fromTo / tl.set with a literal trailing position (duration, repeat and
    stagger included; a stagger is measured against the real number of elements carrying that class)
  - helper calls live(sel, at, dur), pulse(sel, at, dur, reps), exit(sel, at)
  - a playing <video data-start data-duration> (whether the FOOTAGE moves is frozen-footage-check.py's job)

SUB-COMPOSITIONS
----------------
Multi-scene work mounts `<div data-composition-src="compositions/x.html" data-start data-duration>`,
and the scene's whole timeline lives in that other file. The check follows each mount, parses the
sub-composition, offsets its spans by the mount's data-start and clips them to its data-duration.
Without this every correctly animated scene reads as dead, and a gate that fails correct builds gets
ignored within two uses.

COMPUTED-TIMING SUB-COMPOSITIONS
--------------------------------
Catalog items (`npx hyperframes add`) time their tweens from a CONFIG object, CONST * scale, or
per-word arrays, never literals, so a regex scanner sees zero motion in them. A mounted sub-composition
that contains tween calls whose timing is not literal is credited for its whole mount span, with a
`warn:` naming the file. The backstop for "has tween calls but does not actually move" is the
post-render pixel gate, frame-content-check.py.

Known, accepted looseness: COMPUTED_DURATION also matches a comment such as "// duration: seconds", and
a sub-composition whose only tween calls are tl.set(..., VAR) is credited as animated. Both are caught
post-render by frame-content-check.py; do not tighten this without keeping that backstop.

USAGE
-----
    python3 tools/motion-density-check.py <path/to/index.html> [--max-gap 4.0]

Exit 1 when any stretch exceeds the floor, so it can gate a render. Exit 2 = cannot check.
"""
import argparse
import pathlib
import re
import sys

# Tween-call shapes. LITERAL_TWEEN parses literal-timed tweens; TWEEN_CALL counts every call regardless
# of how its timing is written; COMPUTED_DURATION spots a duration driven by a variable or expression.
TWEEN_CALL = re.compile(r'\btl\.(?:from|to|fromTo|set)\(')
LITERAL_TWEEN = re.compile(r'\btl\.(?:from|to|fromTo|set)\((.*?),\s*([\d.]+)\s*\);', re.S)
COMPUTED_DURATION = re.compile(r'duration:\s*[A-Za-z_(]')


def has_computed_timing(html: str) -> bool:
    """True when the last <script> drives at least one tween from a variable or expression
    (position or duration) that the literal-only regexes in spans_from() cannot time."""
    script = html.rsplit("<script>", 1)[-1]
    total = len(TWEEN_CALL.findall(script))
    if total == 0:
        return False
    literal = len(LITERAL_TWEEN.findall(script))
    return total > literal or bool(COMPUTED_DURATION.search(script))


def spans_from(html: str):
    """Every interval during which something on screen is changing."""
    script = html.rsplit("<script>", 1)[-1]
    out = []

    # live(sel, at, dur, ...): continuous drift
    for m in re.finditer(r'\blive\(\s*(?:S\()?["\'][^"\']+["\']\)?\s*,\s*([\d.]+)\s*,\s*([\d.]+)', script):
        a, d = float(m.group(1)), float(m.group(2))
        out.append((a, a + d))

    # pulse(sel, at, dur, reps, ...): yoyo accent
    for m in re.finditer(r'\bpulse\(\s*(?:S\()?["\'][^"\']+["\']\)?\s*,\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*(\d+)', script):
        a, d, r = float(m.group(1)), float(m.group(2)), int(m.group(3))
        out.append((a, a + d * (r + 1)))

    # exit(sel, at, end)
    for m in re.finditer(r'\bexit\(\s*["\'][^"\']+["\']\s*,\s*([\d.]+)', script):
        a = float(m.group(1))
        out.append((a, a + 0.4))

    # plain tl.from / tl.to / tl.fromTo / tl.set with a trailing position
    for m in LITERAL_TWEEN.finditer(script):
        body, a = m.group(0), float(m.group(2))
        dur = re.search(r'duration:\s*([\d.]+)', body)
        span = float(dur.group(1)) if dur else 0.0
        rep = re.search(r'repeat:\s*(\d+)', body)
        if rep:
            span *= int(rep.group(1)) + 1
        stag = re.search(r'stagger:\s*([\d.]+)', body)
        if stag:
            # Count the real elements the selector targets, so a wide stagger is measured honestly.
            # Count whole-word class="..." attributes, never a bare substring across the file: a
            # substring count also hits CSS rules and unrelated classes that contain the name
            # (".row" inside ".rows" and ".arrow"), overshoots the stagger's real finish, and
            # silently swallows a dead hold under the floor.
            sel = re.search(r'["\']([^"\']*?)["\']', m.group(1))
            n = 3
            if sel:
                # last space-separated part of the selector: "#d1 .row" -> ".row"
                last = sel.group(1).strip().split()[-1] if sel.group(1).strip() else ""
                if last.startswith("."):
                    cls = last[1:].split(".")[0]
                    if cls:
                        n = max(len(re.findall(r'class="[^"]*\b' + re.escape(cls) + r'\b[^"]*"', html)), 2)
            span += float(stag.group(1)) * (n - 1)
        out.append((a, a + span))

    # a playing video IS motion
    for m in re.finditer(r'<video[^>]*data-start="([\d.]+)"[^>]*data-duration="([\d.]+)"', html):
        a, d = float(m.group(1)), float(m.group(2))
        out.append((a, a + d))
    return out


def sub_spans(html: str, root: pathlib.Path):
    """Spans contributed by mounted sub-compositions, in PARENT time."""
    out = []
    for m in re.finditer(r'<div\b[^>]*data-composition-src="([^"]+)"[^>]*>', html):
        tag = m.group(0)
        src = m.group(1)
        ds = re.search(r'data-start="([\d.]+)"', tag)
        dd = re.search(r'data-duration="([\d.]+)"', tag)
        if not (ds and dd):
            continue
        at, dur = float(ds.group(1)), float(dd.group(1))
        f = (root / src)
        if not f.exists():
            print(f"   warn: sub-composition not found, treated as static: {src}", file=sys.stderr)
            continue
        child = f.read_text()
        if has_computed_timing(child):
            print(f"   warn: computed-timing sub-composition, credited for its whole mount "
                  f"{at:.2f}-{at + dur:.2f}s (tween calls present, timing not literal): {src}",
                  file=sys.stderr)
            print("         verify it moves on the render: python3 tools/frame-content-check.py <export.mp4>",
                  file=sys.stderr)
            out.append((at, at + dur))
            continue
        for a, e in spans_from(child):
            s2, e2 = at + a, min(at + e, at + dur)   # offset into parent time, clip to the mount
            if e2 > s2:
                out.append((s2, e2))
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description='Needs: nothing outside Python (standard library only); HyperFrames itself is not needed.\n\nFail a HyperFrames composition that holds still longer than --max-gap.', formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("comp", help="Path to the composition index.html")
    ap.add_argument("--max-gap", type=float, default=4.0, help="longest allowed stretch with no visible change, seconds")
    a = ap.parse_args()

    comp = pathlib.Path(a.comp)
    if not comp.is_file():
        print(f"CANNOT CHECK  composition not found: {comp}", file=sys.stderr)
        return 2
    html = comp.read_text()
    m = re.search(r'data-duration="([\d.]+)"', html)
    if not m:
        print(f"CANNOT CHECK  no data-duration in {comp}: is this a HyperFrames composition?", file=sys.stderr)
        return 2
    total = float(m.group(1))

    all_spans = spans_from(html) + sub_spans(html, comp.parent)
    spans = sorted(s for s in all_spans if s[1] >= s[0])
    merged = []
    for s, e in spans:
        if merged and s <= merged[-1][1] + 0.001:
            merged[-1][1] = max(merged[-1][1], e)
        else:
            merged.append([s, e])

    dead, prev = [], 0.0
    for s, e in merged:
        if s - prev > a.max_gap:
            dead.append((prev, s, s - prev))
        prev = max(prev, e)
    if total - prev > a.max_gap:
        dead.append((prev, total, total - prev))

    tot = sum(g for _, _, g in dead)
    if dead:
        print(f"FAIL  {len(dead)} stretch(es) over {a.max_gap}s with no visible change:")
        for s, e, g in dead:
            print(f"   {int(s//60)}:{s%60:05.2f} -> {int(e//60)}:{e%60:05.2f}   DEAD {g:5.1f}s")
        print(f"\n   {tot:.1f}s of {total:.1f}s static ({100*tot/total:.0f}%)")
        print("   Fix: stage entrances ACROSS the beat, add a slow continuous drift,")
        print("        or add a periodic accent. Video/screen-recording beats are exempt.")
        return 1
    print(f"OK  no static stretch over {a.max_gap}s across {total:.1f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
