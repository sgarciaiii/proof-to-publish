"""The word clock: voice track -> spoken words with real timestamps.

Scenes cue on spoken words, so everything downstream (timeline.js's `T`) reads `<episode>/build/words.json`,
written here. Timing comes from faster-whisper word timestamps; when the script is known, wrong words are
corrected against it and only the spelling changes, never the timing.

Solves: voice wav (whole track or an excerpt) -> [{"w", "t0", "t1"}], and refusing to build on a clock that no
longer matches the voice. Does not cover: pacing (pace.py), or deciding what a scene cues on (timeline.js).
Failure mode if misapplied: building scenes on a stale words.json after the voice was re-recorded; require_fresh
exists to stop exactly that.

Runs under system `python3 -I` (faster_whisper, numpy, scipy, soundfile live there; the engine .venv has none of
faster_whisper). The model loads on the first transcribe, not on import.
"""
import difflib
import hashlib
import json
from math import gcd
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly

# "small" is Systran/faster-whisper-small, already in the machine's Hugging Face cache (484 MB, int8 on CPU). The
# English-only small.en is the same size but is not cached here, so it would be a download. Swap the name to
# "small.en" and drop LANGUAGE when it is wanted.
MODEL = "small"
LANGUAGE = "en"
WHISPER_SR = 16000

_model = None


def norm(text):
    """Comparison key: lower case, letters and digits only. "Code," and "code" are the same word."""
    return "".join(ch for ch in text.casefold() if ch.isalnum())


def _load_model():
    global _model
    if _model is None:
        from faster_whisper import WhisperModel
        _model = WhisperModel(MODEL, device="cpu", compute_type="int8")
    return _model


def _whisper_words(samples):
    """Whisper over 16 kHz mono float32 samples -> [{"w", "t0", "t1"}] in seconds from the first sample.

    The one seam to the model: tests replace it with a stand-in that reads the audio it is handed.
    """
    segments, _ = _load_model().transcribe(
        samples, language=LANGUAGE, word_timestamps=True,
        condition_on_previous_text=False,   # a repeated-phrase loop must not carry into the next 30 s
    )
    words = []
    for segment in segments:
        for w in segment.words or []:
            text = w.word.strip()
            if text:
                words.append({"w": text, "t0": round(float(w.start), 3), "t1": round(float(w.end), 3)})
    return words


def _script_tokens(script):
    """Whitespace tokens as [key, spelling]. A token with no letter or digit ("—") rides on the word before it."""
    tokens = []
    for raw in script.split():
        key = norm(raw)
        if key:
            tokens.append([key, raw])
        elif tokens:
            tokens[-1][1] += raw
    return tokens


def correct(words, script):
    """Respell whisper's words from the script. Timings are whisper's, always.

    Words are compared case-insensitively with punctuation ignored, and a matched word takes the script's spelling
    (punctuation included). Where whisper heard a different number of words than the script has (a split like
    "you tube", an extra "uh", a skipped word), whisper's words stay as heard: a timing is never invented for a
    script word nobody was heard saying.
    """
    tokens = _script_tokens(script)
    matcher = difflib.SequenceMatcher(None, [norm(w["w"]) for w in words], [k for k, _ in tokens], autojunk=False)
    out = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal" or (tag == "replace" and i2 - i1 == j2 - j1):
            for heard, (_, spelled) in zip(words[i1:i2], tokens[j1:j2]):
                out.append({"w": spelled, "t0": heard["t0"], "t1": heard["t1"]})
        elif tag in ("replace", "delete"):
            out.extend({"w": w["w"], "t0": w["t0"], "t1": w["t1"]} for w in words[i1:i2])
        # "insert": script words with no heard counterpart get no entry
    return out


def transcribe(wav, start=0, end=None, script=None):
    """Spoken words of `wav` between `start` and `end` seconds -> [{"w", "t0", "t1"}].

    Times are relative to `start`, and only words inside the window come back: Whisper is handed the window and
    nothing else. With `script`, misheard words are corrected against it (see `correct`).
    """
    data, sr = sf.read(wav, dtype="float32", always_2d=True)
    total = len(data) / sr
    lo = float(start)
    hi = total if end is None else min(float(end), total)
    if lo < 0 or hi <= lo:
        raise SystemExit(
            f"{Path(wav).name} is {total:.2f} s long, so the window start={start} end={end} holds no audio. "
            f"Fix: pass a start inside the track and an end after it.")
    mono = data[round(lo * sr):round(hi * sr)].mean(axis=1)
    if sr != WHISPER_SR:
        g = gcd(sr, WHISPER_SR)
        mono = resample_poly(mono, WHISPER_SR // g, sr // g)
    width = hi - lo

    words = []
    for w in _whisper_words(np.ascontiguousarray(mono, dtype="float32")):
        if w["t0"] >= width:
            continue                              # heard past the window's last sample: not in the window
        words.append({"w": w["w"], "t0": max(0.0, w["t0"]), "t1": min(w["t1"], width)})
    return correct(words, script) if script else words


# ---- words.json and staleness --------------------------------------------------------------------------------------

def hash_wav(wav):
    """sha256 of the wav's bytes: the identity of the voice track a clock was made from."""
    return hashlib.sha256(Path(wav).read_bytes()).hexdigest()


def _stamp(source_hash, start, end):
    """The stored hash. The default window (the whole track) is the plain wav hash; any other window is mixed in,
    so changing start or end makes the clock stale just as changing the voice does."""
    if float(start) == 0 and end is None:
        return source_hash
    return hashlib.sha256(f"{source_hash}|{float(start)}|{end if end is None else float(end)}".encode()).hexdigest()


def _words_path(ep):
    return Path(ep) / "build" / "words.json"


def write(ep, words, source_hash, *, start=0, end=None, inputs=None):
    """Write `<ep>/build/words.json` as {"hash", "words"}, plus "inputs" when given. `source_hash` is `hash_wav(...)` of the voice
    track; `inputs` is the hash of what the track was made from (build.clock_inputs)."""
    path = _words_path(ep)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {"hash": _stamp(source_hash, start, end), "words": words}
    if inputs is not None:
        data["inputs"] = inputs
    path.write_text(json.dumps(data, indent=1))


def require_fresh(ep, wav, *, start=0, end=None):
    """Stop the build (SystemExit) unless words.json was made from this exact voice track and window."""
    path = _words_path(ep)
    fix = "re-run the `timeline` step (python3 -I build.py <episode> timeline) to rebuild the word clock"
    if not path.exists():
        raise SystemExit(f"{path} does not exist, so scenes have no word clock to cue on. Fix: {fix}.")
    try:
        stored = json.loads(path.read_text())["hash"]
    except (ValueError, KeyError) as e:
        raise SystemExit(f"{path} is unreadable ({e!r}). Fix: {fix}.")
    if stored != _stamp(hash_wav(wav), start, end):
        raise SystemExit(
            f"The word clock is stale: {path} was made from a different voice track or excerpt window than "
            f"{Path(wav).name} (start={start}, end={end}). Cues would land on the wrong words. Fix: {fix}.")
