"""Pacing: added pauses go only in real silence, at breaks, joined with 8 ms crossfades.

Runs under system `python3 -I -m pytest tests/test_pace.py`. The fast tests use a synthetic voice (tone "words"
over a constant mains hum, so the gaps are quiet but not digital zero and a bad join would show as a jump).
"""
import shutil
import subprocess

import numpy as np
import pytest
import soundfile as sf

import pace

SR = 48000
HUM_HZ, HUM_AMP = 57, 0.004          # 57 Hz does not divide the tone lengths, so spliced hum joins out of phase


def voice(*spec):
    """spec items: ("word", text, seconds) or ("gap", seconds). Returns (samples, words) at 48 kHz mono."""
    n_total = round(sum(item[-1] for item in spec) * SR)
    x = HUM_AMP * np.sin(2 * np.pi * HUM_HZ * np.arange(n_total) / SR)
    words, pos = [], 0
    for item in spec:
        n = round(item[-1] * SR)
        if item[0] == "word":
            x[pos:pos + n] += 0.3 * np.sin(2 * np.pi * (200 + 40 * len(words)) * np.arange(n) / SR)
            words.append({"w": item[1], "t0": pos / SR, "t1": (pos + n) / SR})
        pos += n
    return x.astype("float32"), words


def scene():
    """Hello, | there | friend. | Again, with a 0.4 s gap after each word and 0.5 s before the last."""
    return voice(("word", "Hello,", 0.4), ("gap", 0.4), ("word", "there", 0.4), ("gap", 0.4),
                 ("word", "friend.", 0.4), ("gap", 0.5), ("word", "Again", 0.4))


def write(tmp_path, samples, name="voice.wav"):
    path = tmp_path / name
    sf.write(path, samples, SR, subtype="PCM_16")
    return path


def read(path):
    data, sr = sf.read(path, dtype="float32")
    assert sr == SR
    return data


def first_loud(x, after=0):
    return after + int(np.flatnonzero(np.abs(x[after:]) > 0.1)[0])


def test_pause_shifts_later_words_only(tmp_path):
    x, words = scene()
    before = [dict(w) for w in words]
    wav = write(tmp_path, x)
    out = tmp_path / "paced.wav"

    shifted = pace.apply(wav, words, [{"after_word": 0, "dur": 0.5}], out)

    assert words == before                                              # the caller's list is not touched
    assert shifted[0] == words[0]                                       # the word before the pause: unchanged
    for old, new in zip(words[1:], shifted[1:]):
        assert new["w"] == old["w"]
        assert new["t0"] == pytest.approx(old["t0"] + 0.5)
        assert new["t1"] == pytest.approx(old["t1"] + 0.5)

    y = read(out)
    assert len(y) == len(read(wav)) + round(0.5 * SR)
    assert np.array_equal(y[:19200], read(wav)[:19200])                 # "Hello," is bit-exact
    assert np.array_equal(y[-19200:], read(wav)[-19200:])               # so is the last word
    # the audio agrees with the shifted clock: "there" starts 0.5 s later, sample for sample
    assert first_loud(y, 19200) - first_loud(read(wav), 19200) == round(0.5 * SR)


def test_two_pauses_shift_cumulatively(tmp_path):
    x, words = scene()
    wav = write(tmp_path, x)
    shifted = pace.apply(wav, words, [{"after_word": 2, "dur": 0.2}, {"after_word": 0, "dur": 0.3}], tmp_path / "p.wav")
    deltas = [new["t0"] - old["t0"] for old, new in zip(words, shifted)]
    assert deltas == pytest.approx([0, 0.3, 0.3, 0.5])
    assert len(read(tmp_path / "p.wav")) == len(x) + round(0.5 * SR)


def test_pause_only_in_silence(tmp_path):
    # Whisper says "Hello," ends at 0.5 s, but the tone runs straight through: the break is inside a word.
    x, _ = voice(("word", "x", 1.0))
    words = [{"w": "Hello,", "t0": 0.0, "t1": 0.5}, {"w": "there", "t0": 0.5, "t1": 1.0}]
    with pytest.raises(SystemExit) as e:
        pace.apply(write(tmp_path, x), words, [{"after_word": 0, "dur": 0.3}], tmp_path / "p.wav")
    assert "silence" in str(e.value) and "breath" in str(e.value)      # genuinely no gap: that one is the recording's
    assert not (tmp_path / "p.wav").exists()


def test_pause_only_at_breaks(tmp_path):
    x, words = scene()
    wav = write(tmp_path, x)
    for ok in (0, 2):                                                   # "Hello," and "friend." end a clause / sentence
        pace.apply(wav, words, [{"after_word": ok, "dur": 0.2}], tmp_path / f"ok{ok}.wav")
    with pytest.raises(SystemExit) as e:                                # "there" has real silence after it, but no break
        pace.apply(wav, words, [{"after_word": 1, "dur": 0.2}], tmp_path / "bad.wav")
    assert "break" in str(e.value)


def test_crossfade_is_8ms_no_click(tmp_path):
    assert pace.CROSSFADE_S == 0.008
    x, words = scene()
    wav = write(tmp_path, x)
    pace.apply(wav, words, [{"after_word": 0, "dur": 0.5}], tmp_path / "p.wav")
    y = read(tmp_path / "p.wav")

    natural = np.abs(np.diff(x[19200:38400])).max()                     # steepest step of the untouched hum
    gap = y[19200:19200 + round(0.9 * SR)]                              # the whole gap, now 0.5 s longer
    # measured: 2.05x natural with the 8 ms fade, 117x with a bare paste, 5.1x with a 1 ms fade
    assert np.abs(np.diff(gap)).max() < 3 * natural


def test_crossfade_join_fades_over_exactly_the_overlap():
    a, b = np.full((2000, 1), 0.2), np.zeros((2000, 1))
    n = round(pace.CROSSFADE_S * SR)
    assert n == 384
    joined = pace.crossfade_join(a, b, n)
    assert len(joined) == 4000 - n
    moving = np.flatnonzero((joined[:, 0] < 0.2 - 1e-9) & (joined[:, 0] > 1e-9))
    assert len(moving) == n and moving[0] == 2000 - n               # the ramp is the overlap and nothing else
    assert np.abs(np.diff(joined[:, 0])).max() < 0.2 / 100          # no step bigger than 1/100 of the jump


def test_pause_refused_on_section(tmp_path):
    x, words = scene()
    wav = write(tmp_path, x)
    with pytest.raises(SystemExit) as e:
        pace.apply(wav, words, [{"after_word": 0, "dur": 0.5}], tmp_path / "p.wav", section=True)
    assert "continuous" in str(e.value)
    assert not (tmp_path / "p.wav").exists()


def test_section_without_pauses_passes_the_voice_through(tmp_path):
    x, words = scene()
    wav = write(tmp_path, x)
    out = pace.apply(wav, words, [], tmp_path / "p.wav", section=True)
    assert out == words
    assert np.array_equal(read(tmp_path / "p.wav"), read(wav))


@pytest.mark.parametrize("pauses, needle", [
    ([{"after_word": 9, "dur": 0.2}], "after_word"),
    ([{"after_word": -1, "dur": 0.2}], "after_word"),
    ([{"after_word": 0, "dur": 0}], "dur"),
    ([{"after_word": 0, "dur": 0.2}, {"after_word": 0, "dur": 0.1}], "two pauses"),
])
def test_bad_pause_entries_stop_with_cause_and_fix(tmp_path, pauses, needle):
    x, words = scene()
    with pytest.raises(SystemExit) as e:
        pace.apply(write(tmp_path, x), words, pauses, tmp_path / "p.wav")
    assert needle in str(e.value)


# ---- digital silence on the track is not room tone ---------------------------------------------------------------

NOISE = 0.0018                      # about -55 dBFS of room noise in the gaps


def noisy_voice(head=0.0, tail=0.0, island=0.0, noise=NOISE, lull=None, patch=None, gap_amp=None, island_amp=1e-4, word_amp=0.3):
    """12 tone words (0.3 s) with 0.35 s gaps of room noise, "w2," "w5," ... ending a clause.

    `head` / `tail` seconds of exact digital zero are put before / after; `island` seconds of live but very quiet
    noise (`island_amp`, -80 dBFS by default, above the dead line) after the tail. `word_amp` is the speech amplitude. Inside the gaps, `lull=(gap, at, dur)` is a live lull
    20 dB under the room noise, `patch=(gap, at, dur)` a stretch of exact zero, and `gap_amp={gap: amplitude}`
    a gap of different loudness. Word times include the head.
    """
    rng = np.random.default_rng(7)
    n_word, n_gap = round(0.3 * SR), round(0.35 * SR)
    body = noise * rng.standard_normal(12 * (n_word + n_gap))

    def gap_span(gap, at=0.0, dur=None):
        a = gap * (n_word + n_gap) + n_word + round(at * SR)
        return a, a + (n_gap if dur is None else round(dur * SR))

    for gap, amp in (gap_amp or {}).items():
        a, b = gap_span(gap)
        body[a:b] = amp * rng.standard_normal(b - a)
    if lull:
        a, b = gap_span(*lull)
        body[a:b] = 0.1 * noise * rng.standard_normal(b - a)
    if patch:
        a, b = gap_span(*patch)
        body[a:b] = 0.0
    words = []
    for i in range(12):
        a = i * (n_word + n_gap)
        body[a:a + n_word] += word_amp * np.sin(2 * np.pi * (200 + 40 * i) * np.arange(n_word) / SR)
        t0 = head + a / SR
        words.append({"w": f"w{i}," if i % 3 == 2 else f"w{i}", "t0": t0, "t1": t0 + 0.3})
    x = np.concatenate([np.zeros(round(head * SR)), body, np.zeros(round(tail * SR)),
                        island_amp * rng.standard_normal(round(island * SR))])
    return x.astype("float32"), words


def longest_zero_run(a):
    """Samples in the longest run of exact digital zero."""
    best = run = 0
    for v in a:
        run = run + 1 if v == 0 else 0
        best = max(best, run)
    return best


def assert_room_noise(inserted):
    """Live room tone: no dead stretch (a quiet lull quantises to a few lone zeros, never a 5 ms run) and the
    level of the room."""
    assert longest_zero_run(inserted) < round(0.005 * SR)
    assert inserted.std() == pytest.approx(NOISE, rel=0.5)


def gap_after(words, i):
    return round((words[i]["t1"] + words[i + 1]["t0"]) / 2 * SR)


@pytest.mark.parametrize("head, tail", [(0, 0), (0, 1.0), (0.5, 0)], ids=["plain", "zero tail", "zero head"])
def test_digital_zero_padding_does_not_make_real_gaps_refuse(tmp_path, head, tail):
    x, words = noisy_voice(head, tail)
    out = tmp_path / "p.wav"
    shifted = pace.apply(write(tmp_path, x), words, [{"after_word": 2, "dur": 0.5}], out)

    y = read(out)
    assert len(y) == len(x) + round(0.5 * SR)
    assert shifted[3]["t0"] == pytest.approx(words[3]["t0"] + 0.5)
    mid, fade = gap_after(words, 2), round(pace.CROSSFADE_S * SR)
    inserted = y[mid + 2 * fade:mid + round(0.5 * SR) - 2 * fade]
    assert np.count_nonzero(inserted) > 0.99 * len(inserted)        # room tone from the noisy gaps, not dead zero
    assert inserted.std() == pytest.approx(NOISE, rel=0.5)


@pytest.mark.parametrize("head, tail", [(0, 1.0), (0.5, 0)], ids=["zero tail", "zero head"])
def test_a_narrow_lull_in_the_noise_does_not_send_the_floor_to_digital_zero(tmp_path, head, tail):
    """The quietest live 50 ms is a 60 ms lull, too short to be room tone by itself. The next-quietest stretch
    (the gap around it) must be used, not the zero padding."""
    x, words = noisy_voice(head, tail, lull=(7, 0.15, 0.06))
    out = tmp_path / "p.wav"
    pace.apply(write(tmp_path, x), words, [{"after_word": 2, "dur": 0.5}], out)

    y = read(out)
    mid, fade = gap_after(words, 2), round(pace.CROSSFADE_S * SR)
    inserted = y[mid + 2 * fade:mid + round(0.5 * SR) - 2 * fade]
    assert_room_noise(inserted)


def test_a_dead_patch_inside_a_gap_is_not_sampled_as_room_tone(tmp_path):
    """The cut lands inside a 100 ms stretch of exact zero in the gap after w5, and a narrow lull elsewhere used to
    send the floor to that zero. The pause must be room tone from the live gaps, not more zero."""
    x, words = noisy_voice(patch=(5, 0.125, 0.1), lull=(8, 0.15, 0.06))
    out = tmp_path / "p.wav"
    pace.apply(write(tmp_path, x), words, [{"after_word": 5, "dur": 0.5}], out)

    y = read(out)
    mid, fade = gap_after(words, 5), round(pace.CROSSFADE_S * SR)
    assert len(y) == len(x) + round(0.5 * SR)
    inserted = y[mid + 2 * fade:mid + round(0.5 * SR) - 2 * fade]
    assert_room_noise(inserted)


def test_a_track_whose_gaps_are_all_digital_zero_still_takes_a_pause_of_zero(tmp_path):
    x, words = noisy_voice(noise=0.0)
    out = tmp_path / "p.wav"
    pace.apply(write(tmp_path, x), words, [{"after_word": 2, "dur": 0.5}], out)
    y = read(out)
    mid, fade = gap_after(words, 2), round(pace.CROSSFADE_S * SR)
    assert len(y) == len(x) + round(0.5 * SR)
    assert not np.any(y[mid + 2 * fade:mid + round(0.5 * SR) - 2 * fade])   # the gaps are zero, so the pause is


def refusal(tmp_path, x, words):
    with pytest.raises(SystemExit) as e:
        pace.apply(write(tmp_path, x), words, [{"after_word": 2, "dur": 0.5}], tmp_path / "p.wav")
    return str(e.value)


def test_padding_is_named_only_when_the_floor_sets_the_limit(tmp_path):
    """A live -54 dBFS stretch sets the limit at -48 dBFS, above the -50 line, and the -45 dBFS gaps miss it. Here
    trimming that stretch would raise the limit, so the refusal says so, and it does not tell anyone to re-record."""
    x, words = noisy_voice(island=1.0, noise=0.0056, island_amp=0.002)
    msg = refusal(tmp_path, x, words)
    assert "quiet limit" in msg and "quietest stretch" in msg and "padding" in msg and "Fix:" in msg
    assert "re-record" not in msg


def test_a_refusal_at_the_absolute_line_does_not_blame_padding(tmp_path):
    """A -42 dBFS breath in a gap over a -66 dBFS room: the -50 dBFS line sets the limit, however quiet the floor,
    so trimming quiet padding changes nothing. The refusal names the line and sends the reader to a quieter break."""
    x, words = noisy_voice(noise=0.0005, gap_amp={2: 0.008})
    msg = refusal(tmp_path, x, words)
    assert "quieter than the voice" in msg and "louder than this track's quiet limit" in msg and "-50 dBFS" in msg
    assert "quieter break" in msg and "Fix:" in msg
    assert "padding" not in msg and "trim" not in msg and "re-record" not in msg


def test_a_refusal_at_the_speech_cap_does_not_blame_padding(tmp_path):
    """On a quiet track the limit is 25 dB under the speech, below the -50 line. The refusal names that cause."""
    x, words = noisy_voice(noise=0.0003, gap_amp={2: 0.0018}, word_amp=0.02)
    msg = refusal(tmp_path, x, words)
    assert "under the speech" in msg and "Fix:" in msg
    assert "padding" not in msg and "trim" not in msg


def test_the_absolute_line_sits_at_50_dbfs(tmp_path):
    """Over a -66 dBFS room, a -51 dBFS gap takes a pause and a -49 dBFS gap does not."""
    amp = lambda db: 10 ** (db / 20)
    x, words = noisy_voice(noise=0.0005, gap_amp={2: amp(-51)})
    shifted = pace.apply(write(tmp_path, x), words, [{"after_word": 2, "dur": 0.5}], tmp_path / "p.wav")
    assert shifted[3]["t0"] == pytest.approx(words[3]["t0"] + 0.5, abs=1e-3)
    x, words = noisy_voice(noise=0.0005, gap_amp={2: amp(-49)})
    assert "-50 dBFS" in refusal(tmp_path, x, words)


def test_the_speech_cap_holds_below_the_absolute_line_on_a_quiet_track(tmp_path):
    """Speech at about -37 dBFS caps silence at about -62: a -55 dBFS gap is under the -50 line but is soft speech
    level here, so it is refused, while a -70 dBFS gap on the same track takes the pause."""
    x, words = noisy_voice(noise=0.0003, gap_amp={2: 0.0018}, word_amp=0.02)
    refusal(tmp_path, x, words)
    x, words = noisy_voice(noise=0.0003, word_amp=0.02)
    shifted = pace.apply(write(tmp_path, x), words, [{"after_word": 2, "dur": 0.5}], tmp_path / "p.wav")
    assert shifted[3]["t0"] == pytest.approx(words[3]["t0"] + 0.5, abs=1e-3)


# ---- real voice (slow) -------------------------------------------------------------------------------------------

@pytest.mark.slow
def test_real_voice_pause_lands_in_silence(tmp_path):
    """Whisper's word edges are fuzzy; the pause must still land in the real gap after the first sentence."""
    import clock
    if shutil.which("say") is None:
        pytest.skip("macOS `say` is needed to synthesise the fixture")
    parts = []
    for i, text in enumerate(["The quick brown fox jumps over the lazy dog.", "Pack my box with five dozen liquor jugs."]):
        subprocess.run(["say", "-o", str(tmp_path / f"{i}.wav"), "--data-format=LEI16@22050", text], check=True)
        parts.append(sf.read(tmp_path / f"{i}.wav", dtype="float32")[0])
    gap = np.zeros(int(1.5 * 22050), dtype="float32")
    wav = tmp_path / "voice.wav"
    sf.write(wav, np.concatenate([parts[0], gap, parts[1]]), 22050, subtype="PCM_16")

    words = clock.transcribe(wav)
    stop = next(i for i, w in enumerate(words) if w["w"].endswith("."))
    out = tmp_path / "paced.wav"
    shifted = pace.apply(wav, words, [{"after_word": stop, "dur": 0.6}], out)

    assert sf.info(out).duration == pytest.approx(sf.info(wav).duration + 0.6, abs=1 / 22050)
    assert shifted[stop + 1]["t0"] == pytest.approx(words[stop + 1]["t0"] + 0.6)
    y, _ = sf.read(out, dtype="float32")
    n_first = len(parts[0])
    assert np.array_equal(y[:n_first - 10], parts[0][:n_first - 10])   # the first sentence is untouched
