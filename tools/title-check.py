#!/usr/bin/env python3
"""
title-check.py: gate a candidate YouTube title against a few general title rules, plus one rule that
reads YOUR niche's search terms from your channel profile.

Needs: nothing outside Python. For the named-systems rule, profiles/<slug>.md with a
"## Known systems" section (pass --channel <slug>) or a terms file (--systems FILE); without either
that rule is reported as NOT RUN instead of gating.

THE RULES (niche-neutral; your niche enters only through your profile)
  hype stacking     [gates]  Two or more marketing intensifiers ("unlock", "the power of", "insane",
                             shouted FREE, "!") in one title is a hard fail; one is a warning. A
                             stacked title promises a feeling instead of naming a thing.
  names a system    [gates, only with a known-systems list]  The title must contain at least one
                             term from your profile's "## Known systems": the products, tools and
                             named things viewers in YOUR niche actually type into search. No
                             concrete noun, nothing to search for. With no list it is NOT RUN.
  context anchor    [warns]  Say where it runs, what it costs or how long it takes ("at home",
                             "for $20", "in 10 minutes", "without a ...").
  correctness frame [note]   "the right way", "that actually works", "done right": sells a fix to
                             someone who already tried and failed. Optional.
  length            [warns]  Past ~70 characters a title truncates on several surfaces.

The hype and context rules came from comparing one creator's titles on the same topic in the same
month, where the hype-stacked one drew about a tenth of the views of the plain, specific one. That is
one comparison in one niche: the gating is deliberately narrow (stacking only, never a single word),
and it does not claim the 10x for your channel. Test against your own titles before trusting it.

THREE-STATE TRUTH IN THE OUTPUT
  HARD / warn   rules above. HARD gates (exit 1).
  [UNVERIFIED]  popular claims never tested, or a check that could not run. Printed as notes,
                NEVER gate. Do not let them harden into rules by being printed next to the rules.

KNOWN SYSTEMS (the one per-channel input)
  In profiles/<slug>.md, for example for a cooking channel:

      ## Known systems
      - air fryer
      - cast iron

  (one per bullet or line; commas also split). Add a term only after you have seen that people
  search for it. Matching is case-insensitive SUBSTRING, so never add a short word that hides inside
  others ("pan" matches "japan" and "expand"; add "sheet pan" instead).

USAGE
    python3 tools/title-check.py --channel cooking "Your Title"   # systems from profiles/cooking.md
    python3 tools/title-check.py --systems terms.txt "Your Title" # one term per line
    python3 tools/title-check.py --system "air fryer" "Your Title" # terms on the command line
    python3 tools/title-check.py "Your Candidate Title"           # general rules only (named-systems NOT RUN)
    python3 tools/title-check.py -f candidates.txt                # one title per line
    echo "Your Title" | python3 tools/title-check.py
    python3 tools/title-check.py --quiet "Title"                  # verdict lines only

EXIT CODES
    0 = every title passed (no hard fails)
    1 = at least one hard fail
    2 = bad usage / no input
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

SUITE_ROOT = Path(__file__).resolve().parent.parent
PROFILES_DIR = SUITE_ROOT / "profiles"

# ---------------------------------------------------------------- rules (niche-neutral)

# Hype-word stacking. Deliberately narrow: only unambiguous marketing intensifiers. Two or more
# markers = hard fail. One = warn. A noisy linter is an ignored linter.
HYPE_PATTERNS = [
    (r"\bunlock(ing)?\b", "unlock"),
    (r"\bthe power of\b", "the power of"),
    (r"\bsupercharge\w*\b", "supercharge"),
    (r"\bgame[- ]?chang\w*\b", "game-changer"),
    (r"\binsane\w*\b", "insane"),
    (r"\bmind[- ]?blow\w*\b", "mind-blowing"),
    (r"\byou won'?t believe\b", "you won't believe"),
    (r"\bsecret\b", "secret"),
    (r"\bultimate\b", "ultimate"),
    (r"\bFREE\b", "FREE (shouting)"),          # case-sensitive: "free" alone is fine
    (r"!", "exclamation mark"),
]

# Correctness framing: sells a fix for a botched attempt, which is what a searcher who already failed
# wants. A suggestion, never a gate.
CORRECTNESS_PATTERNS = [
    r"\bthe right way\b", r"\bactually works?\b", r"\bpro-?level\b",
    r"\bproperly\b", r"\bwithout breaking\b", r"\bthat lasts?\b",
    r"\bdone right\b", r"\bstop doing\b",
]

# Context anchor: where it runs, what it costs, how long it takes.
CONTEXT_PATTERNS = [
    r"\bin your home\b", r"\bat home\b", r"\bon one\b", r"\bon a \$?\d", r"\bfor \$\d",
    r"\bin \d+ (minutes?|seconds?|hours?|days?)\b", r"\bwithout a\b", r"\bper month\b", r"\ba month\b",
    r"\bon (?:a|an|my|your) [a-z]",
]

# [UNVERIFIED] Outsider legibility: a third-party packaging framework (accessible / specific / stakes /
# question) says a viewer with zero familiarity with the niche should still grasp the premise, so an
# insider product name in the LEAD position costs reach. It NEVER gates, because it is in direct
# tension with the NAMES-A-SYSTEM rule. Weigh it by your own traffic mix: a browse or
# suggested viewer typed nothing, so on a channel fed mostly by browse/suggested this note points at
# the dominant surface and NAMES-THE-SYSTEMS at a minority one. Still unproven: that TITLE
# accessibility (rather than the thumbnail) is what wins browse. Resolution when they collide: keep
# the system name if it IS the search anchor; translate it when the video is shipped to browse.
# Fires only when the title's first characters ARE a system name. A looser version (counting words
# before the first system name) false-flagged titles that verifiably earned search traffic.

# [UNVERIFIED] Popular claims with no recorded source, never measured. Notes only; NEVER gate.
UNVERIFIED_NOTES = [
    (r"\b(19|20)\d{2}\b",
     "contains a year: an unsourced claim says a mid-year year costs ~40% views "
     "(fine Nov-Feb for the UPCOMING year). UNVERIFIED."),
    (r"\b(you|your)\b",
     "uses second person: an unsourced claim says ~+100%. UNVERIFIED. Second person is defensible "
     "on its own merits, not because of the number."),
]

TRUNCATION_LIMIT = 70  # chars; YouTube truncates in several surfaces well before this


def split_terms(text: str) -> list[str]:
    out = []
    for line in text.splitlines():
        line = re.sub(r"^\s*(?:[-*+]|\d+[.)])\s*", "", line).strip()
        if not line or line.startswith("#") or line.startswith(">"):
            continue
        for part in line.split(","):
            part = part.strip().strip("`\"'").strip().lower()
            if part:
                out.append(part)
    return out


def systems_from_profile(slug: str) -> list[str]:
    path = PROFILES_DIR / f"{slug}.md"
    if not path.is_file():
        raise SystemExit(f"✗ no profile at {path}. Copy profiles/example.md to profiles/{slug}.md "
                         f"and add a '## Known systems' section, or pass --systems FILE.")
    text = path.read_text(encoding="utf-8")
    m = re.search(r"^##\s+Known systems\s*$(.*?)(?=^##\s|\Z)", text, re.M | re.S | re.I)
    if not m:
        raise SystemExit(f"✗ {path} has no '## Known systems' section. Add one (one term per line).")
    return split_terms(m.group(1))


def analyse(title: str, known_systems: list[str] | None) -> dict:
    t = title.strip()
    low = t.lower()
    out = {"title": t, "hard": [], "warn": [], "good": [], "info": []}

    if not t:
        out["hard"].append("empty title")
        return out

    # --- hype stacking [gates]
    hits = []
    for pat, label in HYPE_PATTERNS:
        flags = 0 if label.startswith("FREE") else re.IGNORECASE
        if re.search(pat, t, flags):
            hits.append(label)
    if len(hits) >= 2:
        out["hard"].append(
            f"HYPE STACKING ({len(hits)}): {', '.join(hits)}: a stacked title promises a feeling "
            f"instead of naming a thing. Name the system and the outcome instead."
        )
    elif len(hits) == 1:
        out["warn"].append(f"one hype marker: {hits[0]}: survivable alone, never stack a second.")
    else:
        out["good"].append("no hype-word stacking")

    # --- names a system [gates when a list is loaded]
    named = []
    if known_systems is None:
        out["info"].append(
            "[UNVERIFIED] named-systems check NOT RUN: no known-systems list loaded. Pass "
            "--channel <slug> to read profiles/<slug>.md '## Known systems' (or --systems FILE).")
    else:
        named = [s for s in known_systems if s in low]
        # de-dupe substrings ("mac mini" implies "mac"), keep the longest matches
        named = [s for s in named if not any(s != o and s in o for o in named)]
        if named:
            out["good"].append(f"names {len(named)} known system(s): {', '.join(named)}")
        else:
            out["hard"].append(
                "NAMES NO KNOWN SYSTEM from your profile's list. A title with no concrete noun a viewer "
                "types cannot be searched for. (If the system is real but missing from your "
                "known-systems list, check its search demand and add it rather than ignoring the check.)"
            )

    # --- context / where it runs [warns]
    if any(re.search(p, low) for p in CONTEXT_PATTERNS):
        out["good"].append("anchors where it runs / the stakes")
    else:
        out["warn"].append(
            "no context anchor: add where it runs, what it costs, or how long it takes."
        )

    # --- correctness framing [suggests]
    if any(re.search(p, low) for p in CORRECTNESS_PATTERNS):
        out["good"].append("uses correctness framing")
    else:
        out["info"].append(
            "no correctness frame ('the right way', 'that actually works', 'done right'). Optional: "
            "it sells a fix to someone who already tried once, which is often who is searching."
        )

    # --- length [platform behaviour, not a claim]
    if len(t) > TRUNCATION_LIMIT:
        out["warn"].append(f"{len(t)} chars: truncates in several surfaces past ~{TRUNCATION_LIMIT}.")
    else:
        out["good"].append(f"{len(t)} chars")

    # --- outsider legibility [UNVERIFIED, NEVER gates; see the block above]
    lead_system = next((s for s in named if low.startswith(s)), None)
    if lead_system:
        out["info"].append(
            f"[UNVERIFIED] opens on a product name ('{lead_system}'): the first thing an outsider "
            f"reads is a noun they may not know, and the front of the title is what survives "
            f"truncation. Judgment call, NOT a rule: NAMES-A-SYSTEM gates and pulls the other "
            f"way. Keep it if this term IS the search anchor; swap it only if a term with real volume "
            f"survives the swap."
        )

    # --- unverified notes [NEVER gate]
    for pat, note in UNVERIFIED_NOTES:
        if re.search(pat, low):
            out["info"].append(f"[UNVERIFIED] {note}")

    return out


def render(r: dict, quiet: bool = False) -> bool:
    ok = not r["hard"]
    verdict = "PASS" if ok else "FAIL"
    mark = "OK " if ok else "XX "
    print(f"\n{mark}[{verdict}] {r['title']}")
    if quiet:
        return ok
    for h in r["hard"]:
        print(f"     HARD  {h}")
    for w in r["warn"]:
        print(f"     warn  {w}")
    for g in r["good"]:
        print(f"     ok    {g}")
    for i in r["info"]:
        print(f"     note  {i}")
    return ok


def main() -> int:
    ap = argparse.ArgumentParser(
        description=("Needs: nothing outside Python. Optional: profiles/<slug>.md with a '## Known systems'\n"
                     "section (--channel <slug>) or a terms file (--systems FILE) for the named-systems rule.\n\n"
                     "Gate a YouTube title against niche-neutral title rules plus your profile's search terms."),
        epilog="Without --channel/--systems/--system the named-systems rule is NOT RUN (reported, never a pass).",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("titles", nargs="*", help="one or more candidate titles")
    ap.add_argument("-f", "--file", help="file with one title per line")
    ap.add_argument("--channel", help="channel slug: read known systems from profiles/<slug>.md")
    ap.add_argument("--systems", help="file with known systems, one per line")
    ap.add_argument("--system", action="append", default=[], help="a known system (repeatable)")
    ap.add_argument("-q", "--quiet", action="store_true", help="verdict lines only")
    args = ap.parse_args()

    known: list[str] | None = None
    if args.channel or args.systems or args.system:
        known = []
        if args.channel:
            known += systems_from_profile(args.channel)
        if args.systems:
            known += split_terms(Path(args.systems).expanduser().read_text(encoding="utf-8"))
        known += [s.strip().lower() for s in args.system if s.strip()]
        known = sorted(set(known))
        if not known:
            print("✗ the known-systems list is empty; add terms or drop the flag.", file=sys.stderr)
            return 2

    titles = list(args.titles)
    if args.file:
        with open(args.file, encoding="utf-8") as fh:
            titles += [ln.strip() for ln in fh if ln.strip() and not ln.startswith("#")]
    if not titles and not sys.stdin.isatty():
        titles += [ln.strip() for ln in sys.stdin if ln.strip()]

    if not titles:
        ap.print_help()
        return 2

    results = [analyse(t, known) for t in titles]
    all_ok = True
    for r in results:
        all_ok &= render(r, args.quiet)

    passed = sum(1 for r in results if not r["hard"])
    print(f"\n{passed}/{len(results)} passed." + ("" if known is not None else
          "  (named-systems check NOT RUN: pass --channel <slug> to read profiles/<slug>.md '## Known systems')"))
    if not all_ok:
        print("A FAIL is a rule hit, not a style opinion. Rewrite, or fix the known-systems list if a real term is missing.")
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
