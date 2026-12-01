#!/usr/bin/env python3
"""
Shared reader for narration word-timing files, used by word-align.py and
check-word-timing.py.

Needs: nothing outside Python.

Two shapes are accepted:
  - whisper.cpp JSON ("transcription" list, each entry {"offsets": {"from","to"} in ms, "text"})
  - a flat list, or {"words": [...]}, of {"text"|"word"|"w", "t0"|"start"|"s", "t1"|"end"|"e"}
    in seconds (what word-align.py writes, and what most word-level exporters produce)

load_words() returns [{"text", "t0", "t1"}, ...] in seconds, skipping blank entries and
bracketed whisper markers such as [BLANK_AUDIO].
"""

import json
from pathlib import Path


def _keep(text) -> bool:
    t = str(text).strip()
    return bool(t) and not (t.startswith("[") and t.endswith("]"))


def load_words(path) -> list[dict]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    out = []
    if isinstance(data, dict) and "transcription" in data:
        for seg in data["transcription"]:
            off = seg.get("offsets")
            if off and _keep(seg.get("text", "")):
                out.append({"text": seg["text"], "t0": off["from"] / 1000.0, "t1": off["to"] / 1000.0})
        return out
    if isinstance(data, dict) and "words" in data:
        data = data["words"]
    if isinstance(data, list):
        for w in data:
            text = w.get("text", w.get("word", w.get("w")))
            t0 = w.get("t0", w.get("start", w.get("s")))
            t1 = w.get("t1", w.get("end", w.get("e")))
            if text is None or t0 is None or t1 is None:
                raise ValueError(f"{path}: entry without text/t0/t1: {w!r}")
            if _keep(text):
                out.append({"text": text, "t0": float(t0), "t1": float(t1)})
        return out
    raise ValueError(f"{path}: not a whisper.cpp JSON and not a list of words")


if __name__ == "__main__":
    print("Needs: nothing outside Python (standard library only).\n\n"
          "wordtiming.py is a library, not a command: the shared word-timing reader used by word-align.py and check-word-timing.py.")
