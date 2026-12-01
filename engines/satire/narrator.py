#!/usr/bin/env python3
"""The narrator, two ways. A plan picks one through NARRATOR in plan.py (timeline.py does the choosing):

  - YOUR OWN RECORDING (the default; needs only ffmpeg): NARRATOR = {"takes": "takes/"}. You record one audio file
    per narrator line; take() turns each into the same 48 kHz mono, silence-trimmed line the synthetic route makes.
    `python3 -I build.py <project> takes` lists the files and the words for each (takes/lines.txt).
  - VOICESTUDIO (optional): every line is spoken by VoiceStudio's local HTTP API (OmniVoice backend, default
    127.0.0.1:3900), cloning ONE short reference read, so the voice cannot drift between lines.
    VoiceStudio: https://github.com/debpalash/VoiceStudio (formerly OmniVoice-Studio); this repo hasn't verified the
    install steps.

Usage:
    python3 -I narrator.py --take <recording> out.wav     convert one recorded line (any format ffmpeg reads)
    python3 -I narrator.py "Some line." out.wav           speak one line through VoiceStudio
    python3 -I narrator.py --design ["male, middle-aged, low pitch, american accent"]

VoiceStudio route only: the reference is yours to supply (none ships with this repo):
    narrator/ref.wav   a 3-10 second WAV of the voice (the API refuses a longer reference)
    narrator/ref.txt   the exact words spoken in it
A project can bring its own voice in <project>/narrator/ (same two files); timeline.py prefers that folder.
No recording? `--design` asks VoiceStudio to invent a synthetic voice from a description and saves it as the reference.

As a module: take(src, out_wav) -> seconds; say(text, out_wav, speed=None, ref=None, seed=None) -> seconds.
  ref   None = narrator/ beside this file; or a folder holding ref.wav + ref.txt.
  seed  a fresh take of one line. The engine is deterministic per seed, so a garbled line (a repeated phrase, a dropped
        or invented word) comes back garbled on every re-run until you give it another seed.
Lines are cached by a hash of text + settings + reference (cache dir beside out_wav), so a rebuild costs nothing.
Output: 48 kHz mono 16-bit, leading/trailing silence trimmed to 40 ms.

Environment:
  VOICESTUDIO_URL          base URL (default http://127.0.0.1:3900)
  NARRATOR_UNLOAD_EVERY    unload the OmniVoice sidecar after this many fresh generations (default 25, 0 = never).
                           The sidecar grows with every generation until calls fail with out-of-memory errors;
                           unloading it makes the next call start a fresh one (about 20 s).
"""
import hashlib
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
import uuid
from pathlib import Path

import numpy as np
import soundfile as sf

HERE = Path(__file__).resolve().parent
BASE = os.environ.get("VOICESTUDIO_URL", "http://127.0.0.1:3900").rstrip("/")
API = BASE + "/generate"
UNLOAD = BASE + "/model/unload/sidecar:omnivoice"
UNLOAD_EVERY = int(os.environ.get("NARRATOR_UNLOAD_EVERY", "25"))
DEFAULT_REF = HERE / "narrator"
DEFAULT_SPEED = 1.0
REF_MAX_S = 10.0
DESIGN = "male, middle-aged, low pitch, american accent"
DESIGN_TEXT = "This is the narrator. I have read the terms and conditions. All of them."
SETTINGS = {"num_step": 32, "speed": DEFAULT_SPEED, "seed": 4242, "guidance_scale": 2.0}
_fresh = 0


def _missing(d):
    raise SystemExit(
        f"No narrator reference in {d}/. Put a 3-10 second WAV of the narrator's voice at {d}/ref.wav and the exact "
        f"words it says in {d}/ref.txt (or run `python3 -I narrator.py --design` to make a synthetic one).")


def _post(url, fields, files=()):
    """multipart/form-data POST; returns the response body (the WAV bytes)."""
    b = uuid.uuid4().hex
    body = bytearray()
    for k, v in fields.items():
        body += f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
    for k, p in files:
        body += f'--{b}\r\nContent-Disposition: form-data; name="{k}"; filename="{Path(p).name}"\r\nContent-Type: audio/wav\r\n\r\n'.encode()
        body += Path(p).read_bytes() + b"\r\n"
    body += f"--{b}--\r\n".encode()
    req = urllib.request.Request(url, data=bytes(body), headers={"Content-Type": f"multipart/form-data; boundary={b}"})
    try:
        with urllib.request.urlopen(req, timeout=600) as r:
            data = r.read()
    except urllib.error.HTTPError as e:
        raise SystemExit(f"VoiceStudio refused the line (HTTP {e.code}): {e.read()[:300]!r}")
    except urllib.error.URLError as e:
        raise SystemExit(f"VoiceStudio is not reachable at {BASE} ({e.reason}). Start the VoiceStudio app on this machine "
                         f"(or set VOICESTUDIO_URL), then run the step again.")
    if data[:4] != b"RIFF":
        raise RuntimeError(f"VoiceStudio did not return a WAV: {data[:300]!r}")
    return data


def _unload():
    """Free the OmniVoice sidecar; the next call spawns a fresh one. Returns 200 even when nothing is loaded."""
    try:
        urllib.request.urlopen(urllib.request.Request(UNLOAD, data=b"", method="POST"), timeout=120).read()
        print("  (narrator: unloaded the VoiceStudio sidecar)", flush=True)
    except Exception as e:                                   # a failed unload never stops the build
        print(f"  (narrator: sidecar unload failed: {e})", flush=True)


def _finish(raw_wav, out_wav):
    """trim silence to 40 ms each side, resample to 48k, write 16-bit mono."""
    tmp = Path(out_wav).with_suffix(".raw.wav")
    tmp.write_bytes(raw_wav)
    x, sr = sf.read(tmp, dtype="float32")
    if x.ndim > 1:
        x = x.mean(axis=1)
    env = np.convolve(np.abs(x), np.ones(int(sr * 0.01)) / int(sr * 0.01), mode="same")
    on = np.where(env > 10 ** (-42 / 20))[0]
    if len(on):
        pad = int(sr * 0.04)
        x = x[max(0, on[0] - pad): min(len(x), on[-1] + pad)]
    sf.write(tmp, x, sr)
    subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-i", str(tmp), "-ar", "48000", "-ac", "1",
                    "-c:a", "pcm_s16le", str(out_wav)], check=True)
    tmp.unlink()
    return sf.info(str(out_wav)).duration


def take(src, out_wav):
    """Your own recording of one line -> the same 48 kHz mono 16-bit, silence-trimmed file say() makes."""
    out_wav = Path(out_wav)
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_wav.with_suffix(".take.wav")
    r = subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-i", str(src), "-ac", "1", "-c:a", "pcm_s16le",
                        str(tmp)], capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(f"ffmpeg could not read the take {src}: {r.stderr.strip()[-300:]}")
    d = _finish(tmp.read_bytes(), out_wav)
    tmp.unlink()
    return d


def design(desc=DESIGN, d=DEFAULT_REF):
    """Invent a synthetic voice from a description and save it as the reference (no real person's voice involved)."""
    d.mkdir(parents=True, exist_ok=True)
    raw = _post(API, {"text": DESIGN_TEXT, "instruct": desc, "language": "English", **SETTINGS})
    (d / "ref.wav").write_bytes(raw)
    (d / "ref.txt").write_text(DESIGN_TEXT + "\n")
    s = sf.info(str(d / "ref.wav")).duration
    print(f"ref: {s:.2f}s -> {d / 'ref.wav'}" + ("" if s <= REF_MAX_S else f"  (over {REF_MAX_S:g} s: trim it before use)"))


def _voice(ref, speed):
    """-> (ref_wav, ref_txt, settings, cache identity) for ref None (default folder) or a folder."""
    d = Path(ref) if ref else DEFAULT_REF
    w, t = d / "ref.wav", d / "ref.txt"
    if not w.exists() or not t.exists():
        _missing(d)
    s = sf.info(str(w)).duration
    if s > REF_MAX_S:
        raise SystemExit(f"{w} is {s:.1f} s; VoiceStudio refuses a reference over {REF_MAX_S:g} s. Cut it to one 3-10 s "
                         f"sentence and put exactly those words in {t}.")
    return w, t, dict(SETTINGS, speed=speed or DEFAULT_SPEED), [t.read_text().strip(), hashlib.sha1(w.read_bytes()).hexdigest()]


def say(text, out_wav, speed=None, ref=None, seed=None):
    global _fresh
    out_wav = Path(out_wav)
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    ref_wav, ref_txt, s, ident = _voice(ref, speed)
    if seed is not None:
        s["seed"] = seed
    key = hashlib.sha1(json.dumps([text, s, *ident], sort_keys=True).encode()).hexdigest()[:12]
    cache = out_wav.parent / ".cache" / f"{key}.wav"
    if not cache.exists():
        cache.parent.mkdir(parents=True, exist_ok=True)
        if UNLOAD_EVERY and _fresh and _fresh % UNLOAD_EVERY == 0:
            _unload()
        raw = _post(API, {"text": text, "ref_text": ref_txt.read_text().strip(), "language": "English", **s},
                    files=[("ref_audio", ref_wav)])
        _fresh += 1
        _finish(raw, cache)
    out_wav.write_bytes(cache.read_bytes())
    return sf.info(str(out_wav)).duration


if __name__ == "__main__":
    if sys.argv[1:2] in (["-h"], ["--help"]) or len(sys.argv) < 2:
        print(__doc__)
        raise SystemExit(0 if len(sys.argv) > 1 else 2)
    if sys.argv[1:2] == ["--take"] and len(sys.argv) == 4:
        print(f"{take(sys.argv[2], sys.argv[3]):.2f}s -> {sys.argv[3]}")
    elif sys.argv[1:2] == ["--design"]:
        design(sys.argv[2] if len(sys.argv) > 2 else DESIGN)
    elif len(sys.argv) == 3:
        print(f"{say(sys.argv[1], sys.argv[2]):.2f}s -> {sys.argv[2]}")
    else:
        raise SystemExit(__doc__)
