"""Pacing: add pauses to a voice track, only where a pause belongs, without a click.

A pause is {"after_word": <index into words>, "dur": <seconds>}. It goes in only when both hold:
  1. the word it follows ends a sentence or a clause (".", "!", "?", ",", ";", ":", a dash), and
  2. the audio between that word and the next is real silence, measured, not taken from Whisper's word edges.
The pause itself is room tone sampled from the track's own quietest stretch, joined with 8 ms crossfades that sit
wholly inside the silence. No word is stretched or touched: speech samples come out bit-exact.

Solves: breathing room at breaks, with the word clock shifted to match the new audio.
Does not cover: deciding where pauses go (the episode plan does), or any change to the speech itself.
Failure mode if misapplied: a pause cut into speech clicks or chops a word, so every pause is checked against the
audio first and refused otherwise. A section laid over a host video's continuous voice takes no pauses at all.

Runs under system `python3 -I` (numpy, soundfile).
"""
import re
import shutil
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import soundfile as sf

CROSSFADE_S = 0.008          # every join
BLOCK_S = 0.005              # level is measured in 5 ms blocks
MIN_SILENCE_S = 0.040        # a pause needs this much quiet around the cut: 2.5 crossfades on each side
SLACK_S = 0.060              # Whisper's word edges are fuzzy by about this much; look this far past them
TONE_MAX_S = 0.5             # longest room-tone sample; longer pauses tile it
QUIET_DB_BELOW_SPEECH = 25   # "silence" is never louder than this far under the track's speech level
QUIET_ABSOLUTE_MS = 1e-5     # -50 dBFS mean-square: inaudible next to speech, so silent however quiet the track's floor. Charon's sentence joins sit at -50 to -64 dBFS over a -70 floor
DEAD_MS = 1e-9               # -90 dBFS mean-square: digital silence (a zeroed head or tail), not room tone
MIN_TONE_S = 0.100           # room tone must be a real stretch this long, not the tail of one word
BREAK = re.compile(r"[.!?…,;:—–][\"'”’)\]]*$")


def crossfade_join(a, b, n):
    """Join a then b (samples x channels), overlapping their last/first `n` samples with a raised-cosine fade.

    The two gains sum to 1 at every sample, so steady room tone stays steady through the join.
    """
    n = min(n, len(a), len(b))
    theta = (np.arange(n) + 0.5) / n * (np.pi / 2)
    fade_in = (np.sin(theta) ** 2)[:, None]
    mixed = a[len(a) - n:] * (1 - fade_in) + b[:n] * fade_in
    return np.concatenate([a[:len(a) - n], mixed, b[n:]])


def _splice(parts, n):
    out = parts[0]
    for part in parts[1:]:
        out = crossfade_join(out, part, n)
    return out


def _fail(message, fix):
    raise SystemExit(f"{message} Fix: {fix}")


def _check_pauses(words, pauses):
    seen = set()
    for p in pauses:
        i, dur = p.get("after_word"), p.get("dur")
        if not isinstance(i, int) or isinstance(i, bool) or not 0 <= i < len(words):
            _fail(f"pause {p!r} has after_word outside the {len(words)} words.", "use an index from 0 to len(words)-1.")
        if not isinstance(dur, (int, float)) or isinstance(dur, bool) or dur <= 0:
            _fail(f"pause after word {i} has dur {dur!r}.", "give dur in seconds, above 0.")
        if i in seen:
            _fail(f"two pauses follow word {i} ({words[i]['w']!r}); the second would land on the first.",
                  "merge them into one pause with the total dur.")
        seen.add(i)
        if not BREAK.search(words[i]["w"]):
            _fail(f"word {i} ({words[i]['w']!r}) does not end a sentence or clause, so there is no break to pause at.",
                  "put the pause after a word ending in . ! ? , ; : or a dash, or add that punctuation to the script.")


def _levels(data, sr):
    """Mean-square level per 5 ms block, all channels averaged."""
    block = round(BLOCK_S * sr)
    power = np.square(data).mean(axis=1)               # float32: a long film must not triple in memory
    n = len(power) // block
    if n == 0:
        _fail("the voice track is shorter than one 5 ms block.", "pass the real voice wav.")
    return power[:n * block].reshape(n, block).mean(axis=1).astype("float64"), block


@dataclass
class _Track:
    ms: np.ndarray        # mean-square level per 5 ms block
    silent: np.ndarray    # per block: quiet enough to pause in
    tone: np.ndarray      # room tone samples
    block: int            # samples per block
    limit: float          # mean-square at or under which a block is silent
    cap: float            # the ceiling on that limit, 25 dB under the speech level
    floor_ms: float       # the stretch the limit was set from
    floor_t: float        # ... and where it is, in seconds
    binds: str            # what set the limit: "floor", "absolute" (the -50 dBFS line) or "speech" (25 dB under the speech)


def _db(mean_square):
    return 10 * np.log10(max(mean_square, 1e-12))


def _grow(start, width, ok, cap_blocks):
    """Block range [lo, hi) around a `width`-block window, widened one block per side while `ok` holds."""
    lo, hi = start, start + width
    while hi - lo < cap_blocks:
        before = (lo, hi)
        if lo > 0 and ok[lo - 1]:
            lo -= 1
        if hi - lo < cap_blocks and hi < len(ok) and ok[hi]:
            hi += 1
        if (lo, hi) == before:
            break
    return lo, hi


def _analyse(data, sr):
    """Measure the track: what counts as silence in it, and the room tone to pause with.

    The floor is the quietest live stretch of at least 100 ms. Digital silence (below -90 dBFS: a zeroed head or
    tail, a dead patch) is not a floor, it is the absence of a recording, so windows holding any of it are skipped
    and the room tone is only ever grown through live blocks. Live windows are tried quietest first, and the first
    whose quiet run reaches 100 ms wins: the single quietest 50 ms can be a narrow lull that is too short to loop,
    and that must not push the floor to zero. Only when no live window qualifies (the track's own gaps are digital
    zero) does the quietest window of all set the floor. "Quiet" is 6 dB over the floor, or -50 dBFS if that is louder,
    never louder than 25 dB under the speech level, so a track with no real gaps finds no silence instead of calling
    soft speech silence. Room tone is sampled at the floor's own limit, never the -50 dBFS line, so it stays the room.
    """
    ms, block = _levels(data, sr)
    width = min(10, len(ms))
    live = ms > DEAD_MS

    def windowed(a):
        c = np.concatenate([[0.0], np.cumsum(a)])
        return (c[width:] - c[:-width]) / width

    def limit_for(floor):
        return min(max(4 * floor, 1e-7), cap)                     # 1e-7 = -70 dBFS

    windows = windowed(ms)
    all_live = windowed((~live).astype("float64")) == 0
    speech = np.percentile(ms[live], 90) if live.any() else 0.0
    cap = speech * 10 ** (-QUIET_DB_BELOW_SPEECH / 10)
    run_cap = round(TONE_MAX_S / BLOCK_S)

    pick = None
    candidates = np.flatnonzero(all_live)
    for k in candidates[np.argsort(windows[candidates], kind="stable")]:
        if windows[k] > cap:
            break                                                 # louder than that is speech, not a floor
        limit = limit_for(windows[k])
        lo, hi = _grow(int(k), width, (ms <= limit) & live, run_cap)
        if (hi - lo) * BLOCK_S >= MIN_TONE_S:
            pick = (int(k), limit, lo, hi)
            break
    if pick is None:                                              # the gaps themselves are digital zero
        k = int(windows.argmin())
        limit = limit_for(windows[k])
        lo, hi = _grow(k, width, ms <= limit, run_cap)
        pick = (k, limit, lo, hi)
    k, limit, lo, hi = pick

    if hi - lo > 4:
        lo, hi = lo + 1, hi - 1           # keep clear of the speech edge
    tone = data[lo * block:hi * block]
    if len(tone) <= 2 * round(CROSSFADE_S * sr):
        _fail("the voice track has no quiet stretch long enough to sample room tone from.",
              "pass the real voice track, not a clip trimmed to the speech.")
    line = min(QUIET_ABSOLUTE_MS, cap)
    quiet = max(limit, line)
    binds = "speech" if quiet >= cap else "floor" if limit > line else "absolute" if line == QUIET_ABSOLUTE_MS else "speech"
    return _Track(ms, ms <= quiet, tone, block, quiet, cap, float(windows[k]), k * BLOCK_S, binds)


def _longest_run(mask):
    """(start, length) of the longest run of True in `mask`."""
    best_start = best_len = run_start = run = 0
    for b, on in enumerate(mask):
        if on:
            if run == 0:
                run_start = b
            run += 1
            if run > best_len:
                best_start, best_len = run_start, run
        else:
            run = 0
    return best_start, best_len


def _cut_point(track, index, words, total_s):
    """Sample to cut at: the middle of the longest silent run around the break after word `index`."""
    t_lo = words[index]["t1"] - SLACK_S
    t_hi = (words[index + 1]["t0"] if index + 1 < len(words) else total_s) + SLACK_S
    b0 = max(0, int(t_lo / BLOCK_S))
    b1 = min(len(track.silent), int(np.ceil(t_hi / BLOCK_S)))
    start, length = _longest_run(track.silent[b0:b1])
    if length * BLOCK_S < MIN_SILENCE_S - 1e-9:
        who = f"the pause after word {index} ({words[index]['w']!r})"
        quietest = _db(track.ms[b0:b1].min()) if b1 > b0 else -120.0
        _, relaxed = _longest_run(track.ms[b0:b1] <= track.cap)
        _, under_line = _longest_run(track.ms[b0:b1] <= QUIET_ABSOLUTE_MS)
        if track.binds == "speech" and under_line * BLOCK_S >= MIN_SILENCE_S:
            _fail(f"{who} lands in a gap this track cannot call silence: its speech is quiet, so the limit is "
                  f"{QUIET_DB_BELOW_SPEECH} dB under the speech, {_db(track.limit):.0f} dBFS, and between {t_lo:.2f}s and "
                  f"{t_hi:.2f}s only {length * BLOCK_S * 1000:.0f} ms is under it (a pause needs "
                  f"{MIN_SILENCE_S * 1000:.0f} ms).",
                  "pause at a break with a real gap, or use a louder take of the voice.")
        if relaxed * BLOCK_S >= MIN_SILENCE_S:
            # Quiet next to the voice, but not quiet enough for this track's limit.
            head = (f"{who} lands in a gap that is quieter than the voice but louder than this track's quiet limit: "
                    f"between {t_lo:.2f}s and {t_hi:.2f}s, {relaxed * BLOCK_S * 1000:.0f} ms is quiet next to the voice, "
                    f"but under {MIN_SILENCE_S * 1000:.0f} ms of it is under the quiet limit of {_db(track.limit):.0f} "
                    f"dBFS (its quietest block is {quietest:.0f} dBFS).")
            if track.binds == "absolute":                     # the fixed line, whatever the floor: no padding to blame
                _fail(f"{head} That limit is the fixed {_db(QUIET_ABSOLUTE_MS):.0f} dBFS line, so the gap itself is "
                      f"too loud: a breath or a noise burst.", "pause at a quieter break.")
            # The floor set the limit, so two causes look alike.
            _fail(f"{head} Either the gap is simply louder than the room tone (a breath or a noise burst), or a "
                  f"stretch of padding sets the limit too low: the limit comes from the track's quietest "
                  f"stretch ({_db(track.floor_ms):.0f} dBFS at {track.floor_t:.1f}s).",
                  "if that stretch is padding or a dead patch rather than the room's tone, trim it off the voice "
                  "track (or fill it with the room tone) and rebuild; if the gap itself is a breath or a noise "
                  "burst, pause at a quieter break.")
        _fail(f"{who} would land in speech, not silence: the longest quiet stretch between {t_lo:.2f}s and "
              f"{t_hi:.2f}s is {length * BLOCK_S * 1000:.0f} ms (quietest point {quietest:.0f} dBFS, limit "
              f"{_db(track.limit):.0f} dBFS) and a pause needs {MIN_SILENCE_S * 1000:.0f} ms.",
              "pause at a break with a real gap, or re-record with a breath there.")
    return round((b0 + start + length / 2) * track.block)


def _room_tone(tone, length, n):
    """`length` samples of room tone: the sample tiled with crossfades, so repeats do not click."""
    step = len(tone) - n
    copies = max(1, -(-(length - n) // step))
    return _splice([tone] * copies, n)[:length]


def apply(wav, words, pauses, out, *, section=False):
    """Add `pauses` to the voice `wav`, write the result to `out`, return `words` shifted to match.

    `words` are [{"w", "t0", "t1"}] in seconds on `wav`'s own clock. Words after a pause move later by its length;
    the word before it, and every speech sample, are untouched. `section=True` is a picture laid over a host
    video's continuous voice, which must not be paced: it refuses any pause and passes the voice through.
    """
    wav, out = Path(wav), Path(out)
    if section and pauses:
        _fail(f"section mode got {len(pauses)} pause(s), but a section runs over the host video's continuous voice "
              f"and cannot add silence to it.", "remove the pauses from the section's plan, or build it as a full film.")
    shifted = [dict(w) for w in words]
    if not pauses:
        out.parent.mkdir(parents=True, exist_ok=True)
        if out.resolve() != wav.resolve():
            shutil.copyfile(wav, out)
        return shifted
    _check_pauses(words, pauses)

    data, sr = sf.read(wav, dtype="float32", always_2d=True)
    subtype = sf.info(wav).subtype
    fade = round(CROSSFADE_S * sr)
    track = _analyse(data, sr)

    cuts = []                                           # (cut sample, pause length in samples, after_word)
    for p in sorted(pauses, key=lambda p: p["after_word"]):
        cuts.append((_cut_point(track, p["after_word"], words, len(data) / sr),
                     round(p["dur"] * sr), p["after_word"]))
    for (c0, _, i0), (c1, _, i1) in zip(cuts, cuts[1:]):
        if c1 - c0 < 2 * fade:
            _fail(f"the pauses after words {i0} and {i1} land on the same stretch of silence.",
                  "keep only one of them, or give it the total length.")

    parts, prev = [], 0
    for c, n, _ in cuts:
        parts += [data[prev:c], _room_tone(track.tone, n + 2 * fade, fade)]   # +2 fades: the joins eat one fade each side
        prev = c
    parts.append(data[prev:])
    result = _splice(parts, fade)
    assert len(result) == len(data) + sum(n for _, n, _ in cuts)

    for c, n, i in cuts:
        for k in range(i + 1, len(shifted)):
            shifted[k]["t0"] = round(shifted[k]["t0"] + n / sr, 4)
            shifted[k]["t1"] = round(shifted[k]["t1"] + n / sr, 4)
    out.parent.mkdir(parents=True, exist_ok=True)
    sf.write(out, result, sr, subtype=subtype)
    return shifted
