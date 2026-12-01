"""Word clock: voice -> words.json, and the staleness stop.

Runs under system `python3 -I -m pytest tests/test_clock.py` (faster_whisper lives there, not in .venv).
The fast tests swap the model for a stand-in that reads the audio it is handed, so slicing and offsets are
really exercised; only the `slow` tests load Whisper.
"""
import hashlib
import json
import shutil
import subprocess

import numpy as np
import pytest
import soundfile as sf

import clock

SR = 16000


def _write(path, samples, sr=SR):
    sf.write(path, np.asarray(samples, dtype="float32"), sr, subtype="PCM_16")
    return path


def _burst_words(samples):
    """Stand-in for Whisper: every loud stretch in the audio it is handed becomes one word."""
    env = np.convolve(np.abs(samples), np.ones(320) / 320, mode="same") > 0.02
    edges = np.diff(np.concatenate([[0], env.astype(int), [0]]))
    starts, stops = np.flatnonzero(edges == 1), np.flatnonzero(edges == -1)
    return [{"w": f"burst{i}", "t0": a / SR, "t1": b / SR} for i, (a, b) in enumerate(zip(starts, stops))]


@pytest.fixture
def burst_wav(tmp_path):
    """110 s of silence with tone bursts at 3.0, 100.5, 101.9 (runs to 102.3) and 103.0 s."""
    x = np.zeros(110 * SR, dtype="float32")
    for t, d in [(3.0, 0.3), (100.5, 0.3), (101.9, 0.4), (103.0, 0.3)]:
        n = int(d * SR)
        x[int(t * SR):int(t * SR) + n] = 0.4 * np.sin(2 * np.pi * 440 * np.arange(n) / SR)
    return _write(tmp_path / "bursts.wav", x)


def _words(*triples):
    return [{"w": w, "t0": a, "t1": b} for w, a, b in triples]


def test_script_corrects_misheard_word(tmp_path, monkeypatch):
    wav = _write(tmp_path / "v.wav", np.zeros(SR))
    heard = _words(("cloud", 0.10, 0.40), ("code", 0.45, 0.80))
    monkeypatch.setattr(clock, "_whisper_words", lambda samples: [dict(w) for w in heard])
    out = clock.transcribe(wav, script="Claude Code")
    assert out == _words(("Claude", 0.10, 0.40), ("Code", 0.45, 0.80))


def test_correct_ignores_case_and_punctuation_and_keeps_script_spelling():
    heard = _words(("claude", 0.0, 0.3), ("code", 0.3, 0.6), ("writes", 0.7, 1.0), ("the", 1.0, 1.1), ("script", 1.1, 1.5))
    out = clock.correct(heard, "Claude Code, writes the script.")
    assert [w["w"] for w in out] == ["Claude", "Code,", "writes", "the", "script."]
    assert [(w["t0"], w["t1"]) for w in out] == [(w["t0"], w["t1"]) for w in heard]


def test_correct_keeps_whispers_extra_word_and_invents_no_timing_for_a_missing_one():
    extra = clock.correct(_words(("claude", 0.0, 0.3), ("uh", 0.3, 0.4), ("code", 0.5, 0.8)), "Claude Code")
    assert [(w["w"], w["t0"], w["t1"]) for w in extra] == [("Claude", 0.0, 0.3), ("uh", 0.3, 0.4), ("Code", 0.5, 0.8)]
    missing = clock.correct(_words(("claude", 0.0, 0.3), ("code", 0.4, 0.8)), "Claude Code writes")
    assert [w["w"] for w in missing] == ["Claude", "Code"]


def test_correct_keeps_whispers_words_when_a_mismatch_changes_the_word_count():
    heard = _words(("you", 0.0, 0.2), ("tube", 0.2, 0.5), ("rocks", 0.6, 1.0))
    out = clock.correct(heard, "YouTube rocks")
    assert out == _words(("you", 0.0, 0.2), ("tube", 0.2, 0.5), ("rocks", 0.6, 1.0))


def test_excerpt_times_are_relative(burst_wav, monkeypatch):
    monkeypatch.setattr(clock, "_whisper_words", _burst_words)
    words = clock.transcribe(burst_wav, start=100)
    assert words[0]["t0"] < 1
    assert words[0]["t0"] == pytest.approx(0.5, abs=0.03)
    assert [round(w["t0"], 1) for w in words] == [0.5, 1.9, 3.0]   # the 3.0 s burst of the whole track is not here


def test_excerpt_keeps_only_words_in_window(burst_wav, monkeypatch):
    seen = []

    def fake(samples):
        seen.append(len(samples))
        return _burst_words(samples)

    monkeypatch.setattr(clock, "_whisper_words", fake)
    words = clock.transcribe(burst_wav, start=100, end=102)
    assert seen == [2 * SR]                           # Whisper is handed the window only
    assert len(words) == 2                            # the 103.0 s burst is outside it
    assert words[1]["t1"] <= 2.0                      # the burst that runs past 102 s stops at the window edge


def test_words_past_the_window_edge_are_dropped_or_clamped(tmp_path, monkeypatch):
    wav = _write(tmp_path / "v.wav", np.zeros(SR))
    monkeypatch.setattr(clock, "_whisper_words", lambda s: _words(("a", 0.5, 1.2), ("late", 1.4, 1.6)))
    assert clock.transcribe(wav) == _words(("a", 0.5, 1.0))


def test_empty_window_stops_with_cause_and_fix(tmp_path):
    wav = _write(tmp_path / "v.wav", np.zeros(SR))
    with pytest.raises(SystemExit) as e:
        clock.transcribe(wav, start=5, end=6)
    assert "window" in str(e.value) and "start" in str(e.value)


def test_stale_clock_stops_build(tmp_path):
    ep = tmp_path / "ep"
    wav = _write(tmp_path / "voice.wav", 0.1 * np.sin(np.arange(SR) / 7.0))
    words = _words(("hello", 0.1, 0.4))
    clock.write(ep, words, clock.hash_wav(wav))

    stored = json.loads((ep / "build" / "words.json").read_text())
    assert set(stored) == {"hash", "words"}
    assert stored["words"] == words
    assert stored["hash"] == hashlib.sha256(wav.read_bytes()).hexdigest()
    clock.require_fresh(ep, wav)                                   # same wav: fine

    _write(wav, 0.1 * np.sin(np.arange(SR) / 5.0))                 # the voice track is re-recorded
    with pytest.raises(SystemExit) as e:
        clock.require_fresh(ep, wav)
    assert "timeline" in str(e.value)


def test_changing_the_excerpt_window_counts_as_stale(tmp_path):
    ep = tmp_path / "ep"
    wav = _write(tmp_path / "voice.wav", np.zeros(4 * SR))
    clock.write(ep, _words(("hi", 0.1, 0.3)), clock.hash_wav(wav), start=1.0, end=3.0)
    clock.require_fresh(ep, wav, start=1.0, end=3.0)
    for start, end in [(0, None), (1.0, 3.5), (1.5, 3.0)]:
        with pytest.raises(SystemExit) as e:
            clock.require_fresh(ep, wav, start=start, end=end)
        assert "timeline" in str(e.value)


def test_missing_clock_stops_build(tmp_path):
    wav = _write(tmp_path / "voice.wav", np.zeros(SR))
    with pytest.raises(SystemExit) as e:
        clock.require_fresh(tmp_path / "ep", wav)
    assert "timeline" in str(e.value)


# ---- real Whisper (slow) ----------------------------------------------------------------------------------------

FIRST = "The quick brown fox jumps over the lazy dog."
SECOND = "Pack my box with five dozen liquor jugs."


def _say(text, path):
    subprocess.run(["say", "-o", str(path), "--data-format=LEI16@22050", text], check=True)
    data, sr = sf.read(path, dtype="float32")
    return data, sr


@pytest.fixture(scope="module")
def spoken(tmp_path_factory):
    """Two sentences read by macOS `say`, 1.5 s of silence between them. Returns (wav, second_sentence_start)."""
    if shutil.which("say") is None:
        pytest.skip("macOS `say` is needed to synthesise the fixture")
    tmp = tmp_path_factory.mktemp("spoken")
    a, sr = _say(FIRST, tmp / "a.wav")
    b, _ = _say(SECOND, tmp / "b.wav")
    gap = np.zeros(int(1.5 * sr), dtype="float32")
    wav = _write(tmp / "voice.wav", np.concatenate([a, gap, b]), sr)
    return wav, (len(a) + len(gap)) / sr


def _subsequence(expected, got):
    it = iter(got)
    return sum(1 for e in expected if any(g == e for g in it))


@pytest.mark.slow
def test_real_wav_transcribes(spoken):
    wav, _ = spoken
    words = clock.transcribe(wav)
    heard = [clock.norm(w["w"]) for w in words]
    expected = [clock.norm(w) for w in (FIRST + " " + SECOND).split()]
    assert _subsequence(expected, heard) >= 3                       # 3+ expected words, in order
    assert all(w["t0"] < w["t1"] for w in words)
    assert all(a["t0"] <= b["t0"] for a, b in zip(words, words[1:]))
    assert all(type(w["t0"]) is float and type(w["t1"]) is float for w in words)   # not numpy scalars


@pytest.mark.slow
def test_real_wav_excerpt_is_relative_and_script_corrected(spoken):
    wav, second_at = spoken
    words = clock.transcribe(wav, start=second_at - 0.3, script=SECOND)
    assert words[0]["t0"] < 1.0                                     # relative to the excerpt, not the file
    assert [w["w"] for w in words][:3] == ["Pack", "my", "box"]     # script spelling, no first-sentence words
