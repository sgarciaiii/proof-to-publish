"""Build runner tests. Everything goes through build.py as the user runs it, or its main() where a dependency must be faked."""
import json
import os
import re
import shutil
import socket
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
import soundfile as sf
from PIL import Image, ImageDraw

import build
import clock
import render_stamp

ENGINE = Path(build.__file__).resolve().parent
BUILD = ENGINE / "build.py"
MINI = Path(__file__).parent / "fixtures" / "mini"
FRAME_CHECK = ENGINE.parents[1] / "tools" / "frame-content-check.py"
SR = 48000

WORDS = [
    {"w": w, "t0": t0, "t1": t1} for w, t0, t1 in [
        ("So", .4, .6), ("you", .6, .8), ("see", .8, 1.1), ("a", 1.1, 1.2), ("camera,", 1.2, 1.7), ("the", 2.0, 2.1),
        ("person", 2.2, 2.7), ("near", 2.8, 3.1), ("the", 3.1, 3.2), ("frigid", 3.3, 3.8), ("door.", 3.9, 4.3),
    ]
]
HEALTHY = """
S.hold(6);
S.art('box', {cx: 500, cy: 400, w: 200});
S.text('hello', {cx: 500, cy: 640, size: 90});
S.draw('box', T('camera'), T('camera') + 0.9);
S.draw('hello', T('person'), T('person') + 1.0);
S.subscribe(T.end());
"""


def cli(ep, *steps):
    return subprocess.run([sys.executable, "-I", str(BUILD), str(ep), *steps], capture_output=True, text=True)


def voice_wav(path, seconds=4.5, sr=SR, gain=0.2):
    """Tone bursts with quiet gaps: enough of a voice for loudness and the mix to read."""
    t = np.arange(int(seconds * sr)) / sr
    env = (np.sin(2 * np.pi * 1.5 * t) > 0).astype(np.float32) * 0.98 + 0.02
    path.parent.mkdir(parents=True, exist_ok=True)
    sf.write(path, gain * env * np.sin(2 * np.pi * 220 * t), sr, subtype="PCM_16")
    return path


def mask(path, im):
    a = np.asarray(im, np.uint8)
    Image.fromarray(np.dstack([np.full_like(a, 255), a])).save(path)


def traced_art(traced, id, w, h, strokes, extra=None):
    traced.mkdir(parents=True, exist_ok=True)
    im = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(im)
    for s in strokes:
        d.line([tuple(p) for p in s], fill=255, width=8)
    mask(traced / f"{id}.ink.png", im)
    mask(traced / f"{id}.fill.png", Image.new("L", (w, h), 0))
    (traced / f"{id}.json").write_text(json.dumps({
        "id": id, "w": w, "h": h, "strokes": strokes, "fill_role": None, "scribble": [], "pen_width": 12, "scribble_width": 0, **(extra or {}),
    }))


def make_ep(root, scene=HEALTHY, channel="cream", mode="full", frame=(1920, 1080), voice=None, music=None, words=WORDS, seconds=4.5):
    """A film folder with synthetic build inputs: a voice, its word clock and traced art. No Whisper, no tracer."""
    ep = root / "ep"
    ep.mkdir(parents=True)
    (ep / "film.json").write_text(json.dumps({
        "channel": channel, "mode": mode, "frame": list(frame), "voice": voice or {"kind": "file", "path": "voice.wav"}, "music": music,
    }))
    (ep / "scene.js").write_text(scene)
    vo = voice_wav(ep / "vo" / "vo.wav", seconds)
    clock.write(ep, words, clock.hash_wav(vo), inputs=build.clock_inputs(ep))
    traced = ep / "build" / "traced"
    traced_art(traced, "box", 100, 100, [[[4, 4], [96, 4], [96, 96], [4, 96], [4, 4]]])
    traced_art(traced, "wide", 1500, 20, [[[0, 10], [1500, 10]]])
    traced_art(traced, "hello", 300, 100, [[[10, 50], [290, 50]]], {"glyphs": [[0, 1]], "size": 60})
    return ep


def film_data(ep):
    return json.loads((ep / "build" / "jobs.json").read_text())


# ---- preflights: each one states the cause and the fix

def test_voicestudio_down_fails_with_fix(tmp_path, monkeypatch):
    ep = make_ep(tmp_path, voice={"kind": "charon"})
    (ep / "script.txt").write_text("Hello there.")

    def refused(*a, **k):
        raise ConnectionRefusedError(61, "Connection refused")
    monkeypatch.setattr(socket, "create_connection", refused)
    with pytest.raises(SystemExit) as e:
        build.main([str(ep), "timeline"])
    msg = str(e.value)
    assert "127.0.0.1:3900" in msg and "VoiceStudio" in msg and "Fix" in msg


def test_voicestudio_probe_on_a_really_closed_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    with pytest.raises(SystemExit):
        build.preflight_voicestudio(("127.0.0.1", port))


def test_missing_voice_file_on_a_drive_says_mount_it(tmp_path):
    path = "/Volumes/NoSuchDrive/Some Video/take-that-is-not-there.wav"
    ep = make_ep(tmp_path, voice={"kind": "file", "path": path, "start": 1, "end": 5}, mode="section")
    r = cli(ep, "timeline")
    assert r.returncode != 0
    assert path in r.stderr and "mount it" in r.stderr and "Fix" in r.stderr


def test_missing_voice_file_expands_home(tmp_path):
    ep = make_ep(tmp_path, voice={"kind": "file", "path": "~/take-that-is-not-there.wav"})
    r = cli(ep, "timeline")
    assert r.returncode != 0 and str(Path.home()) in r.stderr, "the ~ was expanded"


def test_missing_voice_file_elsewhere_does_not_blame_a_drive(tmp_path):
    ep = make_ep(tmp_path, voice={"kind": "file", "path": "nope.wav"})
    r = cli(ep, "timeline")
    assert r.returncode != 0 and "nope.wav" in r.stderr and "mount" not in r.stderr and "Fix" in r.stderr


def test_relative_voice_falls_back_to_the_media_folder(tmp_path, monkeypatch):
    media = tmp_path / "media"
    media.mkdir()
    (media / "take.wav").write_bytes(b"x")
    ep = make_ep(tmp_path, voice={"kind": "file", "path": "take.wav"})
    monkeypatch.setenv("WHITEBOARD_MEDIA", str(media))
    assert build.voice_source(ep, {"path": "take.wav"}) == media / "take.wav"
    (ep / "take.wav").write_bytes(b"y")
    assert build.voice_source(ep, {"path": "take.wav"}) == ep / "take.wav", "the film folder wins"


def test_missing_venv_names_install_command(tmp_path, monkeypatch):
    ep = make_ep(tmp_path)
    monkeypatch.setattr(build, "VENV_PY", tmp_path / "no" / "python")
    with pytest.raises(SystemExit) as e:
        build.main([str(ep), "trace"])
    msg = str(e.value)
    assert "python3 -m venv .venv" in msg and "requirements-trace.txt" in msg


def test_trace_preflight_names_art_step(tmp_path):
    ep = make_ep(tmp_path)
    (ep / "drawings.json").write_text(json.dumps([{"id": "gone", "subject": "A thing"}]))
    r = cli(ep, "trace")
    assert r.returncode != 0 and "gone" in r.stderr and "`art`" in r.stderr


@pytest.mark.parametrize("step", ["film", "check", "render", "sheet"])
def test_missing_npx_is_named(tmp_path, monkeypatch, step):
    ep = make_ep(tmp_path)
    real = shutil.which
    monkeypatch.setattr(build.shutil, "which", lambda c, *a, **k: None if c == "npx" else real(c, *a, **k))
    with pytest.raises(SystemExit) as e:
        build.main([str(ep), step])
    assert "npx" in str(e.value) and "Fix" in str(e.value)


# ---- film.json

@pytest.mark.parametrize("change, needle", [
    ({"channel": "nosuchchannel"}, "nosuchchannel"),
    ({"mode": "trailer"}, "trailer"),
    ({"frame": [1920]}, "frame"),
    ({"frame": [1920, -1080]}, "frame"),
    ({"frame": [1921, 1080]}, "frame"),
    ({"frame": "1920x1080"}, "frame"),
    ({"voice": {"kind": "elevenlabs"}}, "elevenlabs"),
    ({"voice": {"kind": "file"}}, "path"),
    ({"voice": {"kind": "file", "path": "a.wav", "start": 5, "end": 2}}, "end"),
    ({"music": {"prompt": "x"}}, "seed"),
    ({"mode": "section", "music": {"prompt": "x", "seed": 1}}, "music"),
    ({"pauses": "after the first bit"}, "pauses"),
])
def test_bad_film_json_stops_with_cause_and_fix(tmp_path, change, needle):
    ep = make_ep(tmp_path)
    data = json.loads((ep / "film.json").read_text())
    data.update(change)
    (ep / "film.json").write_text(json.dumps(data))
    r = cli(ep, "captions")
    assert r.returncode != 0
    assert needle in r.stderr and "Fix" in r.stderr, r.stderr


def test_missing_and_broken_film_json(tmp_path):
    ep = tmp_path / "ep"
    ep.mkdir()
    r = cli(ep, "captions")
    assert r.returncode != 0 and "film.json" in r.stderr and "Fix" in r.stderr
    (ep / "film.json").write_text("{nope")
    r = cli(ep, "captions")
    assert r.returncode != 0 and "film.json" in r.stderr and "Fix" in r.stderr and "Traceback" not in r.stderr


def test_unknown_step_stops_before_any_step_runs(tmp_path):
    ep = make_ep(tmp_path)
    r = cli(ep, "captions", "rendr")
    assert r.returncode != 0 and "rendr" in r.stderr and "master" in r.stderr
    assert not (ep / "out" / "captions.srt").exists()


# ---- the film step and the checks

def test_healthy_film_builds_and_warnings_do_not_stop_it(tmp_path):
    ep = make_ep(tmp_path, scene=HEALTHY.replace("S.hold(6)", "S.hold(3)"))
    r = cli(ep, "film")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "WARN" in r.stdout and "end-screen-room" in r.stdout
    assert (ep / "film" / "index.html").is_file()
    assert (ep / "film" / "assets" / "film-data.js").is_file()


def test_check_failure_stops_before_render(tmp_path):
    bad = HEALTHY.replace("S.subscribe(T.end());", "")
    ep = make_ep(tmp_path, scene=bad)
    r = cli(ep, "film", "render")
    assert r.returncode != 0
    assert "subscribe-end" in r.stdout + r.stderr
    assert "scene.js" in r.stderr and "Fix" in r.stderr
    assert not (ep / "film" / "index.html").exists(), "a film that fails its checks is never written"
    assert not (ep / "out" / "render.mp4").exists()


def test_failed_checks_block_a_later_render_of_the_old_film(tmp_path):
    ep = make_ep(tmp_path)
    assert cli(ep, "film").returncode == 0
    (ep / "scene.js").write_text(HEALTHY.replace("S.subscribe(T.end());", ""))
    assert cli(ep, "film").returncode != 0
    r = cli(ep, "render")
    assert r.returncode != 0 and "`film`" in r.stderr
    assert not (ep / "out" / "render.mp4").exists()


FULL = "S.hold(6);\n{body}\nS.subscribe(T.end());"
ART = "S.art('box', {cx: 500, cy: 400, w: 200});"
BLOCKING = {
    "before-start": dict(scene=FULL.format(body=f"{ART} S.draw('box', T('so') - 0.6, 1.5);")),
    "past-end": dict(scene=f"S.hold(1);\n{ART} S.draw('box', 1, 9);\nS.subscribe(T.end());"),
    "pen-overlap": dict(scene=FULL.format(body=f"{ART} S.text('hello', {{cx: 1200, cy: 400, size: 90}}); S.draw('box', 1.25, 2.75); S.draw('hello', 2.25, 3.5);")),
    "pen-speed": dict(scene=FULL.format(body="S.art('wide', {x: 100, y: 400, w: 1700}); S.draw('wide', 1.25, 1.5);")),
    "pen-off-frame": dict(scene=FULL.format(body="S.art('box', {cx: 2600, cy: 400, w: 200}); S.draw('box', 1.25, 2.75);")),
    "cut-by-edge": dict(scene=FULL.format(body="S.art('box', {cx: 1900, cy: 400, w: 200}); S.draw('box', 1.25, 2.75);")),
    "small-text": dict(scene=FULL.format(body="S.text('hello', {cx: 960, cy: 540, size: 25}); S.draw('hello', 1.25, 2.25);")),
    "text-collision": dict(scene=FULL.format(body=f"{ART} S.text('hello', {{cx: 500, cy: 400, size: 90}}); S.draw('box', 1.25, 2.25); S.draw('hello', 2.5, 3.5);")),
    "safe-zone": dict(frame=(1080, 1920), scene=FULL.format(body="S.art('box', {cx: 500, cy: 100, w: 150}); S.draw('box', 1.25, 2.25);")),
    "max-groups": dict(channel="chalkboard", scene=FULL.format(body="".join(
        f"S.art('b{i}', {{from: 'box', cx: {200 + 300 * i}, cy: 400, w: 200}}); S.draw('b{i}', {1 + i * 0.5}, {1.4 + i * 0.5}); "
        for i in range(5)))),
    "frame-0": dict(scene=FULL.format(body=f"{ART} S.draw('box', 0, 1);")),
    "final-hold": dict(scene=f"S.hold(1);\n{ART} S.draw('box', 3, 4);\nS.subscribe(T.end());"),
    "subscribe-end": dict(scene=f"S.hold(6);\n{ART} S.draw('box', 1, 2);"),
    "first-mark": dict(mode="section", scene=f"{ART} S.draw('box', 2, 3);"),
    "section-subscribe": dict(mode="section", scene=f"{ART} S.draw('box', 0.2, 1);\nS.subscribe(1.5);"),
}


def test_blocking_table_covers_every_rule_in_checks_js():
    rules = set(re.findall(r"\berr\('([a-z0-9-]+)'", (ENGINE / "js" / "checks.js").read_text()))
    assert rules == set(BLOCKING)


@pytest.mark.parametrize("rule", sorted(BLOCKING))
def test_each_blocking_rule_fails_the_build(tmp_path, rule):
    ep = make_ep(tmp_path, **BLOCKING[rule])
    r = cli(ep, "film")
    out = r.stdout + r.stderr
    assert r.returncode != 0, out
    assert f"[{rule}]" in out, out
    assert not (ep / "film" / "index.html").exists()


def test_a_scene_that_does_not_compile_stops_cleanly(tmp_path):
    ep = make_ep(tmp_path, scene="S.draw('nothing', 1, 2);")
    r = cli(ep, "film")
    assert r.returncode != 0 and "nothing" in r.stderr and "Traceback" not in r.stderr


# ---- section mode

def test_section_forces_tail_zero_and_duration_to_the_voice(tmp_path):
    scene = "S.hold(9);\nS.art('box', {cx: 500, cy: 400, w: 200});\nS.draw('box', 0.2, 1.5);\n"
    ep = make_ep(tmp_path, scene=scene, mode="section", seconds=6.25)
    r = cli(ep, "film")
    assert r.returncode == 0, r.stdout + r.stderr
    assert film_data(ep)["dur"] == pytest.approx(6.25, abs=1e-3), "the voice's length, not the last word + S.hold(9)"
    assert film_data(ep)["mode"] == "section"
    assert 'data-duration="6.250"' in (ep / "film" / "index.html").read_text()


def test_section_job_past_the_voice_is_caught(tmp_path):
    scene = "S.art('box', {cx: 500, cy: 400, w: 200});\nS.draw('box', 0.2, 9);\n"
    ep = make_ep(tmp_path, scene=scene, mode="section", seconds=6.25)
    r = cli(ep, "film")
    assert r.returncode != 0 and "[past-end]" in r.stdout


def test_master_refuses_a_section(tmp_path):
    scene = "S.art('box', {cx: 500, cy: 400, w: 200});\nS.draw('box', 0.2, 1.5);\n"
    ep = make_ep(tmp_path, scene=scene, mode="section")
    r = cli(ep, "master")
    assert r.returncode != 0
    assert "section" in r.stderr and "Fix" in r.stderr and "host" in r.stderr


def test_mix_routes_by_mode(tmp_path):
    scene = "S.art('box', {cx: 500, cy: 400, w: 200});\nS.draw('box', 0.2, 1.5);\n"
    sec = make_ep(tmp_path / "s", scene=scene, mode="section")
    r = cli(sec, "film", "mix")
    assert r.returncode != 0                                    # a section is a silent picture over the host: it has no sound of its own
    assert "section" in r.stderr and "splice.py" in r.stderr and "Fix" in r.stderr
    assert not any((sec / "out").glob("*.wav")) if (sec / "out").exists() else True

    full = make_ep(tmp_path / "f")
    r = cli(full, "film", "mix")
    assert r.returncode == 0, r.stdout + r.stderr
    assert (full / "out" / "mix.wav").is_file()


# ---- stale inputs stop

def test_changed_voice_stops_film_and_mix(tmp_path):
    ep = make_ep(tmp_path)
    assert cli(ep, "film").returncode == 0
    voice_wav(ep / "vo" / "vo.wav", 4.5, gain=0.3)
    for step in ("film", "mix", "render", "check", "sheet", "music", "captions"):
        r = cli(ep, step)
        assert r.returncode != 0, step
        assert "stale" in r.stderr and "timeline" in r.stderr, (step, r.stderr)


def test_rerunning_the_clock_makes_jobs_stale_until_film_runs(tmp_path):
    ep = make_ep(tmp_path)
    assert cli(ep, "film").returncode == 0
    assert cli(ep, "mix").returncode == 0
    (ep / "build" / "words.json").write_text((ep / "build" / "words.json").read_text())
    future = (ep / "build" / "film.ok").stat().st_mtime + 5
    os.utime(ep / "build" / "words.json", (future, future))
    for step in ("mix", "render", "check", "sheet", "music"):
        r = cli(ep, step)
        assert r.returncode != 0, step
        assert "`film`" in r.stderr, (step, r.stderr)
    assert cli(ep, "captions").returncode == 0, "captions read the clock alone"
    os.utime(ep / "build" / "words.json", (future - 10, future - 10))
    assert cli(ep, "mix").returncode == 0


def test_edited_scene_or_retraced_art_makes_jobs_stale(tmp_path):
    ep = make_ep(tmp_path)
    assert cli(ep, "film").returncode == 0
    future = (ep / "build" / "film.ok").stat().st_mtime + 5
    os.utime(ep / "scene.js", (future, future))
    assert "`film`" in cli(ep, "mix").stderr
    os.utime(ep / "scene.js", (future - 10, future - 10))
    os.utime(ep / "build" / "traced" / "box.json", (future, future))
    assert "`film`" in cli(ep, "mix").stderr


def test_master_refuses_a_render_or_mix_older_than_the_film(tmp_path):
    ep = make_ep(tmp_path)
    assert cli(ep, "film", "mix").returncode == 0
    r = cli(ep, "master")
    assert r.returncode != 0 and "`render`" in r.stderr, "no render yet"
    (ep / "out" / "render.mp4").write_bytes(b"not looked at")
    render_stamp.write(ep)
    old = (ep / "build" / "film.ok").stat().st_mtime - 5
    os.utime(ep / "out" / "render.mp4", (old, old))
    r = cli(ep, "master")
    assert r.returncode != 0 and "`render`" in r.stderr
    future = old + 10
    os.utime(ep / "out" / "render.mp4", (future, future))
    os.utime(ep / "out" / "mix.wav", (old, old))
    r = cli(ep, "master")
    assert r.returncode != 0 and "`mix`" in r.stderr


# ---- stale state: each of these silently shipped old work before

def later(ep, path, seconds=5):
    """Make `path` newer than the film's stamp, as an edit would."""
    t = (ep / "build" / "film.ok").stat().st_mtime + seconds
    os.utime(path, (t, t))


def traced_sources(ep):
    """Lists and art for the traced box, wide and hello that make_ep already holds, older than their traced JSON."""
    (ep / "art").mkdir(exist_ok=True)
    (ep / "drawings.json").write_text(json.dumps([{"id": "box", "subject": "A box"}, {"id": "wide", "subject": "A bar"}]))
    (ep / "labels.json").write_text(json.dumps([{"id": "hello", "text": "hello", "size": 60}]))
    for id in ("box", "wide"):
        Image.new("RGB", (64, 64), "white").save(ep / "art" / f"{id}.png")
    old = (ep / "build" / "traced" / "box.json").stat().st_mtime - 100
    for path in (ep / "drawings.json", ep / "labels.json", ep / "art" / "box.png", ep / "art" / "wide.png"):
        os.utime(path, (old, old))


@pytest.mark.parametrize("source", ["art/box.png", "drawings.json", "labels.json"])
def test_film_stops_when_a_trace_source_is_newer_than_its_traced_json(tmp_path, source):
    ep = make_ep(tmp_path)
    traced_sources(ep)
    assert cli(ep, "film").returncode == 0, "sources older than their traces are fine"
    later(ep, ep / source, 500)
    for step in ("film", "mix"):
        r = cli(ep, step)
        assert r.returncode != 0 and "`trace`" in r.stderr and "Fix:" in r.stderr, r.stderr
        assert source.split("/")[-1] in r.stderr


def test_a_new_art_image_that_is_not_listed_does_not_stop_the_film(tmp_path):
    ep = make_ep(tmp_path)
    traced_sources(ep)
    Image.new("RGB", (64, 64), "white").save(ep / "art" / "spare.png")
    assert cli(ep, "film").returncode == 0


def test_a_listed_drawing_with_no_traced_json_stops_the_film(tmp_path):
    ep = make_ep(tmp_path)
    traced_sources(ep)
    (ep / "build" / "traced" / "wide.json").unlink()
    r = cli(ep, "film")
    assert r.returncode != 0 and "wide" in r.stderr and "`trace`" in r.stderr


def test_an_edited_skin_makes_jobs_stale(tmp_path, monkeypatch):
    ep = make_ep(tmp_path, channel="house")
    skins = tmp_path / "skins"
    skins.mkdir()
    shutil.copy(ENGINE / "skins" / "cream.json", skins / "house.json")
    monkeypatch.setattr(build.skin, "SKINS_DIR", skins)
    build.main([str(ep), "film"])
    build.require_film(ep)
    later(ep, skins / "house.json")
    with pytest.raises(SystemExit) as e:
        build.require_film(ep)
    assert "house.json" in str(e.value) and "`film`" in str(e.value)


@pytest.mark.parametrize("edit", [
    lambda ep, f: f["voice"].update(start=0.5),
    lambda ep, f: f.update(pauses=[{"after_word": 2, "dur": 0.3}]),
])
def test_an_edited_voice_block_or_pauses_stops_on_a_stale_clock(tmp_path, edit):
    ep = make_ep(tmp_path)
    assert cli(ep, "film").returncode == 0
    f = json.loads((ep / "film.json").read_text())
    edit(ep, f)
    (ep / "film.json").write_text(json.dumps(f))
    for step in ("film", "captions"):
        r = cli(ep, step)
        assert r.returncode != 0 and "`timeline`" in r.stderr and "Fix:" in r.stderr, r.stderr


def test_an_edited_script_stops_a_charon_film_on_a_stale_clock(tmp_path):
    ep = make_ep(tmp_path, voice={"kind": "charon"})
    (ep / "script.txt").write_text("So you see a camera.")
    clock.write(ep, WORDS, clock.hash_wav(ep / "vo" / "vo.wav"), inputs=build.clock_inputs(ep))
    assert cli(ep, "film").returncode == 0
    (ep / "script.txt").write_text("So you see a camera, and a door.")
    r = cli(ep, "film")
    assert r.returncode != 0 and "`timeline`" in r.stderr and "script" in r.stderr, r.stderr


def test_a_script_beside_a_file_voice_is_not_an_input(tmp_path):
    ep = make_ep(tmp_path)
    (ep / "script.txt").write_text("Notes that nothing reads.")
    assert cli(ep, "film").returncode == 0


def test_a_clock_from_before_the_inputs_were_recorded_is_stale(tmp_path):
    ep = make_ep(tmp_path)
    clock.write(ep, WORDS, clock.hash_wav(ep / "vo" / "vo.wav"))
    r = cli(ep, "film")
    assert r.returncode != 0 and "`timeline`" in r.stderr


def test_a_changed_music_block_does_not_touch_the_clock(tmp_path):
    ep = make_ep(tmp_path)
    f = json.loads((ep / "film.json").read_text())
    f["music"] = {"prompt": "soft", "seed": 7}
    (ep / "film.json").write_text(json.dumps(f))
    assert cli(ep, "film").returncode == 0


def ready_to_master(ep):
    assert cli(ep, "film", "mix").returncode == 0
    ff = ["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "color=c=white:s=320x180:r=30:d=1", "-pix_fmt", "yuv420p", str(ep / "out" / "render.mp4")]
    subprocess.run(ff, check=True)
    t = (ep / "build" / "film.ok").stat().st_mtime + 5
    render_stamp.write(ep)
    for name in ("render.mp4", "mix.wav"):
        os.utime(ep / "out" / name, (t, t))


def test_master_runs_on_a_stamped_render(tmp_path):
    ep = make_ep(tmp_path)
    ready_to_master(ep)
    r = cli(ep, "master")
    assert r.returncode == 0, r.stderr
    assert (ep / "out" / "final.mp4").is_file()


def test_master_stops_on_a_swapped_render(tmp_path):
    ep = make_ep(tmp_path)
    ready_to_master(ep)
    with open(ep / "out" / "render.mp4", "ab") as f:
        f.write(b"\0")
    r = cli(ep, "master")
    assert r.returncode != 0 and "`render`" in r.stderr and "Fix:" in r.stderr
    assert not (ep / "out" / "final.mp4").exists()


def test_master_stops_on_an_unverified_render(tmp_path):
    ep = make_ep(tmp_path)
    ready_to_master(ep)
    (ep / "out" / "render.ok").unlink()
    r = cli(ep, "master")
    assert r.returncode != 0 and "`render`" in r.stderr and "checked" in r.stderr


def test_verify_picture_stamps_a_good_render_and_only_a_good_render(tmp_path):
    ep = make_ep(tmp_path, channel="chalkboard")
    assert cli(ep, "film").returncode == 0
    render = ep / "out" / "render.mp4"
    render.write_bytes(b"this is not a video")
    (ep / "out" / "render.ok").write_text("left over from an older render")
    with pytest.raises(SystemExit) as e:
        build.verify_picture(ep)
    assert not (ep / "out" / "render.ok").exists(), "exit 2 was never judged, so nothing may vouch for it"
    assert "`render`" in str(e.value) and "by hand" not in str(e.value), "the by-hand path cannot make a stamp, so it is not offered as the way forward"


# ---- music

def test_music_step_skips_when_null(tmp_path):
    ep = make_ep(tmp_path)
    assert cli(ep, "film").returncode == 0
    r = cli(ep, "music")
    assert r.returncode == 0 and "no music" in r.stdout.lower()


def test_music_passes_config_and_duration_to_satire(tmp_path, monkeypatch):
    cfg = {"prompt": "soft piano", "seed": 7}
    ep = make_ep(tmp_path, music=cfg)
    assert cli(ep, "film").returncode == 0
    seen = {}
    monkeypatch.setattr(build, "satire", lambda name: SimpleNamespace(build=lambda e, c, d: seen.update(name=name, ep=e, cfg=c, dur=d)))
    build.main([str(ep), "music"])
    assert seen == {"name": "music", "ep": ep.resolve(), "cfg": cfg, "dur": film_data(ep)["dur"]}


def test_satire_modules_load_by_path_and_satire_mix_stays_out():
    if not (build.SATIRE / "music.py").is_file():
        pytest.skip("engines/satire/ is not beside this engine")
    assert Path(build.satire("music").__file__).parent.name == "satire"
    assert Path(build.satire("narrator").__file__).parent.name == "satire"
    code = (
        f"import sys, runpy, importlib.util as u; m = runpy.run_path({str(BUILD)!r}, run_name='x'); "
        "print(*[u.find_spec(n).origin for n in ('mix', 'film', 'trace', 'art')], sep='\\n')"
    )
    r = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    origins = r.stdout.split("\n")
    assert all(Path(p).parent == ENGINE for p in origins if p), r.stdout


def test_refilming_keeps_a_music_bed_and_mix_needs_one(tmp_path):
    ep = make_ep(tmp_path, music={"prompt": "soft piano", "seed": 7})
    assert cli(ep, "film").returncode == 0
    r = cli(ep, "mix")
    assert r.returncode != 0 and "`music`" in r.stderr, "a film that asks for music never mixes silently without it"
    bed = ep / "film" / "assets" / "music" / "bed.wav"
    bed.parent.mkdir(parents=True)
    voice_wav(bed, 8, sr=32000)
    before = bed.read_bytes()
    assert cli(ep, "film").returncode == 0
    assert bed.read_bytes() == before
    r = cli(ep, "mix")
    assert r.returncode == 0, r.stderr
    assert "NO music bed" not in r.stdout


def test_dropping_music_from_film_json_drops_the_bed(tmp_path):
    ep = make_ep(tmp_path, music={"prompt": "soft piano", "seed": 7})
    assert cli(ep, "film").returncode == 0
    bed = ep / "film" / "assets" / "music" / "bed.wav"
    bed.parent.mkdir(parents=True)
    voice_wav(bed, 8, sr=32000)
    data = json.loads((ep / "film.json").read_text())
    data["music"] = None
    (ep / "film.json").write_text(json.dumps(data))
    assert cli(ep, "film", "mix").returncode == 0
    assert not bed.exists()


# ---- captions

def test_captions_step_writes_the_srt(tmp_path):
    ep = make_ep(tmp_path)
    r = cli(ep, "captions")
    assert r.returncode == 0, r.stderr
    srt = (ep / "out" / "captions.srt").read_text()
    assert srt.startswith("1\n00:00:00,400 --> ") and "So you see a camera," in srt


# ---- the voice: stand-ins for Whisper and VoiceStudio, the real clock, pace and files

def fake_whisper(monkeypatch, heard):
    calls = []

    def whisper(samples):
        calls.append(len(samples))
        return [dict(w) for w in heard]
    monkeypatch.setattr(clock, "_whisper_words", whisper)
    return calls


def test_file_voice_extracts_window_at_level_without_script(tmp_path, monkeypatch):
    src = tmp_path / "take.wav"
    voice_wav(src, 8.0, sr=44100, gain=0.25)
    ep = make_ep(tmp_path, mode="section", voice={"kind": "file", "path": str(src), "start": 2.0, "end": 5.5})
    (ep / "script.txt").write_text("Bananas bananas bananas.")
    fake_whisper(monkeypatch, [{"w": "camera", "t0": 0.5, "t1": 1.0}])
    build.main([str(ep), "timeline"])

    info = sf.info(ep / "vo" / "vo.wav")
    assert info.samplerate == 48000 and info.channels == 1
    assert info.duration == pytest.approx(3.5, abs=0.002)
    data = json.loads((ep / "build" / "words.json").read_text())
    assert [w["w"] for w in data["words"]] == ["camera"], "no script: the words bind to what was said"
    clock.require_fresh(ep, ep / "vo" / "vo.wav")

    a, _ = sf.read(src, dtype="float32")
    b, _ = sf.read(ep / "vo" / "vo.wav", dtype="float32")
    window = a[int(2.0 * 44100):int(5.5 * 44100)]
    assert 20 * np.log10(np.sqrt((b ** 2).mean()) / np.sqrt((window ** 2).mean())) == pytest.approx(0, abs=0.05), "level unchanged"


def test_file_voice_stereo_downmix_keeps_level(tmp_path, monkeypatch):
    src = tmp_path / "take.wav"
    mono = voice_wav(tmp_path / "m.wav", 4.0, gain=0.25)
    x, _ = sf.read(mono, dtype="float32")
    sf.write(src, np.stack([x, x], axis=1), SR, subtype="PCM_16")
    ep = make_ep(tmp_path, voice={"kind": "file", "path": str(src), "start": 0, "end": None})
    fake_whisper(monkeypatch, [{"w": "x", "t0": 0.5, "t1": 1.0}])
    build.main([str(ep), "timeline"])
    b, _ = sf.read(ep / "vo" / "vo.wav", dtype="float32")
    assert 20 * np.log10(np.sqrt((b ** 2).mean()) / np.sqrt((x ** 2).mean())) == pytest.approx(0, abs=0.05)


def test_window_past_the_end_of_the_take_stops(tmp_path):
    src = voice_wav(tmp_path / "take.wav", 3.0)
    ep = make_ep(tmp_path, mode="section", voice={"kind": "file", "path": str(src), "start": 1, "end": 9})
    r = cli(ep, "timeline")
    assert r.returncode != 0 and "Fix" in r.stderr and "9" in r.stderr


def test_section_with_pauses_is_refused(tmp_path, monkeypatch):
    src = voice_wav(tmp_path / "take.wav", 4.0)
    ep = make_ep(tmp_path, mode="section", voice={"kind": "file", "path": str(src)})
    data = json.loads((ep / "film.json").read_text())
    data["pauses"] = [{"after_word": 0, "dur": 0.5}]
    (ep / "film.json").write_text(json.dumps(data))
    fake_whisper(monkeypatch, [{"w": "Hello.", "t0": 0.5, "t1": 1.0}])
    with pytest.raises(SystemExit) as e:
        build.main([str(ep), "timeline"])
    assert "section" in str(e.value) and "Fix" in str(e.value)


def test_no_words_heard_stops(tmp_path, monkeypatch):
    src = voice_wav(tmp_path / "take.wav", 3.0)
    ep = make_ep(tmp_path, voice={"kind": "file", "path": str(src)})
    fake_whisper(monkeypatch, [])
    with pytest.raises(SystemExit) as e:
        build.main([str(ep), "timeline"])
    assert "no words" in str(e.value).lower() and "Fix" in str(e.value)


class FakeNarrator:
    """Writes each sentence as a burst of tone with room tone either side, like the real narrator's 40 ms trim."""

    def __init__(self):
        self.lines = []
        rng = np.random.default_rng(1)
        self.noise = lambda n: 0.0004 * rng.standard_normal(n).astype(np.float32)

    def say(self, text, out_wav, speed=None, ref=None, seed=None):
        self.lines.append(text)
        n = int(0.4 * SR)
        t = np.arange(int(0.8 * SR)) / SR
        x = np.concatenate([self.noise(n), 0.2 * np.sin(2 * np.pi * 200 * t).astype(np.float32), self.noise(n)])
        Path(out_wav).parent.mkdir(parents=True, exist_ok=True)
        sf.write(out_wav, x, SR, subtype="PCM_16")
        return len(x) / SR


def charon_ep(tmp_path, monkeypatch, pauses=None):
    monkeypatch.setattr(socket, "create_connection", lambda *a, **k: SimpleNamespace(close=lambda: None))
    fake = FakeNarrator()
    monkeypatch.setattr(build, "satire", lambda name: fake)
    ep = make_ep(tmp_path, voice={"kind": "charon"})
    if pauses:
        data = json.loads((ep / "film.json").read_text())
        data["pauses"] = pauses
        (ep / "film.json").write_text(json.dumps(data))
    (ep / "script.txt").write_text("First line here.\nSecond line, there!  \n\nIs it \"third?\" Yes.\n")
    return ep, fake


def test_charon_says_sentence_by_sentence_and_concatenates(tmp_path, monkeypatch):
    ep, fake = charon_ep(tmp_path, monkeypatch)
    fake_whisper(monkeypatch, [{"w": "first", "t0": 0.4, "t1": 1.2}, {"w": "second", "t0": 2.0, "t1": 2.8}])
    build.main([str(ep), "timeline"])
    assert fake.lines == ["First line here.", "Second line, there!", 'Is it "third?"', "Yes."]
    assert sf.info(ep / "vo" / "vo.wav").duration == pytest.approx(4 * 1.6, abs=0.01)
    assert sf.info(ep / "vo" / "vo.wav").samplerate == 48000
    words = json.loads((ep / "build" / "words.json").read_text())["words"]
    assert words[0]["w"] == "First", "Charon's words are the script: whisper's spelling is corrected against it"
    clock.require_fresh(ep, ep / "vo" / "vo.wav")


def test_charon_pacing_comes_from_film_json_and_clock_matches_the_final_wav(tmp_path, monkeypatch):
    ep, _ = charon_ep(tmp_path, monkeypatch, pauses=[{"after_word": 2, "dur": 0.5}])
    fake_whisper(monkeypatch, [{"w": "First", "t0": 0.4, "t1": 0.6}, {"w": "line", "t0": 0.6, "t1": 0.9}, {"w": "here", "t0": 0.9, "t1": 1.2}, {"w": "second", "t0": 2.0, "t1": 2.8}])
    build.main([str(ep), "timeline"])
    assert sf.info(ep / "vo" / "vo.wav").duration == pytest.approx(4 * 1.6 + 0.5, abs=0.01)
    words = json.loads((ep / "build" / "words.json").read_text())["words"]
    assert words[2]["w"] == "here." and words[2]["t1"] == pytest.approx(1.2), "the script's punctuation is what lets the pause in"
    assert words[3]["t0"] == pytest.approx(2.5, abs=1e-3)
    clock.require_fresh(ep, ep / "vo" / "vo.wav")


def test_charon_needs_a_script(tmp_path, monkeypatch):
    ep, _ = charon_ep(tmp_path, monkeypatch)
    (ep / "script.txt").unlink()
    with pytest.raises(SystemExit) as e:
        build.main([str(ep), "timeline"])
    assert "script.txt" in str(e.value) and "Fix" in str(e.value)


# ---- real renders

def fixture_film(tmp_path):
    ep = tmp_path / "mini"
    shutil.copytree(MINI, ep)
    subprocess.run(["say", "-o", str(tmp_path / "v.aiff"), "The camera sees a person on the front steps, and then it watches the door."], check=True)
    subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-i", str(tmp_path / "v.aiff"), "-ar", "48000", "-ac", "1", str(ep / "voice.wav")], check=True)
    return ep


def test_sheet_marks_keep_every_job_even_when_two_share_a_rounded_time():
    """One frame per job: jobs whose near-the-end moments round to the same 10 ms share a frame but each keeps its own tile."""
    jobs = [{"id": "a", "t0": 1.0, "t1": 2.0}, {"id": "b", "t0": 1.5, "t1": 1.875}, {"id": "c", "t0": 3.0, "t1": 4.0}]
    marks, times = build.sheet_marks(jobs)
    assert marks == [(1.8, "a"), (1.8, "b"), (3.8, "c")]
    assert times == [1.8, 3.8], "a time is snapshotted once"


SHARED_TIME = """
S.hold(6);
S.art('a', {from: 'box', cx: 300, cy: 300, w: 200});
S.art('b', {from: 'box', cx: 700, cy: 300, w: 200});
S.art('c', {from: 'box', cx: 1100, cy: 300, w: 200});
S.art('d', {from: 'box', cx: 1500, cy: 300, w: 200});
S.art('e', {from: 'box', cx: 300, cy: 700, w: 200});
S.overlapOK('a', 'b');
S.draw('a', 1.0, 2.0);
S.draw('b', 1.5, 1.875);
S.draw('c', 2.1, 3.0);
S.draw('d', 3.1, 4.0);
S.draw('e', 4.1, 5.0);
S.subscribe(T.end());
"""


@pytest.mark.slow
def test_sheet_has_a_tile_for_every_job(tmp_path):
    """Six jobs, two of them sharing a moment: the sheet is two rows of tiles (a sixth tile), not one row of five."""
    ep = make_ep(tmp_path, scene=SHARED_TIME)
    r = cli(ep, "film", "sheet")
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]
    assert "sheet: 6 frames" in r.stdout, r.stdout[-600:]
    assert len(list((ep / "out" / "frames").glob("at-*.png"))) == 5, "five distinct moments are snapshotted"
    assert Image.open(ep / "out" / "sheet.jpg").height > 400, "six tiles at five a row take two rows"


def lufs_of(path):
    r = subprocess.run(["ffmpeg", "-nostdin", "-i", str(path), "-af", "ebur128", "-f", "null", "-"], capture_output=True, text=True)
    return float(re.findall(r"\bI:\s+(-?[\d.]+) LUFS", r.stderr)[-1])


@pytest.mark.slow
def test_mini_film_builds_end_to_end(tmp_path):
    ep = fixture_film(tmp_path)
    r = cli(ep, "timeline", "art", "trace", "film", "check", "sheet", "music", "render", "mix", "captions", "master")
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-3000:]
    assert re.search(r"\b0 errors\b", r.stdout)
    final = ep / "out" / "final.mp4"
    assert final.is_file()
    assert lufs_of(final) == pytest.approx(-14, abs=0.5)
    probe = json.loads(subprocess.run(
        ["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(final)], capture_output=True, text=True, check=True).stdout)
    kinds = {s["codec_type"]: s for s in probe["streams"]}
    assert {"video", "audio"} <= set(kinds) and (kinds["video"]["width"], kinds["video"]["height"]) == (1920, 1080)
    assert (ep / "out" / "captions.srt").read_text().lower().count("camera") == 1
    sheet = Image.open(ep / "out" / "sheet.jpg").convert("L")
    assert np.asarray(sheet).std() > 5, "the sheet holds real frames"
    # three jobs (camera, door, subscribe), one frame each
    assert len(list((ep / "out" / "frames").glob("at-*.png"))) == 3
    data = film_data(ep)
    assert [j for j in data["jobs"] if j["kind"] == "subscribe"], "S.subscribe's own asset ships in the film"
    assert (ep / "film" / "assets" / "subscribe.png").is_file()
    label = json.loads((ep / "build" / "traced" / "door.json").read_text())
    assert label["size"] == 90


@pytest.mark.parametrize("channel", ["chalkboard", "cream"])
def test_a_literally_black_encode_fails_on_either_board(tmp_path, channel):
    ep = make_ep(tmp_path, channel=channel)
    assert cli(ep, "film").returncode == 0
    render = ep / "out" / "render.mp4"
    subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "color=black:s=480x270:d=8", "-pix_fmt", "yuv420p", str(render)], check=True)
    with pytest.raises(SystemExit) as e:
        build.verify_picture(ep)
    assert "empty" in str(e.value) and "Fix" in str(e.value)
    assert not render.exists() and (ep / "out" / "render.failed.mp4").is_file()


def test_an_empty_run_names_both_causes(tmp_path):
    """frame-content-check exit 1 is a run of empty frames. A dead asset and a clean stretch of dark board both look like that
    to it, so the message gives the reader both and how to tell them apart."""
    ep = make_ep(tmp_path, channel="chalkboard")
    assert cli(ep, "film").returncode == 0
    render = ep / "out" / "render.mp4"
    subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "color=black:s=480x270:d=8", "-pix_fmt", "yuv420p", str(render)], check=True)
    with pytest.raises(SystemExit) as e:
        build.verify_picture(ep)
    msg = str(e.value)
    assert "exit 1" in msg
    assert "failed asset" in msg and "runtime error" in msg, msg
    assert "clean board" in msg and "dark board" in msg, msg
    assert "start the next mark sooner" in msg, msg
    assert "render.failed.mp4" in msg and "Fix" in msg


def test_frames_that_cannot_be_read_are_named_separately_from_an_empty_run(tmp_path):
    """frame-content-check exit 2 means it could not read the file at all: not an empty picture, and not a pass. It does not say the
    render is bad, so the render stays where it is, unstamped, with the command to look at it and the step that actually clears it."""
    ep = make_ep(tmp_path, channel="chalkboard")
    assert cli(ep, "film").returncode == 0
    render = ep / "out" / "render.mp4"
    render.write_bytes(b"this is not a video")
    with pytest.raises(SystemExit) as e:
        build.verify_picture(ep)
    msg = str(e.value)
    assert "exit 2" in msg and "could not read" in msg and "not a pass" in msg, msg
    assert "clean board" not in msg and "runtime error" not in msg, "an unreadable file is not the empty-run diagnosis: " + msg
    for cause in ("not a file", "unreadable", "Pillow", "numpy"):
        assert cause in msg, f"{cause!r} missing from: {msg}"
    assert "frame-content-check.py" in msg and "--allow 0-" in msg and str(render) in msg, "the command to look at it yourself, with the opening allowed"
    assert "Fix" in msg
    assert render.read_bytes() == b"this is not a video", "a render that was never judged is not moved aside"
    assert not (ep / "out" / "render.failed.mp4").exists()


def test_a_missing_render_is_named_not_a_traceback(tmp_path):
    ep = make_ep(tmp_path, channel="chalkboard")
    assert cli(ep, "film").returncode == 0
    with pytest.raises(SystemExit) as e:
        build.verify_picture(ep)
    assert "exit 2" in str(e.value) and "not a file" in str(e.value) and "Fix" in str(e.value), str(e.value)


LATE_FIRST_MARK = """
S.hold(6);
S.art('box', {cx: 500, cy: 400, w: 400});
S.draw('box', 3, 4);
S.subscribe(T.end());
"""


@pytest.mark.slow
def test_dark_board_film_with_a_clean_opening_renders_and_passes(tmp_path):
    """A near-black board reads EMPTY until the first mark; that opening is by design, and only that opening."""
    ep = make_ep(tmp_path, scene=LATE_FIRST_MARK, channel="chalkboard")
    r = cli(ep, "film", "render")
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]
    assert (ep / "out" / "render.mp4").is_file()
    bare = subprocess.run([sys.executable, "-I", str(FRAME_CHECK), str(ep / "out" / "render.mp4")], capture_output=True, text=True)
    assert bare.returncode == 1, "without the opening allowed this real film fails, which is why the allow exists:\n" + bare.stdout


@pytest.mark.slow
@pytest.mark.parametrize("channel", ["chalkboard", "cream"])
def test_broken_film_renders_blank_and_the_render_step_fails(tmp_path, channel):
    """A film that loses an asset still exits 0 from HyperFrames. Dark or light board, the step must say so."""
    ep = make_ep(tmp_path, scene=LATE_FIRST_MARK.replace("S.draw('box', 3, 4)", "S.draw('box', 1, 2)"), channel=channel)
    assert cli(ep, "film").returncode == 0
    (ep / "film" / "assets" / "art" / "box.ink.png").unlink()
    r = cli(ep, "render")
    assert r.returncode != 0, r.stdout[-2000:]
    assert "blank" in r.stderr.lower() or "empty" in r.stderr.lower(), r.stderr
    assert "Fix" in r.stderr
    assert not (ep / "out" / "render.mp4").exists(), "a failed render cannot be mastered by a later step"
    assert (ep / "out" / "render.failed.mp4").is_file()


@pytest.mark.slow
def test_section_render_is_silent_picture_of_the_voice_length(tmp_path):
    scene = "S.hold(9);\nS.art('box', {cx: 500, cy: 400, w: 200});\nS.draw('box', 0.2, 1.5);\n"
    ep = make_ep(tmp_path, scene=scene, mode="section", seconds=4.0)
    r = cli(ep, "film", "render")
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]
    probe = json.loads(subprocess.run(
        ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(ep / "out" / "render.mp4")],
        capture_output=True, text=True, check=True).stdout)
    assert [s["codec_type"] for s in probe["streams"]] == ["video"]
    assert float(probe["format"]["duration"]) == pytest.approx(4.0, abs=0.1)


@pytest.mark.slow
def test_charon_real_voice_paces_and_clocks(tmp_path):
    """The real narrator, the real Whisper, a real pause at the real gap between two sentences."""
    try:
        socket.create_connection(("127.0.0.1", 3900), timeout=1).close()
    except OSError:
        pytest.skip("VoiceStudio is not running on 127.0.0.1:3900")
    ep = tmp_path / "ep"
    ep.mkdir()
    (ep / "script.txt").write_text("The camera sees a person. Then the door opens.")
    (ep / "film.json").write_text(json.dumps({
        "channel": "cream", "mode": "full", "frame": [1920, 1080], "voice": {"kind": "charon"}, "music": None,
        "pauses": [{"after_word": 4, "dur": 0.6}],
    }))
    r = cli(ep, "timeline")
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]
    clock.require_fresh(ep, ep / "vo" / "vo.wav")
    words = json.loads((ep / "build" / "words.json").read_text())["words"]
    assert [w["w"] for w in words][:5] == ["The", "camera", "sees", "a", "person."]
    assert words[5]["t0"] - words[4]["t1"] >= 0.6
    assert sf.info(ep / "vo" / "vo.wav").samplerate == 48000
