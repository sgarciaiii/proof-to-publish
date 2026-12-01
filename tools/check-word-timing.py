#!/usr/bin/env python3
"""
Gate: do a narration words file's word boundaries agree with the voice stem's own silences?

Needs: ffmpeg + ffprobe (required).

Usage: python3 tools/check-word-timing.py WORDS.json STEM.wav [--noise -40dB] [--min-silence 0.25] [--tol 0.20]

Finds the silences in the voice-only STEM with ffmpeg silencedetect, then measures how much of each
silence the words cover. A pause that words sit on means those word times are wrong: whisper.cpp's
default word times fold a pause into the neighbouring word, so cues and cuts land early (typically
0.3 to 1.0 s). Fails any silence the words cover by more than --tol seconds.

Exit: 0 pass | 1 a silence is covered beyond the tolerance | 2 cannot check (bad input, or the stem has
no silences at the chosen level, which means the check would pass for nothing). A WRONG stem (the
unedited take against edited words, a music bed, another video's voice) fails with exit 1 rather than
passing.

Rules:
  - Use the VOICE-ONLY stem. A mix with music has no silences, and a check with nothing to test is
    reported as exit 2, never as a pass.
  - This sees errors AT pauses. A file shifted uniformly through continuous speech shows no silence
    conflict; word-align.py is the fix for any file this fails, and it works everywhere.
"""

import argparse
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from wordtiming import load_words  # noqa: E402

SHOW = 12   # failing silences printed before the rest are summarised


def stem_duration(stem: str) -> float:
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", stem],
        capture_output=True, text=True, check=True,
    )
    return float(r.stdout.strip())


def detect_silences(stem: str, noise: str, min_silence: float) -> list[tuple[float, float]]:
    # silencedetect logs at INFO: never pass -v error here or the result is empty.
    r = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostats", "-i", stem,
         "-af", f"silencedetect=noise={noise}:d={min_silence}", "-f", "null", "-"],
        capture_output=True, text=True,
    )
    if r.returncode != 0:
        raise RuntimeError("ffmpeg failed:\n" + r.stderr[-600:])
    out, start = [], None
    for line in r.stderr.splitlines():
        m = re.search(r"silence_start: (-?[\d.]+)", line)
        if m:
            start = max(0.0, float(m.group(1)))
            continue
        m = re.search(r"silence_end: ([\d.]+)", line)
        if m and start is not None:
            out.append((start, float(m.group(1))))
            start = None
    if start is not None:  # silence runs to the end of the file
        out.append((start, stem_duration(stem)))
    return out


def covered(sil: tuple[float, float], words: list[dict]) -> tuple[float, list[dict]]:
    """Seconds of the silence inside the union of word spans, and the words touching it."""
    a, b = sil
    spans = sorted(((max(w["t0"], a), min(w["t1"], b), w) for w in words if w["t1"] > a and w["t0"] < b),
                   key=lambda x: (x[0], x[1]))
    total, edge, hit = 0.0, a, []
    for s, e, w in spans:
        if e <= s:
            continue
        hit.append(w)
        total += max(0.0, e - max(s, edge))
        edge = max(edge, e)
    return total, hit


def main() -> int:
    ap = argparse.ArgumentParser(description="Needs: ffmpeg (required). Standard library only.\n\nCheck narration word times against the voice stem's silences.", formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("words", help="words file (whisper.cpp JSON or a list of {text,t0,t1})")
    ap.add_argument("stem", help="voice-only audio stem")
    ap.add_argument("--noise", default="-40dB", help="silence level (default -40dB)")
    ap.add_argument("--min-silence", type=float, default=0.25, help="shortest silence to test, seconds")
    ap.add_argument("--tol", type=float, default=0.20, help="max seconds of a silence words may cover")
    ap.add_argument("--all", action="store_true", help=f"list every failing silence (default: first {SHOW})")
    a = ap.parse_args()

    try:
        # punctuation-only entries ("," "." "?") have no audio of their own; whisper.cpp gives them spans
        # that sit on the pauses, which would read as a conflict that is not one
        words = [w for w in load_words(a.words) if re.search(r"\w", w["text"])]
        silences = detect_silences(a.stem, a.noise, a.min_silence)
    except FileNotFoundError as e:
        print(f"CANNOT CHECK: {e} (is ffmpeg installed?)", file=sys.stderr)
        return 2
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as e:
        print(f"CANNOT CHECK: {e}", file=sys.stderr)
        return 2
    if not words:
        print("CANNOT CHECK: no words in the words file", file=sys.stderr)
        return 2
    if not silences:
        print(f"CANNOT CHECK: no silences >= {a.min_silence}s at {a.noise} in {a.stem}. "
              "A mix with music, or a threshold below the noise floor, would pass for nothing; use the "
              "voice-only stem or adjust --noise.", file=sys.stderr)
        return 2

    bad, worst = 0, 0.0
    for sil in silences:
        cov, hit = covered(sil, words)
        worst = max(worst, cov)
        if cov > a.tol:
            bad += 1
            if a.all or bad <= SHOW:
                names = ", ".join(f"{w['text'].strip()!r} {w['t0']:.2f}-{w['t1']:.2f}" for w in hit[:4])
                print(f"FAIL  silence {sil[0]:.2f}-{sil[1]:.2f} s ({sil[1] - sil[0]:.2f} s long): "
                      f"words cover {cov:.2f} s  [{names}]")
    if bad > SHOW and not a.all:
        print(f"... and {bad - SHOW} more failing silences (--all lists them)")
    print(f"{len(words)} words, {len(silences)} silences >= {a.min_silence}s at {a.noise}; "
          f"worst coverage {worst:.2f} s, tolerance {a.tol:.2f} s; {bad} failing")
    if bad:
        print("RESULT: FAIL (re-time with: python3 tools/word-align.py WORDS.json STEM.wav)")
        return 1
    print("RESULT: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
