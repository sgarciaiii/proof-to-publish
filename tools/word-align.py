#!/usr/bin/env python3
"""
Re-time a narration words file to the voice-only stem by forced alignment.

Needs: ffmpeg (required); Python packages numpy, torch and torchaudio (required,
`pip3 install numpy torch torchaudio`). The first run downloads torchaudio's
WAV2VEC2_ASR_BASE_960H checkpoint (about 360 MB) into ~/.cache/torch; after that it runs offline.
English only.

Usage: python3 tools/word-align.py WORDS.json STEM.wav [-o OUT.json]
       (default OUT: WORDS.aligned.json beside the input)

Takes the words (the script as spoken) from WORDS.json, aligns them to the audio with torchaudio's
wav2vec2 base (WAV2VEC2_ASR_BASE_960H, CTC) and writes a flat list [{"text","t0","t1","score","aligned"}]
in seconds, which check-word-timing.py and any cue builder can read. Use the aligned file for every
cue, cut and caption; whisper.cpp's default word times run 0.3 to 1.0 s off at pauses.

Rules:
  - Word ends are the last character's model frame and can sit early, so land cues on t0 and use the
    next word's t0 for how long a word stays on screen.
  - Listen to words scored under 0.5 first; those are the ones most likely misplaced.
  - Resolution is one model frame, 20 ms.
  - Digits are spoken out ("180" -> "one hundred eighty"); an entry with nothing to hear (a bare "," or
    ".") gets zero width at the previous word's end and "aligned": false, so it covers no pause.
  - The audio runs through the model in 20 s steps with 5 s of context each side, because attention
    over a whole video does not fit in memory.
"""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from wordtiming import load_words  # noqa: E402

SR = 16000
HOP = 320                      # samples per model frame (20 ms)
STEP = 20 * SR                 # samples advanced per chunk (multiple of HOP, so frames stay on one grid)
CTX = 5 * SR                   # context either side

_ONES = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
         "sixteen seventeen eighteen nineteen").split()
_TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()


def _int_words(n: int) -> str:
    if n < 20:
        return _ONES[n]
    if n < 100:
        return _TENS[n // 10] + ("" if n % 10 == 0 else " " + _ONES[n % 10])
    if n < 1000:
        return _ONES[n // 100] + " hundred" + ("" if n % 100 == 0 else " " + _int_words(n % 100))
    if n < 1_000_000:
        return _int_words(n // 1000) + " thousand" + ("" if n % 1000 == 0 else " " + _int_words(n % 1000))
    return " ".join(_ONES[int(d)] for d in str(n))


def normalise(text: str) -> str:
    """Letters and apostrophes, uppercase, numbers spoken out. Empty string = nothing alignable."""
    t = re.sub(r"\d+", lambda m: " " + _int_words(int(m.group())) + " ", text.replace(",", ""))
    t = re.sub(r"[^A-Za-z' ]", " ", t).upper()
    return " ".join(t.split())


def split_entries(words: list[dict]) -> list[dict]:
    """One entry per spoken word: a multi-word entry ("it's thin. Plus") would otherwise get one span
    that covers the pause inside it. Pieces carry the parent's input times, which only feed the stats."""
    out = []
    for w in words:
        for piece in (w["text"].split() or [w["text"]]):
            out.append({"text": piece, "t0": w["t0"], "t1": w["t1"]})
    return out


def load_audio_16k(stem: str):
    import numpy as np

    r = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", stem, "-vn", "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
        capture_output=True, check=True,
    )
    return np.frombuffer(r.stdout, dtype=np.float32)


def emissions(model, audio):
    """Log-prob emissions for the whole file on one 20 ms frame grid, computed in overlapping chunks."""
    import torch

    n_frames = (len(audio) - 400) // HOP + 1
    out = []
    with torch.inference_mode():
        for start in range(0, len(audio), STEP):
            lo = max(0, start - CTX)
            hi = min(len(audio), start + STEP + CTX)
            chunk = torch.from_numpy(audio[lo:hi]).unsqueeze(0)
            em, _ = model(chunk)
            em = torch.log_softmax(em[0], dim=-1)
            first = (start - lo) // HOP                    # frames of leading context to drop
            keep = em[first: first + STEP // HOP]
            out.append(keep)
    em = torch.cat(out)[:n_frames]
    return em


def align(words: list[dict], stem: str) -> list[dict]:
    import numpy as np
    import torch
    import torchaudio

    bundle = torchaudio.pipelines.WAV2VEC2_ASR_BASE_960H
    model = bundle.get_model().eval()
    index = {c: i for i, c in enumerate(bundle.get_labels())}

    norm = [normalise(w["text"]) for w in words]
    ids, owner = [], []                                    # token ids; (word index, is_letter) per token
    for wi, n in enumerate(norm):
        if not n:
            continue
        if ids:
            ids.append(index["|"])
            owner.append((wi, False))
        for ch in n.replace(" ", "|"):
            ids.append(index[ch])
            owner.append((wi, ch != "|"))
    if not ids:
        raise ValueError("nothing alignable in the words file")

    audio = load_audio_16k(stem)
    em = emissions(model, audio)
    if em.size(0) < len(ids):
        raise ValueError("audio is shorter than the transcript can fit")
    targets = torch.tensor([ids], dtype=torch.int32)
    aligned, scores = torchaudio.functional.forced_align(em.unsqueeze(0), targets, blank=0)
    spans = torchaudio.functional.merge_tokens(aligned[0], scores[0].exp())
    if len(spans) != len(ids):
        raise RuntimeError(f"alignment returned {len(spans)} token spans for {len(ids)} tokens")

    sec = HOP / SR
    first, last, sc = {}, {}, {}
    for (wi, is_letter), sp in zip(owner, spans):
        if not is_letter:
            continue
        first.setdefault(wi, sp.start)
        last[wi] = sp.end
        sc.setdefault(wi, []).append(sp.score)

    out, prev_end = [], 0.0
    for wi, w in enumerate(words):
        if wi in first:
            t0, t1 = round(first[wi] * sec, 3), round(last[wi] * sec, 3)
            out.append({"text": w["text"], "t0": t0, "t1": t1,
                        "score": round(float(np.mean(sc[wi])), 3), "aligned": True})
            prev_end = t1
        else:  # nothing to hear (punctuation): zero width where the previous word ended, so it covers no pause
            out.append({"text": w["text"], "t0": prev_end, "t1": prev_end, "score": None, "aligned": False})
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description='Needs: ffmpeg (required); Python packages numpy, torch and torchaudio (required, NOT in the\nrequirements files: pip3 install numpy torch torchaudio). The first run downloads a ~360 MB\nalignment checkpoint into ~/.cache/torch. English only.\n\nRe-time a narration words file to the voice stem by forced alignment.', formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("words", help="words file (whisper.cpp JSON or a list of {text,t0,t1})")
    ap.add_argument("stem", help="voice-only audio stem")
    ap.add_argument("-o", "--out", help="output JSON (default: WORDS.aligned.json)")
    a = ap.parse_args()

    try:
        import numpy as np
        import torch  # noqa: F401
        import torchaudio  # noqa: F401
    except ImportError as e:
        print(f"word-align needs numpy, torch and torchaudio ({e}). Install: pip3 install numpy torch torchaudio",
              file=sys.stderr)
        return 2

    words = split_entries(load_words(a.words))
    out_path = Path(a.out) if a.out else Path(a.words).with_suffix(".aligned.json")
    result = align(words, a.stem)
    out_path.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")

    moved = [abs(r["t0"] - w["t0"]) for r, w in zip(result, words) if r["aligned"]]
    low = sum(1 for r in result if r["aligned"] and r["score"] < 0.5)
    print(f"{len(result)} words, {len(moved)} aligned, {len(result) - len(moved)} kept their input times")
    if moved:
        print(f"start-time shift vs input: mean {np.mean(moved):.3f} s, max {np.max(moved):.3f} s; "
              f"{low} words with score < 0.5 (look at those first)")
    print(f"wrote {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
