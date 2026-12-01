#!/usr/bin/env python3
"""Needs: yt-dlp, network access, and <short dir>/metadata.md with "## Titles" and "## Upload notes" headings.
--source is required: the YouTube handle of the channel whose format you modelled (e.g. @SomeChannel).

Originality check: shared 3- and 4-word runs between a Short's titles + description and a source channel's copy
(the channel whose format you modelled, so your copy does not echo theirs).

    python3 -I overlap.py <short dir> --source @SomeChannel [--top 3] [--stop "FOOTER HEADING"]

Reads <short>/metadata.md (everything between "## Titles" and "## Upload notes", cut at the --stop heading if given,
so a standing footer you reuse on every video is not counted). Needs yt-dlp. Fetches fresh every run, into a temp dir that is deleted afterwards: the source's top Shorts by views (their
descriptions + captions) and every Short title. Nothing third-party is saved to the repo. Target: 0 shared runs at both
lengths. Exit 1 when any run is shared, 2 when the fetch failed (unverified, not a pass).
"""
import argparse
import glob
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path


def words(t):
    return re.findall(r"[a-z0-9']+", t.lower())


def grams(t, n):
    w = words(t)
    return {" ".join(w[i:i + n]) for i in range(len(w) - n + 1)}


def fetch(source, top, tmp):
    tab = subprocess.run(["yt-dlp", "--flat-playlist", "-J", f"https://www.youtube.com/{source}/shorts"],
                         capture_output=True, text=True)
    if tab.returncode:
        raise RuntimeError(tab.stderr.strip()[-300:])
    entries = json.loads(tab.stdout)["entries"]
    text = [e.get("title", "") for e in entries]
    best = sorted(entries, key=lambda e: -(e.get("view_count") or 0))[:top]
    for e in best:
        url = f"https://www.youtube.com/shorts/{e['id']}"
        d = subprocess.run(["yt-dlp", "--skip-download", "--print", "%(description)s", url], capture_output=True, text=True)
        text.append(d.stdout)
        # en-orig still downloads when the en track throws HTTP 429
        subprocess.run(["yt-dlp", "--skip-download", "--write-auto-subs", "--sub-langs", "en-orig", "--sub-format", "json3",
                        "-o", str(Path(tmp) / f"cap_{e['id']}"), url], capture_output=True, text=True)
    caps = glob.glob(str(Path(tmp) / "cap_*.json3"))
    for f in caps:
        ev = json.load(open(f))["events"]
        text.append(" ".join("".join(s.get("utf8", "") for s in x.get("segs", [])) for x in ev if x.get("segs")))
    return " ".join(text), len(entries), len(best), len(caps)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("short")
    ap.add_argument("--source", required=True, help="the source channel handle, e.g. @SomeChannel")
    ap.add_argument("--top", type=int, default=3)
    ap.add_argument("--stop", default=None, help="a heading in metadata.md where your standing footer starts")
    a = ap.parse_args()
    mdf = Path(a.short) / "metadata.md"
    if not mdf.exists():
        raise SystemExit(f"{mdf} is missing: write the Short's titles and description there first (see --help).")
    md = mdf.read_text()
    if "## Titles" not in md:
        raise SystemExit(f"{mdf} has no '## Titles' heading; the check reads from there to '## Upload notes'.")
    mine = md.split("## Titles")[1].split("## Upload notes")[0]
    if a.stop:
        mine = mine.split(a.stop)[0]
    with tempfile.TemporaryDirectory() as tmp:
        try:
            src, n_titles, n_top, n_caps = fetch(a.source, a.top, tmp)
        except Exception as e:  # a failed fetch is unverified, never a pass
            print(f"UNVERIFIED: fetch from {a.source} failed: {e}")
            sys.exit(2)
    print(f"source {a.source}: {n_titles} titles, {n_top} descriptions, {n_caps} caption tracks")
    if n_caps < n_top:
        print(f"note: only {n_caps} of {n_top} caption tracks came back; captions coverage is partial")
    bad = 0
    for n in (3, 4):
        hit = sorted(grams(mine, n) & grams(src, n))
        bad += len(hit)
        print(f"{n}-word runs shared: {len(hit)} {hit}")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
