"""Sound tests: the voice and the ducked bed (the drawing is silent). The instruments are numbers read back off real wav
files: RMS in dBFS and ebur128 loudness from ffmpeg. The master is the house script, run unchanged."""
import hashlib
import json
import re
import subprocess

import numpy as np
import pytest
import soundfile as sf
from scipy.signal import butter, sosfilt

import mix
from conftest import ENGINE

SR = 48000
MASTER = ENGINE.parent / "satire" / "master.sh"
SKIN = json.loads((ENGINE / "skins" / "chalkboard.json").read_text())


def db(x):
    return 20 * np.log10(np.sqrt(np.mean(np.square(x, dtype=np.float64))))


def span(x, t0, t1):
    return x[int(round(t0 * SR)):int(round(t1 * SR))]


def job(id, pts_len, windows, kind="line", fill_role=None):
    return {
        "kind": kind, "id": id, "t0": windows[0][0] if windows else 0, "t1": windows[-1][1] if windows else 0,
        "pts_len": pts_len, "fill_role": fill_role,
        "hop_time": 0.0, "hop_wanted": 0.0,
    }


# ---------------------------------------------------------------- made-up sound

def speech(windows, dur, seed=1):
    """A speech-like track: one Hann-shaped burst of 150-4000 Hz noise per (t0, t1)."""
    rng = np.random.default_rng(seed)
    sos = butter(2, [150, 4000], "band", fs=SR, output="sos")
    x = np.zeros(int(round(dur * SR)))
    for t0, t1 in windows:
        i0, i1 = int(t0 * SR), int(t1 * SR)
        x[i0:i1] += sosfilt(sos, rng.standard_normal(i1 - i0)) * np.hanning(i1 - i0)
    return x


def write_voice(path, windows, dur, lufs=-20.0):
    """Writes the track at exactly `lufs` by ebur128 and returns the loudness measured back off the file."""
    x = speech(windows, dur)
    sf.write(path, x.astype("float32"), SR)
    x *= 10 ** ((lufs - mix.lufs(path)) / 20)
    sf.write(path, x.astype("float32"), SR)
    return mix.lufs(path)


def write_bed(path, seconds, rate=32000, seed=5):
    """A steady low-passed noise bed at a sample rate that is not the film's (MusicGen writes 32 kHz)."""
    rng = np.random.default_rng(seed)
    sos = butter(2, 2000, "low", fs=rate, output="sos")
    path.parent.mkdir(parents=True, exist_ok=True)
    sf.write(path, (0.1 * sosfilt(sos, rng.standard_normal(int(seconds * rate)))).astype("float32"), rate)


def phrase(t0, t1, step=0.4):
    """Contiguous words with short gaps, t0 to t1: [(a, b)]."""
    out, t = [], t0
    while t + step <= t1 + 1e-9:
        out.append((round(t, 3), round(t + step - 0.1, 3)))
        t += step
    return out


def episode(root, name, *, dur, voice_windows, clock_windows=None, jobs=None, bed_seconds=None, skin=None, voice_lufs=-20.0):
    """An episode folder with what mix.full reads: build/jobs.json, build/words.json, vo/vo.wav, an optional bed."""
    ep = root / name
    (ep / "build").mkdir(parents=True)
    (ep / "vo").mkdir()
    film = {"jobs": jobs or [], "cams": [], "dur": dur, "frame": {"w": 1920, "h": 1080}, "mode": "full", "skin": {**SKIN, **(skin or {})}}
    (ep / "build" / "jobs.json").write_text(json.dumps(film))
    clock = voice_windows if clock_windows is None else clock_windows
    (ep / "build" / "words.json").write_text(json.dumps({"words": [{"w": "word", "t0": a, "t1": b} for a, b in clock]}))
    write_voice(ep / "vo" / "vo.wav", voice_windows, dur, voice_lufs)
    if bed_seconds:
        write_bed(ep / "film" / "assets" / "music" / "bed.wav", bed_seconds)
    return ep


def idx(t):
    return int(round(t * SR))


def read_stereo(path):
    x, rate = sf.read(path, dtype="float64", always_2d=True)
    assert rate == SR
    return x


# ---------------------------------------------------------------- the ducking curve

def test_ducking_has_a_fast_attack_and_a_slow_release():
    g = mix.duck_db([{"w": "x", "t0": 2.0, "t1": 3.0}], 8.0)            # the control signal, in dB, at mix.DUCK_RATE
    assert len(g) == 8 * mix.DUCK_RATE + 1
    at = lambda t: g[int(round(t * mix.DUCK_RATE))]
    opens, closes = 2.0 - mix.DUCK_PRE_S, 3.0 + mix.DUCK_POST_S
    assert at(0.5) == pytest.approx(0.0, abs=0.01)
    assert 1.01 * mix.DUCK_DB < at(opens + 0.2) <= 0.9 * mix.DUCK_DB      # attack: nearly all the way down within 0.2 s of opening
    assert at(2.5) == pytest.approx(mix.DUCK_DB, abs=0.2)
    assert 0.95 * mix.DUCK_DB < at(closes + 0.2) < 0.5 * mix.DUCK_DB      # release: 0.2 s after closing, still over half down
    assert abs(at(closes + 2.0)) < 0.1 * abs(mix.DUCK_DB)                 # and back up within about 2 s


def test_word_gaps_inside_a_phrase_do_not_let_the_bed_pump():
    words = [{"w": "w", "t0": t, "t1": t + 0.3} for t in np.arange(1.0, 6.0, 0.45)]   # 150 ms between words
    g = mix.duck_db(words, 8.0)
    steady = g[2000:5500]
    assert steady.max() - steady.min() < 0.5


# ---------------------------------------------------------------- the full mix

def run_full(root, name, **kw):
    ep = episode(root, name, **kw)
    mix.full(ep)
    return ep, read_stereo(ep / "out" / "mix.wav")


def test_full_without_a_bed_is_exactly_the_voice(tmp_path):
    """The drawing has no sound, so a film with no bed is its voice."""
    jobs = [job("a", 5200, [(3.0, 5.0)])]
    ep, out = run_full(tmp_path, "nobed", dur=9.0, voice_windows=phrase(0.5, 8.0), jobs=jobs)
    voice = sf.read(ep / "vo" / "vo.wav", dtype="float32")[0]
    expected = np.zeros(9 * SR)
    expected[: len(voice)] += voice
    assert out.shape == (9 * SR, 2)
    assert np.allclose(out[:, 0], out[:, 1])
    assert np.abs(out[:, 0] - expected).max() < 1e-6


def test_full_mix_ducks_music_under_voice(tmp_path):
    speech_a, speech_b = phrase(2.0, 8.0), phrase(16.0, 22.0)
    kw = dict(dur=24.0, voice_windows=speech_a + speech_b)
    _, with_bed = run_full(tmp_path, "bed", bed_seconds=30, **kw)
    _, without = run_full(tmp_path, "nobed", **kw)
    music = (with_bed - without)[:, 0]

    under_voice, in_the_gap = db(span(music, 4.0, 7.0)), db(span(music, 11.0, 14.0))
    assert in_the_gap - under_voice == pytest.approx(-mix.DUCK_DB, abs=0.7)
    assert under_voice < in_the_gap - 8.0
    assert db(span(music, 18.0, 21.0)) == pytest.approx(under_voice, abs=0.7)        # the second passage ducks the same way


@pytest.mark.parametrize("music_db", [-24.0, -30.0])
def test_music_level_comes_from_the_skin(tmp_path, music_db):
    kw = dict(dur=16.0, voice_windows=phrase(1.0, 3.0), skin={"music_db": music_db})
    _, with_bed = run_full(tmp_path, "bed", bed_seconds=20, **kw)
    _, without = run_full(tmp_path, "nobed", **kw)
    gap = tmp_path / "gap.wav"
    sf.write(gap, span((with_bed - without)[:, 0], 8.0, 14.0), SR)
    assert mix.lufs(gap) == pytest.approx(music_db, abs=0.7)


def test_the_bed_fades_in_and_out(tmp_path):
    kw = dict(dur=16.0, voice_windows=phrase(6.0, 8.0))
    _, with_bed = run_full(tmp_path, "bed", bed_seconds=20, **kw)
    _, without = run_full(tmp_path, "nobed", **kw)
    music = (with_bed - without)[:, 0]
    steady = db(span(music, 2.0, 4.0))
    assert db(span(music, 0.0, 0.1)) < steady - 12            # fade-in is 0.4 s: the first 0.1 s averages 1/8 of the level
    assert db(span(music, 15.8, 16.0)) < steady - 8           # fade-out is 0.7 s: the last 0.2 s is under 0.29 of the level
    assert abs(music[-1]) < 1e-4 and abs(db(span(music, 11.0, 14.0)) - steady) < 0.7


def test_the_voice_is_fitted_to_the_films_length(tmp_path):
    jobs = [job("a", 5200, [(1.0, 2.0)])]
    short, out_short = run_full(tmp_path, "short", dur=6.0, voice_windows=phrase(0.5, 3.0), jobs=jobs)
    long, out_long = run_full(tmp_path, "long", dur=6.0, voice_windows=phrase(0.5, 3.0), jobs=jobs)
    sf.write(short / "vo" / "vo.wav", sf.read(short / "vo" / "vo.wav", dtype="float32")[0][: 4 * SR], SR)     # 4 s of a 6 s film
    sf.write(long / "vo" / "vo.wav", np.concatenate([sf.read(long / "vo" / "vo.wav", dtype="float32")[0], np.full(SR // 2, 0.01, "float32")]), SR)  # 6.5 s
    mix.full(short)
    mix.full(long)
    assert sf.info(short / "out" / "mix.wav").frames == 6 * SR and not read_stereo(short / "out" / "mix.wav")[5 * SR:].any()
    assert sf.info(long / "out" / "mix.wav").frames == 6 * SR


def test_a_voice_much_longer_than_the_film_names_a_stale_jobs_file(tmp_path):
    ep = episode(tmp_path, "stale", dur=6.0, voice_windows=phrase(0.5, 3.0), jobs=[job("a", 5200, [(1.0, 2.0)])])
    vo = ep / "vo" / "vo.wav"
    sf.write(vo, np.concatenate([sf.read(vo, dtype="float32")[0], np.full(int(1.2 * SR), 0.01, "float32")]), SR)      # 1.2 s past the end
    with pytest.raises(SystemExit) as e:
        mix.full(ep)
    msg = str(e.value)
    assert "jobs.json" in msg and "stale" in msg and "7.2" in msg and "6.0" in msg and "Fix:" in msg
    assert "`film`" in msg and "voice.end" in msg and "S.hold" in msg, "stale jobs is one cause; a long tail on the voice is the other"
    assert not (ep / "out" / "mix.wav").exists()
    sf.write(vo, np.concatenate([sf.read(vo, dtype="float32")[0][: 6 * SR], np.full(int(0.9 * SR), 0.01, "float32")]), SR)   # 0.9 s past: trimmed
    mix.full(ep)
    assert sf.info(ep / "out" / "mix.wav").frames == 6 * SR


def test_ducking_is_keyed_to_the_word_clock_not_to_the_audio(tmp_path):
    # the recording has speech at 1-3 s; the clock says the words are at 6-8 s. The bed must follow the clock.
    kw = dict(dur=12.0, voice_windows=phrase(1.0, 3.0), clock_windows=phrase(6.0, 8.0))
    _, with_bed = run_full(tmp_path, "bed", bed_seconds=15, **kw)
    _, without = run_full(tmp_path, "nobed", **kw)
    music = (with_bed - without)[:, 0]
    assert db(span(music, 6.6, 7.4)) < db(span(music, 1.6, 2.4)) + mix.DUCK_DB + 1.0


def test_a_bed_shorter_than_the_film_loops_to_the_end(tmp_path):
    kw = dict(dur=12.0, voice_windows=phrase(0.5, 1.5))
    _, with_bed = run_full(tmp_path, "bed", bed_seconds=4, **kw)
    _, without = run_full(tmp_path, "nobed", **kw)
    music = (with_bed - without)[:, 0]
    assert len(music) == 12 * SR
    assert db(span(music, 9.0, 11.0)) == pytest.approx(db(span(music, 2.5, 3.5)), abs=1.5)
    assert np.isfinite(music).all()


def test_a_bed_too_short_to_loop_is_refused(tmp_path):
    ep = episode(tmp_path, "tiny", dur=6.0, voice_windows=phrase(0.5, 2.0), bed_seconds=1.5)
    with pytest.raises(SystemExit) as e:
        mix.full(ep)
    assert "bed.wav" in str(e.value) and "Fix:" in str(e.value)


def test_full_gives_the_same_samples_twice(tmp_path):
    # the samples, not the file: libsndfile stamps a PEAK chunk with the time it was written into every float wav
    jobs = [job("a", 5200, [(2.0, 4.0)], kind="art", fill_role="solution")]
    kw = dict(dur=8.0, voice_windows=phrase(0.5, 7.0), jobs=jobs, bed_seconds=10)
    _, a = run_full(tmp_path, "a", **kw)
    _, b = run_full(tmp_path, "b", **kw)
    assert a.shape == b.shape and np.array_equal(a, b)
    assert np.abs(a).max() > 0.05


def test_full_masters_to_minus_14(tmp_path):
    jobs = [job("a", 5200, [(2.0, 4.0)])]
    ep, _ = run_full(tmp_path, "m", dur=9.0, voice_windows=phrase(0.5, 8.0), jobs=jobs, bed_seconds=12)
    tiny = tmp_path / "tiny.mp4"
    subprocess.run(
        ["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "color=c=black:s=320x180:r=30:d=9", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(tiny)],
        check=True,
    )
    final = tmp_path / "final.mp4"
    done = subprocess.run(["bash", str(MASTER), str(tiny), str(ep / "out" / "mix.wav"), str(final)], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr[-1500:]
    assert mix.lufs(final) == pytest.approx(-14.0, abs=0.5)


def test_a_voice_that_is_not_48k_is_resampled_not_misread(tmp_path):
    from scipy.signal import resample_poly

    ep = episode(tmp_path, "v44", dur=6.0, voice_windows=phrase(0.5, 5.5))
    vo = ep / "vo" / "vo.wav"
    voice48 = sf.read(vo, dtype="float64")[0]
    sf.write(vo, resample_poly(voice48, 147, 160).astype("float32"), 44100)             # 48000 * 147 / 160 = 44100
    mix.full(ep)
    out = read_stereo(ep / "out" / "mix.wav")[:, 0]
    assert len(out) == 6 * SR                                                            # counted at 48 kHz, not read as 48 kHz samples
    n = min(len(out), len(voice48))
    assert np.corrcoef(out[:n], voice48[:n])[0, 1] > 0.99                                # the same voice, in the same place


# ---------------------------------------------------------------- the word clock and what is measured

@pytest.mark.parametrize("content, why", [
    ("not json", "valid JSON"),
    ('[{"w": "a", "t0": 1, "t1": 2}]', "a list of words"),
    ('{"nope": []}', "has no 'words'"),
    ('{"words": "abc"}', "not a list"),
    ('{"words": []}', "no words"),
    ('{"words": [{"w": "a", "t0": 1.0}]}', "word 0"),
    ('{"words": [{"w": "a", "t0": 1, "t1": 2}, {"w": "b", "t0": "soon", "t1": 3}]}', "word 1"),
    ('{"words": [{"w": "a", "t0": 1, "t1": NaN}]}', "word 0"),
])
def test_a_bad_word_clock_is_refused_with_cause_and_fix(tmp_path, content, why):
    ep = episode(tmp_path, "badclock", dur=6.0, voice_windows=phrase(0.5, 3.0), bed_seconds=8)
    (ep / "build" / "words.json").write_text(content)
    with pytest.raises(SystemExit) as e:
        mix.full(ep)
    msg = str(e.value)
    assert "words.json" in msg and why in msg and "Fix:" in msg
    assert not (ep / "out" / "mix.wav").exists()


def test_the_ducking_curve_itself_refuses_a_malformed_word():
    with pytest.raises(SystemExit) as e:
        mix.duck_db([{"w": "a", "t0": 1.0}], 5.0)
    assert "word 0" in str(e.value) and "Fix:" in str(e.value)


def test_without_a_bed_the_word_clock_is_not_needed(tmp_path):
    ep = episode(tmp_path, "nobed", dur=6.0, voice_windows=phrase(0.5, 3.0))
    (ep / "build" / "words.json").write_text("not json")
    mix.full(ep)
    assert (ep / "out" / "mix.wav").is_file()


def stereo_noise_pair(seconds, level, seed):
    rng = np.random.default_rng(seed)
    sos = butter(2, 2000, "low", fs=SR, output="sos")
    return np.stack([level * sosfilt(sos, rng.standard_normal(int(seconds * SR))) for _ in range(2)], axis=1).astype("float32")


def test_lufs_of_samples_agrees_with_lufs_of_the_same_file(tmp_path):
    x = stereo_noise_pair(5, 0.1, 7)[:, 0]
    sf.write(tmp_path / "x.wav", x, SR, subtype="FLOAT")
    assert mix.lufs_of(x) == pytest.approx(mix.lufs(tmp_path / "x.wav"), abs=0.05)
    assert mix.lufs_of(np.zeros(3 * SR, "float32")) == -70.0


def test_a_stereo_bed_is_measured_as_the_mono_that_is_mixed(tmp_path):
    """Two unrelated channels read 3 dB louder as a stereo file than as the mono downmix (0.707 L + 0.707 R) that goes into the mix."""
    kw = dict(dur=16.0, voice_windows=phrase(1.0, 3.0))
    ep = episode(tmp_path, "bed", **kw)
    bed = ep / "film" / "assets" / "music" / "bed.wav"
    bed.parent.mkdir(parents=True)
    sf.write(bed, stereo_noise_pair(20, 0.1, 5), SR, subtype="FLOAT")
    mix.full(ep)
    without = episode(tmp_path, "nobed", **kw)
    mix.full(without)
    music = (read_stereo(ep / "out" / "mix.wav") - read_stereo(without / "out" / "mix.wav"))[:, 0]
    gap = tmp_path / "gap.wav"
    sf.write(gap, span(music, 8.0, 14.0), SR)
    assert mix.lufs(gap) == pytest.approx(SKIN["music_db"], abs=0.7)


# ---------------------------------------------------------------- refusals

def test_a_silent_voice_is_refused_with_cause_and_fix(tmp_path):
    ep = episode(tmp_path, "mute", dur=6.0, voice_windows=phrase(0.5, 5.5), jobs=[job("a", 5200, [(1.0, 4.0)])])
    sf.write(ep / "vo" / "vo.wav", np.zeros(6 * SR, dtype="float32"), SR)
    with pytest.raises(SystemExit) as e:
        mix.full(ep)
    msg = str(e.value)
    assert "vo.wav" in msg and "LUFS" in msg and "Fix:" in msg
    assert not (ep / "out" / "mix.wav").exists()


def test_missing_inputs_say_what_to_run(tmp_path):
    ep = episode(tmp_path, "gone", dur=6.0, voice_windows=phrase(0.5, 5.5))
    (ep / "vo" / "vo.wav").unlink()
    with pytest.raises(SystemExit) as e:
        mix.full(ep)
    assert "vo.wav" in str(e.value) and "Fix:" in str(e.value)
    (ep / "build" / "jobs.json").unlink()
    with pytest.raises(SystemExit) as e:
        mix.full(ep)
    assert "jobs.json" in str(e.value) and "Fix:" in str(e.value)
