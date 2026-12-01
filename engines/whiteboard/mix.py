"""The sound of a whiteboard film: the narration and a music bed that ducks under the words. The drawing itself is silent:
the sound is the voice and, optionally, music.

    full(ep) -> <ep>/out/mix.wav    narration + ducked bed (or narration alone when film.json has no music)

A section has no sound of its own: splice.py lays its silent picture over the host video, whose audio is copied untouched.

Solves: sitting a bed under the narration without a loudness detector. Does not cover: generating the bed (the music build
step writes film/assets/music/bed.wav), mastering (../satire/master.sh sets -14 LUFS with one linear gain, so
every level here is relative), or the narration itself. Failure mode if misapplied: running it on a silent voice track,
which stops with a fix.

Levels. The bed is set to the skin's music_db in LUFS, then ducked DUCK_DB under every word of build/words.json. The voice
is left as given. Voice and bed are both measured on the mono 48 kHz samples that are mixed, not on the file they came
from: ffmpeg's stereo-to-mono downmix and a two-channel file's own reading differ by up to 3 dB.

Our own lufs() lives here on purpose: ../satire has a module of the same name, and the two must never meet on
one sys.path. The satire engine's music.py is loaded by file path for its loop_crossfade alone.
"""
import importlib.util
import json
import math
import re
import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf

ENGINE = Path(__file__).resolve().parent

SR = 48000

# the bed's ducking (as in the satire engine: keyed to exact times, fast attack, slow release)
DUCK_DB = -9.0
DUCK_PRE_S, DUCK_POST_S = 0.12, 0.20                   # the bed starts down just ahead of a word and stays down just after it
DUCK_UP_S, DUCK_DOWN_S = 0.07, 0.40                    # one-pole time constants: down fast, back up slowly
DUCK_RATE = 1000                                       # Hz of the control signal
FADE_IN_S, FADE_OUT_S = 0.4, 0.7
LOOP_XF_S = 1.0                                        # crossfade when a bed is shorter than the film

SILENT_LUFS = -70.0                                    # what ebur128 reports for silence, and the floor of what it can read


# ---------------------------------------------------------------- reading

def _read_json(path: Path, what: str, fix: str):
    if not path.is_file():
        raise SystemExit(f"{what}: {path} does not exist. Fix: {fix}")
    try:
        return json.loads(path.read_text())
    except json.JSONDecodeError as e:
        raise SystemExit(f"{what}: {path} is not valid JSON ({e}). Fix: {fix}")


def _film(ep: Path, what: str) -> dict:
    film = _read_json(ep / "build" / "jobs.json", what, "run the `film` step first.")
    for key in ("jobs", "dur", "skin"):
        if key not in film:
            raise SystemExit(f"{what}: {ep}/build/jobs.json has no {key!r}. Fix: run the `film` step again.")
    return film


def _skin_value(film: dict, key: str, what: str):
    if key not in film["skin"]:
        raise SystemExit(f"{what}: the skin in build/jobs.json has no {key!r}. Fix: add it to the skin in skins/ and run the `film` step again.")
    return film["skin"][key]


def _integrated(returncode: int, stderr: str, what: str, fix: str) -> float:
    found = re.findall(r"\bI:\s+(-?[\d.]+|-inf)\s+LUFS", stderr)
    if returncode != 0 or not found:
        raise SystemExit(f"lufs: ffmpeg could not measure {what} (exit {returncode}: {stderr.strip()[-200:]}). Fix: {fix}")
    return float(found[-1])


def lufs(path) -> float:
    """Integrated loudness of any audio or video file in LUFS (ffmpeg ebur128). Silence reads -70.0."""
    r = subprocess.run(
        ["ffmpeg", "-nostdin", "-hide_banner", "-nostats", "-i", str(path), "-vn", "-af", "ebur128=framelog=quiet", "-f", "null", "-"],
        capture_output=True, text=True,
    )
    return _integrated(r.returncode, r.stderr, str(path), f"check the file plays with `ffmpeg -i {path}`.")


def lufs_of(samples) -> float:
    """Integrated loudness in LUFS of mono 48 kHz samples: the reading of exactly what gets mixed."""
    r = subprocess.run(
        ["ffmpeg", "-nostdin", "-hide_banner", "-nostats", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-", "-af", "ebur128=framelog=quiet", "-f", "null", "-"],
        input=np.ascontiguousarray(samples, dtype="<f4").tobytes(), capture_output=True,
    )
    return _integrated(r.returncode, r.stderr.decode(errors="replace"), "the samples", "check that ffmpeg is installed and the samples are finite.")


def _decode(path: Path, what: str, fix: str) -> np.ndarray:
    """Any audio file as mono float32 at 48 kHz, so a voice or bed at another rate is resampled and never misread."""
    path = Path(path)
    if not path.is_file():
        raise SystemExit(f"{what}: {path} does not exist. Fix: {fix}")
    r = subprocess.run(
        ["ffmpeg", "-nostdin", "-loglevel", "error", "-i", str(path), "-vn", "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
        capture_output=True,
    )
    if r.returncode != 0 or not r.stdout:
        raise SystemExit(f"{what}: ffmpeg could not read {path} ({r.stderr.decode(errors='replace').strip()[-200:] or 'no audio in it'}). Fix: {fix}")
    return np.frombuffer(r.stdout, dtype="<f4").copy()


def _check_voice_lufs(value: float, who: str):
    if not math.isfinite(value) or value <= SILENT_LUFS:
        raise SystemExit(
            f"{who} measures {value} LUFS, which is silence (or under 0.4 s of sound), so the film would have no narration. "
            "Fix: write the voice track again (vo/vo.wav) and check it plays; a real read measures around -30 to -15 LUFS."
        )


def _voice(ep: Path, what: str):
    """(mono 48 kHz samples, their integrated LUFS) of <ep>/vo/vo.wav."""
    path = ep / "vo" / "vo.wav"
    samples = _decode(path, what, "run the `timeline` step so vo/vo.wav exists.")
    value = lufs_of(samples)
    _check_voice_lufs(value, f"{what}: the voice at {path}")
    return samples, value


def _write_stereo(path: Path, mono: np.ndarray):
    path.parent.mkdir(parents=True, exist_ok=True)
    sf.write(path, np.stack([mono, mono], axis=1), SR, subtype="FLOAT")


# ---------------------------------------------------------------- the bed

def _onepole(x: np.ndarray, up_s: float, down_s: float, rate: int) -> np.ndarray:
    a_up, a_dn, y, out = math.exp(-1 / (up_s * rate)), math.exp(-1 / (down_s * rate)), 0.0, np.empty_like(x)
    for i, v in enumerate(x):
        a = a_up if v > y else a_dn
        y = a * y + (1 - a) * v
        out[i] = y
    return out


def _is_time(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def duck_db(words, dur: float) -> np.ndarray:
    """The bed's gain in dB at DUCK_RATE Hz, 0 to DUCK_DB: down under every word's time (from words.json), never from the audio."""
    for i, w in enumerate(words):
        if not (isinstance(w, dict) and _is_time(w.get("t0")) and _is_time(w.get("t1"))):
            raise SystemExit(f"mix: word {i} of build/words.json is {w!r}, which has no t0 and t1 in seconds, so the bed cannot be ducked under it. Fix: rebuild build/words.json with the timeline step.")
    act = np.zeros(int(dur * DUCK_RATE) + 1)
    for w in words:
        act[int(max(0.0, w["t0"] - DUCK_PRE_S) * DUCK_RATE):int((w["t1"] + DUCK_POST_S) * DUCK_RATE)] = 1.0
    return DUCK_DB * _onepole(act, DUCK_UP_S, DUCK_DOWN_S, DUCK_RATE)


def _loop_crossfade():
    path = ENGINE.parent / "satire" / "music.py"
    if not path.is_file():
        raise SystemExit(f"mix: {path} does not exist, and a bed shorter than the film is looped with its loop_crossfade. Fix: keep engines/satire/ beside engines/whiteboard/.")
    spec = importlib.util.spec_from_file_location("satire_music", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.loop_crossfade


def _clock_words(ep: Path) -> list:
    path = ep / "build" / "words.json"
    data = _read_json(path, "mix", "run the timeline step to transcribe the voice track.")
    fix = "rebuild build/words.json with the timeline step."
    if not isinstance(data, dict):
        raise SystemExit(f"mix: {path} is a {type(data).__name__}; it must be {{\"words\": [...]}}, a list of words under the key 'words'. Fix: {fix}")
    if "words" not in data:
        raise SystemExit(f"mix: {path} has no 'words' key. Fix: {fix}")
    if not isinstance(data["words"], list):
        raise SystemExit(f"mix: 'words' in {path} is a {type(data['words']).__name__}, not a list. Fix: {fix}")
    if not data["words"]:
        raise SystemExit(f"mix: {path} has no words, so nothing tells the bed when to duck. Fix: {fix}")
    return data["words"]


def _bed(ep: Path, n: int, music_db: float):
    """The ducked bed as float32 (n,), or None when the film has no bed."""
    path = ep / "film" / "assets" / "music" / "bed.wav"
    if not path.is_file():
        return None
    bed = _decode(path, "mix", "build the music so film/assets/music/bed.wav exists.")
    bed_lufs = lufs_of(bed)
    if not math.isfinite(bed_lufs) or bed_lufs <= SILENT_LUFS:
        raise SystemExit(f"mix: the bed {path} measures {bed_lufs} LUFS, which is silence. Fix: build the music again (it is optional; delete the file to mix without one).")
    if len(bed) < n:
        if len(bed) < 2 * LOOP_XF_S * SR:
            raise SystemExit(f"mix: the bed {path} is {len(bed) / SR:.1f} s, too short to loop (it needs {2 * LOOP_XF_S:.0f} s or more for the crossfade). Fix: build the music again.")
        bed = _loop_crossfade()(bed, n, int(LOOP_XF_S * SR))
    bed = bed[:n] * 10 ** ((music_db - bed_lufs) / 20)

    curve = duck_db(_clock_words(ep), n / SR)
    gain = 10 ** (np.interp(np.arange(n) / SR, np.arange(len(curve)) / DUCK_RATE, curve) / 20)
    t = np.arange(n)
    fade = np.minimum(1, t / (FADE_IN_S * SR)) * np.minimum(1, (n - t) / (FADE_OUT_S * SR))
    return (bed * gain * fade).astype(np.float32)


# ---------------------------------------------------------------- the mix

def full(ep) -> None:
    """<ep>/out/mix.wav: narration + the ducked bed, 48 kHz stereo float. The master (master.sh) sets -14 LUFS."""
    ep = Path(ep)
    film = _film(ep, "mix.full")
    n = int(round(film["dur"] * SR))
    voice, voice_lufs = _voice(ep, "mix.full")
    if len(voice) > n + SR:
        raise SystemExit(
            f"mix.full: the voice at {ep / 'vo' / 'vo.wav'} runs {len(voice) / SR:.1f} s but the film in build/jobs.json is {n / SR:.1f} s, "
            "so the end of the track would be cut off. Either jobs.json is stale (compiled against a shorter voice track), or the track runs on "
            "well past the last word plus S.hold. Fix: run the `film` step so the film's length follows the voice; if that changes nothing, lengthen "
            "S.hold in scene.js to keep the tail, or set voice.end in film.json to where the speech stops and run the `timeline` step."
        )
    voice = np.pad(voice, (0, max(0, n - len(voice))))[:n]
    music_db = _skin_value(film, "music_db", "mix.full")

    bed = _bed(ep, n, music_db)
    mixed = voice + (bed if bed is not None else 0)
    _write_stereo(ep / "out" / "mix.wav", mixed.astype(np.float32))
    peak = 20 * np.log10(max(1e-9, float(np.abs(mixed).max())))
    print(f"mix: {n / SR:.2f} s, voice {voice_lufs:.1f} LUFS, "
          + (f"bed {music_db} LUFS ducked {DUCK_DB:g} dB" if bed is not None else "NO music bed") + f", peak {peak:.1f} dBFS")
