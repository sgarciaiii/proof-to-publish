#!/usr/bin/env python3
"""Needs: nothing outside Python. With --project it checks files inside a HyperFrames project folder.

prebuilt-check.py: prove the pre-built-first ladder was walked for a video.

Reads the "## Tool + source assignment (STATE 4d)" block in
<video-folder>/pre-production/shot-list.md (written by /youtube-pipeline STATE 4d), or the file
given with --shot-list. --heading changes the block heading it looks for.

Grammar, one beat per line (why-lines start with "→" and are ignored):
  Beat NN — <name> [HyperFrames|Remotion|Split|Skip] ← <source>[: <item>] [| miss: "<query>"]
    HyperFrames / Split  -> source in {house, catalog, port, author}
    Remotion             -> source in {remotion, author}
    Skip                 -> no source clause
    author               -> | miss: "<query>" required (the search you ran before deciding to build)
    house: <channel-or-shared>/<name> · catalog: <name>
    port: <site> "<title>" as <slug> · remotion: <File.tsx>
  The dash after the beat number may be an em dash, an en dash or a hyphen.

Usage:
  python3 tools/prebuilt-check.py <video-folder>                  # grammar only (STATE 4d)
  python3 tools/prebuilt-check.py <video-folder> --project <dir>  # + installed files (STATE 5.3b)

Exit 0 = pass · 1 = fail · 2 = block not found / usage.
Why it exists: a prose rule ("look for a pre-built component before authoring one") does not fire on
its own. A checker that refuses an unsourced beat does.
"""
from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path

HEADING = "## Tool + source assignment (STATE 4d)"  # default; --heading overrides

LINE_RE = re.compile(
    r"^Beat\s+(?P<num>\d+)\s+[—–-]\s+(?P<name>.+?)\s+\[(?P<tool>HyperFrames|Remotion|Split|Skip)\]"
    r"(?:\s+←\s+(?P<source>house|catalog|port|remotion|author)"
    r"(?::\s*(?P<item>[^|]+?))?"
    r"(?:\s*\|\s*miss:\s*\"(?P<miss>[^\"]+)\")?)?\s*$"
)
PORT_SLUG_RE = re.compile(r"\bas\s+(?P<slug>[A-Za-z0-9_-]+)\s*$")

ALLOWED = {
    "HyperFrames": {"house", "catalog", "port", "author"},
    "Split": {"house", "catalog", "port", "author"},
    "Remotion": {"remotion", "author"},
    "Skip": set(),
}


@dataclass
class Beat:
    num: int
    name: str
    tool: str
    source: str | None
    item: str | None
    miss: str | None
    raw: str


def parse_block(text: str, heading: str = HEADING) -> list[Beat]:
    """Return the beats inside the block. Raises LookupError if the heading is absent."""
    lines = text.splitlines()
    try:
        start = next(i for i, l in enumerate(lines) if l.strip() == heading)
    except StopIteration as e:
        raise LookupError(f"heading not found: {heading!r}") from e
    beats: list[Beat] = []
    for line in lines[start + 1:]:
        if line.startswith("## "):
            break
        s = line.strip()
        if not s.startswith("Beat "):
            continue  # why-lines (→ …), blanks, prose
        m = LINE_RE.match(s)
        if not m:
            beats.append(Beat(-1, s, "?", None, None, None, s))
            continue
        beats.append(Beat(
            int(m["num"]), m["name"].strip(), m["tool"], m["source"],
            (m["item"] or "").strip() or None, m["miss"], s,
        ))
    return beats


def _label(b: Beat) -> str:
    return f"Beat {b.num:02d}" if b.num >= 0 else "Beat ??"


def _expected_files(b: Beat) -> list[Path] | None:
    """Relative paths (any one existing = OK) for a sourced beat; None = no file check."""
    if b.source == "catalog" and b.item:
        return [Path("compositions") / f"{b.item}.html",
                Path("compositions") / "components" / f"{b.item}.html"]
    if b.source == "house" and b.item:
        base = b.item.rsplit("/", 1)[-1]
        return [Path("compositions") / "components" / f"{base}.html",
                Path("compositions") / f"{base}.html"]
    if b.source == "port" and b.item:
        m = PORT_SLUG_RE.search(b.item)
        if m:
            return [Path("compositions") / "components" / f"{m['slug']}.html"]
    return None


def check(beats: list[Beat], project: Path | None) -> list[str]:
    errs: list[str] = []
    for b in beats:
        lab = _label(b)
        if b.tool == "?":
            errs.append(f"{lab}: line does not match the STATE 4d grammar: {b.raw}")
            continue
        allowed = ALLOWED[b.tool]
        if b.tool == "Skip":
            if b.source:
                errs.append(f"{lab}: [Skip] beats carry no source clause")
            continue
        if not b.source:
            errs.append(f"{lab}: [{b.tool}] beat has no ← source (house/catalog/port/author)")
            continue
        if b.source not in allowed:
            errs.append(f"{lab}: [{b.tool}] beats accept only {sorted(allowed)}, got {b.source}")
            continue
        if b.source == "author":
            if not b.miss:
                errs.append(f"{lab}: ← author needs | miss: \"<the query you ran>\"")
            continue
        if not b.item:
            errs.append(f"{lab}: ← {b.source} needs an item (e.g. {b.source}: <name>)")
            continue
        if b.source == "port" and not PORT_SLUG_RE.search(b.item):
            errs.append(f"{lab}: ← port needs `as <slug>` naming the component file to build")
            continue
        if project is not None:
            wanted = _expected_files(b)
            if wanted and not any((project / p).is_file() for p in wanted):
                errs.append(
                    f"{lab}: {b.source}: {b.item}: no file at "
                    + " or ".join(str(p) for p in wanted) + f" under {project}"
                )
    return errs


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video_folder", help="the video folder holding pre-production/shot-list.md")
    ap.add_argument("--project", help="HyperFrames project dir; also verify installed files exist")
    ap.add_argument("--shot-list", help="shot list file (default: <video-folder>/pre-production/shot-list.md)")
    ap.add_argument("--heading", default=HEADING, help=f"block heading to read (default: {HEADING!r})")
    a = ap.parse_args(argv)

    shot = (Path(a.shot_list).expanduser() if a.shot_list
            else Path(a.video_folder).expanduser() / "pre-production" / "shot-list.md")
    if not shot.is_file():
        print(f"prebuilt-check: no shot list at {shot}")
        return 2
    try:
        beats = parse_block(shot.read_text(encoding="utf-8"), a.heading)
    except LookupError as e:
        print(f"prebuilt-check: {e} in {shot}")
        return 2
    if not beats:
        print(f"prebuilt-check: block found but no `Beat NN — …` lines in {shot}")
        return 2

    project = Path(a.project).expanduser() if a.project else None
    errs = check(beats, project)
    bad = {e.split(":", 1)[0] for e in errs}
    for b in beats:
        lab = _label(b)
        status = "FAIL" if lab in bad else "OK  "
        src = f"← {b.source}" + (f": {b.item}" if b.item else "") if b.source else "(no source)"
        print(f"{status} {lab} [{b.tool}] {src}")
    for e in errs:
        print(f"  ✗ {e}")
    n = len(beats)
    if errs:
        print(f"prebuilt-check: FAIL: {len(errs)} problem(s) across {n} beat(s)")
        return 1
    print(f"prebuilt-check: PASS: {n} beat(s)" + (" · files verified" if project else " · grammar only"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
