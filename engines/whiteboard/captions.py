"""Captions: the narration's words (build/words.json) -> a single-line-per-cue SRT.

    captions.write(words, out, max_chars=42)

Solves: turning the word clock into captions that start and stop with the speech. A cue runs from its first word's t0 to
its last word's t1, so the captions agree with the cues the scene was timed on. Does not cover: styling, burning them
into the picture, or re-timing words (a transcriber's overlaps are trimmed, never moved). Failure mode if misapplied:
words that are out of order or from a different recording than the voice track, which would caption the wrong moments.

Cues break at sentence ends and at the last word that fits in max_chars. A word longer than max_chars gets a cue of its own.
"""
import math
import re
from pathlib import Path

MIN_CUE_S = 0.001                                  # no cue is shorter than one SRT tick
SENTENCE_END = re.compile(r"[.!?…][\"'’”)\]]*$")      # . ! ? … then any closing quotes or brackets


def _is_time(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _stamp(t: float) -> str:
    """HH:MM:SS,mmm, rounded once in whole milliseconds so 59.9996 s rolls over to 00:01:00,000 and never to 00:00:59,1000."""
    ms = int(round(t * 1000))
    hours, ms = divmod(ms, 3_600_000)
    minutes, ms = divmod(ms, 60_000)
    seconds, ms = divmod(ms, 1000)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d},{ms:03d}"


def _check(words, max_chars):
    """The words that carry text, validated and still in the order given."""
    if not isinstance(max_chars, int) or isinstance(max_chars, bool) or max_chars < 1:
        raise SystemExit(f"captions: max_chars is {max_chars!r}, which cannot hold a word. Fix: pass a whole number of characters, 1 or more (the default is 42).")
    kept, prev = [], None
    for i, w in enumerate(words or []):
        if not (isinstance(w, dict) and isinstance(w.get("w"), str) and _is_time(w.get("t0")) and _is_time(w.get("t1"))):
            raise SystemExit(f"captions: word {i} is {w!r}, not {{w, t0, t1}} with a text and two times in seconds. Fix: rebuild build/words.json with the timeline step.")
        if w["t0"] < 0:
            raise SystemExit(f"captions: word {i} ({w['w']!r}) starts at {w['t0']} s, before the film begins. Fix: rebuild build/words.json with the timeline step.")
        if w["t1"] < w["t0"]:
            raise SystemExit(f"captions: word {i} ({w['w']!r}) ends before it starts ({w['t0']} to {w['t1']} s). Fix: rebuild build/words.json with the timeline step.")
        if prev is not None and w["t0"] < prev["t0"]:
            raise SystemExit(
                f"captions: word {i} ({w['w']!r}) starts at {w['t0']} s, before the word ahead of it ({prev['w']!r}, {prev['t0']} s), so the words are not in time order. "
                "Fix: write them in the order they are spoken; rebuild build/words.json with the timeline step."
            )
        prev = w
        if w["w"].strip():
            kept.append({"text": w["w"].strip(), "t0": float(w["t0"]), "t1": float(w["t1"])})
    if not kept:
        raise SystemExit("captions: there are no words to caption. Fix: run the timeline step to transcribe the voice track (build/words.json).")
    return kept


def _cues(words, max_chars):
    cues, cur = [], []

    def flush():
        if cur:
            cues.append({"text": " ".join(w["text"] for w in cur), "t0": cur[0]["t0"], "t1": cur[-1]["t1"]})
            cur.clear()

    for w in words:
        if cur and len(" ".join([x["text"] for x in cur] + [w["text"]])) > max_chars:
            flush()
        cur.append(w)
        if SENTENCE_END.search(w["text"]):
            flush()
    flush()
    return cues


def _no_overlaps(cues):
    """A transcriber's word times can overlap by a few ms. The earlier cue gives way, so every cue still starts on its first word."""
    for i, c in enumerate(cues):
        nxt = cues[i + 1] if i + 1 < len(cues) else None
        if nxt and c["t1"] > nxt["t0"]:
            c["t1"] = nxt["t0"]
        if c["t1"] - c["t0"] < MIN_CUE_S:                      # two cues that begin together: the second starts as the first ends
            c["t1"] = c["t0"] + MIN_CUE_S
            if nxt and nxt["t0"] < c["t1"]:
                nxt["t0"] = c["t1"]


def write(words, out: Path, max_chars: int = 42) -> None:
    cues = _cues(_check(words, max_chars), max_chars)
    _no_overlaps(cues)
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("".join(f"{n}\n{_stamp(c['t0'])} --> {_stamp(c['t1'])}\n{c['text']}\n\n" for n, c in enumerate(cues, 1)))
