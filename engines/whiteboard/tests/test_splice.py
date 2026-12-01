"""Splice tests. Every fixture is made by ffmpeg in a temp folder, so nothing here needs an external drive or the network.

The host is a 6 s, 30 fps, 160x96 clip whose luma saw-tooths 30 frames long over a fixed orange-ish chroma, with a 440 Hz
tone; the section is a 2 s silent clip with another luma pattern over a fixed purple-ish chroma (the drawing has no sound).
The instruments are numbers read back off the decoded files: raw yuv420p planes for the picture (a
one-frame slip reads 32 dB PSNR on these clips, a correct frame reads 54+), and a per-packet hash of the audio, which must be
the host's byte for byte, since the splice copies it.

Tolerance:
  PICTURE_DB    a frame that should equal a source frame reads at least this PSNR on luma. Measured 54.5 to 68.7 dB for a
                crf 12 re-encode; a one-frame slip reads 32 dB.
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
from types import SimpleNamespace

import numpy as np
import pytest
import soundfile as sf

import mix
import render_stamp
import splice
from conftest import ENGINE

W, H, FPS = 160, 96, 30
HOST_S, SECTION_S, AT = 6.0, 2.0, 2.0            # the section lands on host frames 60 to 119
PICTURE_DB = 45.0
TAGS = "range=tv:colorspace=bt709:color_primaries=bt709:color_trc=bt709"


# ---------------------------------------------------------------- fixtures made by ffmpeg

def ff(*args):
    r = subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", *map(str, args)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return r


def picture(seconds, fps, size, luma, cb, cr, tags=TAGS, fmt="yuv420p"):
    w, h = size
    tagging = f",setparams={tags}" if tags else ""
    return f"color=c=black:s={w}x{h}:r={fps}:d={seconds},format=yuv420p,geq=lum='{luma}':cb={cb}:cr={cr}{tagging},format={fmt}"


def make_host(path, *, seconds=HOST_S, fps=FPS, size=(W, H), rate=48000, channels=2, audio=True, tags=TAGS, fmt="yuv420p", extra_audio=0):
    path.parent.mkdir(parents=True, exist_ok=True)
    args = ["-f", "lavfi", "-i", picture(seconds, fps, size, "40+6*mod(N,30)+8*sin(X/6)", 110, 160, tags, fmt)]
    if audio:
        args += ["-f", "lavfi", "-i", f"sine=frequency=440:sample_rate={rate}:duration={seconds}", "-map", "0:v", "-map", "1:a"]
        args += ["-map", "1:a"] * extra_audio
        args += ["-ac", channels, "-c:a", "aac", "-b:a", "192k"]
    else:
        args += ["-an"]
    ff(*args, "-c:v", "libx264", "-preset", "veryfast", "-crf", 12, "-pix_fmt", fmt, "-movflags", "+faststart", path)
    return path


def make_section(folder, *, seconds=SECTION_S, fps=FPS, size=(W, H), render=True, tags=TAGS):
    out = folder / "out"
    out.mkdir(parents=True, exist_ok=True)
    if render:
        ff("-f", "lavfi", "-i", picture(seconds, fps, size, "230-5*mod(N,40)+8*sin(Y/5)", 190, 90, tags),
           "-c:v", "libx264", "-preset", "veryfast", "-crf", 12, "-pix_fmt", "yuv420p", out / "render.mp4")
    built(folder)
    return folder


def sources(folder):
    """The section's own inputs, as a real section has them: film.json, scene.js, a voice with its word clock, one drawing."""
    import build
    import clock
    (folder / "film.json").write_text(json.dumps({"channel": "chalkboard", "mode": "section", "frame": [W, H],
                                                  "voice": {"kind": "file", "path": "take.mp4", "start": 0, "end": SECTION_S}, "music": None}))
    (folder / "scene.js").write_text("S.marks('m', [[[10, 10], [60, 10]]]);\nS.draw('m', 0.2, 1);\n")
    (folder / "drawings.json").write_text(json.dumps([{"id": "cam", "subject": "A camera", "fill": None, "fill_role": None, "layout": None, "flip": False}]))
    (folder / "art").mkdir(exist_ok=True)
    (folder / "art" / "cam.png").write_bytes(b"png")
    (folder / "vo").mkdir(exist_ok=True)
    sf.write(folder / "vo" / "vo.wav", np.zeros(4800, "float32"), 48000)
    (folder / "build" / "traced").mkdir(parents=True, exist_ok=True)
    (folder / "build" / "traced" / "cam.json").write_text("{}")
    clock.write(folder, [{"w": "hi", "t0": 0.1, "t1": 0.3}], clock.hash_wav(folder / "vo" / "vo.wav"), inputs=build.clock_inputs(folder))
    old = (folder / "build" / "film.ok").stat().st_mtime - 10 if (folder / "build" / "film.ok").is_file() else None
    if old is None:
        import time
        old = time.time() - 10
    for p in [folder / "film.json", folder / "scene.js", folder / "drawings.json", folder / "art" / "cam.png", folder / "vo" / "vo.wav",
              folder / "build" / "words.json", folder / "build" / "traced" / "cam.json"]:
        os.utime(p, (old, old))
    os.utime(folder / "build" / "traced" / "cam.json", (old + 1, old + 1))   # traced after its art, as the trace step leaves it


def built(folder):
    """What a real build leaves behind: sources, then the film's stamp, then its outputs, and the render's picture check on file."""
    (folder / "build").mkdir(exist_ok=True)
    sources(folder)
    (folder / "build" / "film.ok").touch()
    made = (folder / "build" / "film.ok").stat().st_mtime + 5
    if (folder / "out" / "render.mp4").is_file():
        render_stamp.write(folder)
    if (folder / "out" / "render.mp4").is_file():
        os.utime(folder / "out" / "render.mp4", (made, made))


# ---------------------------------------------------------------- instruments

def probe(path, packets=True):
    cmd = ["ffprobe", "-v", "error", "-print_format", "json", "-show_streams", "-show_format"]
    r = subprocess.run(cmd + (["-count_packets"] if packets else []) + [str(path)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def stream(info, kind):
    return next(s for s in info["streams"] if s["codec_type"] == kind)


def frames(path, size=(W, H)):
    """Every decoded frame as raw yuv420p, shape (n, w*h*3/2)."""
    w, h = size
    r = subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-i", str(path), "-f", "rawvideo", "-pix_fmt", "yuv420p", "-"], capture_output=True)
    assert r.returncode == 0, r.stderr
    return np.frombuffer(r.stdout, np.uint8).reshape(-1, w * h * 3 // 2)


def chroma_u(frame, size=(W, H)):
    w, h = size
    return float(frame[w * h:w * h + w * h // 4].mean())


def is_section(frame):
    return chroma_u(frame) > 150                 # the host's U is about 113, the section's 135 to 190 after its own encode


def psnr(a, b, size=(W, H)):
    n = size[0] * size[1]
    mse = np.mean((a[:n].astype(np.float64) - b[:n].astype(np.float64)) ** 2)
    return 99.0 if mse == 0 else 10 * np.log10(255 ** 2 / mse)


def audio_packets(path):
    """Every audio packet of every audio stream as (stream, size, md5), from ffmpeg's framemd5 with the streams copied."""
    r = subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-i", str(path), "-map", "0:a?", "-c", "copy", "-f", "framemd5", "-"],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    rows = [line.split(",") for line in r.stdout.splitlines() if line and not line.startswith("#")]
    return [(int(f[0]), int(f[4]), f[5].strip()) for f in rows]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def refused(call, *words):
    """Runs `call`, expects SystemExit, and returns its message after checking it carries a fix and the given words."""
    with pytest.raises(SystemExit) as e:
        call()
    msg = str(e.value)
    assert "Fix:" in msg, f"no fix named: {msg}"
    for w in words:
        assert w in msg, f"{w!r} not in: {msg}"
    return msg


# ---------------------------------------------------------------- the spliced file everything below reads

@pytest.fixture(scope="module")
def world(tmp_path_factory):
    root = tmp_path_factory.mktemp("splice")
    host = make_host(root / "hostdir" / "host.mp4")
    section = make_section(root / "section")
    before = SimpleNamespace(hash=sha(host), listing=sorted(os.listdir(host.parent)), mtime=host.stat().st_mtime_ns)
    out = root / "made" / "spliced.mp4"
    splice.lay(section, host, AT, out)
    return SimpleNamespace(root=root, host=host, section=section, out=out, before=before, n0=int(round(AT * FPS)), k=int(SECTION_S * FPS))


def test_host_file_untouched(world):
    assert sha(world.host) == world.before.hash
    assert world.host.stat().st_mtime_ns == world.before.mtime
    assert sorted(os.listdir(world.host.parent)) == world.before.listing, "something was written beside the host"


def test_length_unchanged(world):
    host, out = probe(world.host), probe(world.out)
    assert int(stream(out, "video")["nb_read_packets"]) == int(stream(host, "video")["nb_read_packets"]) == 180
    one_frame = 1 / FPS
    assert abs(float(out["format"]["duration"]) - float(host["format"]["duration"])) <= one_frame
    assert abs(float(stream(out, "video")["duration"]) - float(stream(host, "video")["duration"])) <= one_frame
    assert stream(out, "video")["r_frame_rate"] == stream(out, "video")["avg_frame_rate"] == "30/1"


def test_picture_replaced_only_in_window(world):
    out, host, sect = frames(world.out), frames(world.host), frames(world.section / "out" / "render.mp4")
    n0, k = world.n0, world.k
    assert len(out) == len(host) == 180 and len(sect) == k
    for i in range(len(out)):
        if n0 <= i < n0 + k:
            assert is_section(out[i]), f"frame {i} is inside the window and is not the section's"
            assert psnr(out[i], sect[i - n0]) >= PICTURE_DB, f"frame {i} is not section frame {i - n0}"
        else:
            assert not is_section(out[i]), f"frame {i} is outside the window and shows the section"
            assert psnr(out[i], host[i]) >= PICTURE_DB, f"frame {i} is not host frame {i}"


def test_colour_fields_are_the_house_ones(world):
    v = stream(probe(world.out, packets=False), "video")
    assert (v["pix_fmt"], v["color_range"], v["color_space"], v["color_primaries"], v["color_transfer"]) == ("yuv420p", "tv", "bt709", "bt709", "bt709")
    assert v["codec_name"] == "h264"


def test_untagged_inputs_are_labelled_not_converted(world, tmp_path):
    """The silent failure: ffmpeg 9.0.2 turns `-colorspace bt709` on untagged frames into a pixel conversion (luma 229.5 -> 220.3).
    A host and a section with no colour tags at all must come out tagged the house way with their pixels where they were."""
    host = make_host(tmp_path / "h" / "host.mp4", tags=None)
    folder = make_section(tmp_path / "s", tags=None)
    assert stream(probe(host, packets=False), "video").get("color_space", "unknown") == "unknown", "the fixture host is tagged"
    assert stream(probe(folder / "out" / "render.mp4", packets=False), "video").get("color_space", "unknown") == "unknown", "the fixture section is tagged"
    out = tmp_path / "o.mp4"
    splice.lay(folder, host, AT, out)
    v = stream(probe(out, packets=False), "video")
    assert (v["color_range"], v["color_space"], v["color_primaries"], v["color_transfer"]) == ("tv", "bt709", "bt709", "bt709")
    o, h, sect = frames(out), frames(host), frames(folder / "out" / "render.mp4")
    for i in (0, 59, 120, 179):
        assert psnr(o[i], h[i]) >= PICTURE_DB, f"host frame {i} was converted"
    for i in (60, 90, 119):
        assert psnr(o[i], sect[i - 60]) >= PICTURE_DB, f"section frame {i - 60} was converted"
    assert abs(chroma_u(o[0]) - chroma_u(h[0])) < 1 and abs(chroma_u(o[90]) - chroma_u(sect[30])) < 1


def test_host_audio_is_copied_byte_for_byte(world):
    """The drawing is silent, so nothing is added: the host's voice is not decoded, mixed or re-encoded."""
    host, out = audio_packets(world.host), audio_packets(world.out)
    assert len(host) > 200 and out == host


def test_loudness_within_half_lu_of_host(world):
    assert abs(mix.lufs(world.out) - mix.lufs(world.host)) <= 0.5


def test_sample_rate_and_channels_kept(world):
    a = stream(probe(world.out, packets=False), "audio")
    assert (a["sample_rate"], a["channels"], a["codec_name"]) == ("48000", 2, "aac")


# ---------------------------------------------------------------- where the window starts

@pytest.mark.parametrize("at, first", [(2.0, 60), (2.01, 60), (1.99, 60), (2.02, 61), (2.04, 61), (0.0, 0), (0.016, 0), (0.018, 1)])
def test_window_starts_on_the_host_frame_nearest_at(world, tmp_path, at, first):
    out = tmp_path / "o.mp4"
    splice.lay(world.section, world.host, at, out)
    found = [i for i, f in enumerate(frames(out)) if is_section(f)]
    assert found == list(range(first, first + world.k))


def test_window_can_touch_the_end_of_the_host(world, tmp_path):
    out = tmp_path / "o.mp4"
    splice.lay(world.section, world.host, HOST_S - SECTION_S, out)
    found = [i for i, f in enumerate(frames(out)) if is_section(f)]
    assert found == list(range(120, 180))


# ---------------------------------------------------------------- stops, each with cause and fix

def stale_section(world, tmp_path, name="stale"):
    folder = tmp_path / name
    shutil.copytree(world.section, folder)
    built(folder)
    return folder


def test_a_render_older_than_the_film_is_refused(world, tmp_path):
    folder = stale_section(world, tmp_path)
    t = (folder / "build" / "film.ok").stat().st_mtime - 5
    os.utime(folder / "out" / "render.mp4", (t, t))
    refused(lambda: splice.lay(folder, world.host, AT, tmp_path / "o.mp4"), "render.mp4", "older", "render")


def later(path, folder):
    """Marks a file as edited after the section's film was built."""
    t = (folder / "build" / "film.ok").stat().st_mtime + 20
    os.utime(path, (t, t))


def test_a_section_whose_scene_changed_after_its_film_is_refused(world, tmp_path):
    folder = stale_section(world, tmp_path)
    later(folder / "scene.js", folder)
    refused(lambda: splice.lay(folder, world.host, AT, tmp_path / "o.mp4"), "scene.js", "`film` step", "render")


def test_a_section_whose_art_changed_after_its_trace_is_refused(world, tmp_path):
    folder = stale_section(world, tmp_path)
    later(folder / "art" / "cam.png", folder)
    refused(lambda: splice.lay(folder, world.host, AT, tmp_path / "o.mp4"), "cam.png", "`trace` step")


def test_a_section_whose_skin_changed_after_its_film_is_refused(world, tmp_path, monkeypatch):
    import skin
    folder = stale_section(world, tmp_path)
    skins = tmp_path / "skins"
    shutil.copytree(skin.SKINS_DIR, skins)
    monkeypatch.setattr(skin, "SKINS_DIR", skins)
    later(skins / "chalkboard.json", folder)
    refused(lambda: splice.lay(folder, world.host, AT, tmp_path / "o.mp4"), "chalkboard.json", "`film` step")


def test_a_stale_section_stops_the_command_line_too(world, tmp_path):
    folder = stale_section(world, tmp_path)
    later(folder / "scene.js", folder)
    r = subprocess.run([sys.executable, "-I", str(ENGINE / "splice.py"), str(folder), str(world.host), "--at", str(AT), "-o", str(tmp_path / "o.mp4")],
                       capture_output=True, text=True)
    assert r.returncode != 0 and "`film` step" in r.stderr + r.stdout
    assert not (tmp_path / "o.mp4").exists()


def test_a_section_with_no_current_film_is_refused(world, tmp_path):
    folder = stale_section(world, tmp_path)
    (folder / "build" / "film.ok").unlink()
    refused(lambda: splice.lay(folder, world.host, AT, tmp_path / "o.mp4"), "film.ok", "film")


def test_a_swapped_render_is_refused(world, tmp_path):
    folder = stale_section(world, tmp_path)
    t = (folder / "out" / "render.mp4").stat().st_mtime
    with open(folder / "out" / "render.mp4", "ab") as f:
        f.write(b"\0")
    os.utime(folder / "out" / "render.mp4", (t, t))
    refused(lambda: splice.lay(folder, world.host, AT, tmp_path / "o.mp4"), "render", "`render`")


def test_an_unverified_render_is_refused(world, tmp_path):
    folder = stale_section(world, tmp_path)
    (folder / "out" / "render.ok").unlink()
    refused(lambda: splice.lay(folder, world.host, AT, tmp_path / "o.mp4"), "render", "`render`")


def test_section_longer_than_remaining_host_fails(world, tmp_path):
    out = tmp_path / "made" / "o.mp4"
    msg = refused(lambda: splice.lay(world.section, world.host, 5.0, out), "2.000 s", "6.000 s", "--at")
    assert "4.000" in msg, "the latest workable --at should be named"
    assert not out.exists() and not list(out.parent.glob(".splice*")), "a failed run left something behind"


def test_section_longer_than_the_whole_host_fails(world, tmp_path):
    short = make_host(tmp_path / "short" / "h.mp4", seconds=1.0)
    refused(lambda: splice.lay(world.section, short, 0.0, tmp_path / "o.mp4"), "longer than the whole host")


@pytest.mark.parametrize("at", [-1.0, float("nan"), float("inf"), 6.5])
def test_at_outside_the_host_fails(world, tmp_path, at):
    refused(lambda: splice.lay(world.section, world.host, at, tmp_path / "o.mp4"), "--at")
    assert not (tmp_path / "o.mp4").exists()


def test_a_missing_render_names_the_step(world, tmp_path):
    folder = make_section(tmp_path / "s", render=False)
    msg = refused(lambda: splice.lay(folder, world.host, AT, tmp_path / "o.mp4"), "render.mp4", "render")
    assert "build.py" in msg


def test_scale_mismatch_stops_and_does_not_scale(world, tmp_path):
    folder = make_section(tmp_path / "s", size=(320, 192))
    refused(lambda: splice.lay(folder, world.host, AT, tmp_path / "o.mp4"), "320x192", "160x96", "film.json")
    assert not (tmp_path / "o.mp4").exists()


def test_host_without_audio_gives_a_copy_without_audio(world, tmp_path):
    silent = make_host(tmp_path / "silent" / "h.mp4", audio=False)
    out = tmp_path / "o.mp4"
    splice.lay(world.section, silent, AT, out)
    assert [s["codec_type"] for s in probe(out)["streams"]] == ["video"]
    assert int(stream(probe(out), "video")["nb_read_packets"]) == 180


@pytest.mark.parametrize("kw", [{"channels": 6}, {"extra_audio": 1}, {"rate": 44100, "channels": 1}])
def test_any_host_audio_is_carried_over_as_it_is(world, tmp_path, kw):
    host = make_host(tmp_path / "h" / "h.mp4", **kw)
    out = tmp_path / "o.mp4"
    splice.lay(world.section, host, AT, out)
    shape = lambda path: [(a["sample_rate"], a["channels"], a["codec_name"]) for a in probe(path, packets=False)["streams"] if a["codec_type"] == "audio"]
    assert shape(out) == shape(host)
    assert audio_packets(out) == audio_packets(host)


@pytest.mark.parametrize("kw, word", [
    ({"fmt": "yuvj420p", "tags": "range=pc:colorspace=bt709:color_primaries=bt709:color_trc=bt709"}, "yuvj420p"),
    ({"tags": "range=tv:colorspace=bt470bg:color_primaries=bt709:color_trc=bt709"}, "bt470bg"),
    ({"tags": "range=pc:colorspace=bt709:color_primaries=bt709:color_trc=bt709"}, "full-range"),
])
def test_host_that_is_not_yuv420p_tv_bt709_stops(world, tmp_path, kw, word):
    host = make_host(tmp_path / "h" / "h.mp4", **kw)
    refused(lambda: splice.lay(world.section, host, AT, tmp_path / "o.mp4"), word, "tv", "bt709")


def test_variable_frame_rate_host_stops(world, tmp_path):
    host = tmp_path / "h" / "vfr.mp4"
    host.parent.mkdir()
    ff("-i", world.host, "-vf", "select='lt(mod(n,10),7)'", "-fps_mode", "vfr", "-an", "-c:v", "libx264", "-crf", 12, host)
    info = stream(probe(host, packets=False), "video")
    assert info["r_frame_rate"] != info["avg_frame_rate"], "the fixture is not variable rate"
    refused(lambda: splice.lay(world.section, host, 0.5, tmp_path / "o.mp4"), "variable frame rate")


def test_audio_that_starts_late_stops(world, tmp_path):
    host = tmp_path / "h" / "late.mp4"
    host.parent.mkdir()
    ff("-i", world.host, "-itsoffset", 0.5, "-i", world.host, "-map", "0:v", "-map", "1:a", "-c", "copy", host)
    assert float(stream(probe(host, packets=False), "audio")["start_time"]) > 0.4, "the fixture's audio does not start late"
    refused(lambda: splice.lay(world.section, host, AT, tmp_path / "o.mp4"), "start", "apart")


def test_host_audio_that_ends_before_the_window_is_kept_at_its_own_length(world, tmp_path):
    host = tmp_path / "h" / "short-audio.mp4"
    host.parent.mkdir()
    ff("-f", "lavfi", "-i", picture(6.0, FPS, (W, H), "40+6*mod(N,30)", 110, 160), "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=3",
       "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-crf", 12, "-pix_fmt", "yuv420p", "-c:a", "aac", host)
    out = tmp_path / "o.mp4"
    splice.lay(world.section, host, AT, out)                            # nothing is added, so a window past the audio's end is fine
    assert int(stream(probe(out), "video")["nb_read_packets"]) == 180
    assert abs(float(stream(probe(out), "audio")["duration"]) - 3.0) <= 1 / FPS
    assert audio_packets(out) == audio_packets(host)


@pytest.mark.parametrize("fps", ["25", "30000/1001", "60"])
def test_host_at_other_frame_rates(world, tmp_path, fps):
    """The window is counted in host frames and timed in exact fractions, so a 29.97 host is not a 30 fps host with a rounding error."""
    from fractions import Fraction
    rate = Fraction(fps)
    host = make_host(tmp_path / "h" / "host.mp4", fps=fps)
    out = tmp_path / "o.mp4"
    splice.lay(world.section, host, AT, out)
    hv, ov = stream(probe(host), "video"), stream(probe(out), "video")
    total = int(hv["nb_read_packets"])
    n0, k = round(Fraction(AT) * rate), round(Fraction(SECTION_S) * rate)
    assert ov["nb_read_packets"] == hv["nb_read_packets"] and ov["r_frame_rate"] == ov["avg_frame_rate"] == hv["r_frame_rate"]
    assert [i for i, f in enumerate(frames(out)) if is_section(f)] == list(range(n0, n0 + k)), "the window is not where the host's frames say"
    assert abs(float(probe(out)["format"]["duration"]) - float(probe(host)["format"]["duration"])) <= float(1 / rate)
    assert audio_packets(out) == audio_packets(host)
    assert total >= n0 + k


# ---------------------------------------------------------------- the files it must not write over

def test_refuses_to_write_over_the_host(world, tmp_path):
    host = tmp_path / "h" / "host.mp4"
    host.parent.mkdir()
    shutil.copy(world.host, host)
    link, hard = tmp_path / "link.mp4", tmp_path / "hard.mp4"
    link.symlink_to(host)
    os.link(host, hard)
    before = sha(host)
    for target in (host, link, hard, tmp_path / "h" / ".." / "h" / "host.mp4"):
        refused(lambda: splice.lay(world.section, host, AT, target), "host", "-o")
    assert sha(host) == before


def test_refuses_to_write_over_the_sections_render(world, tmp_path):
    folder = make_section(tmp_path / "s")
    before = sha(folder / "out" / "render.mp4")
    refused(lambda: splice.lay(folder, world.host, AT, folder / "out" / "render.mp4"), "render.mp4", "-o")
    assert sha(folder / "out" / "render.mp4") == before


def test_output_must_be_an_mp4(world, tmp_path):
    refused(lambda: splice.lay(world.section, world.host, AT, tmp_path / "o.mkv"), ".mp4")


def test_output_folder_is_made_when_o_names_one(world, tmp_path):
    out = tmp_path / "new" / "deeper" / "o.mp4"
    splice.lay(world.section, world.host, AT, out)
    assert out.is_file() and not list(out.parent.glob(".splice*"))


def test_existing_output_is_replaced(world, tmp_path):
    out = tmp_path / "o.mp4"
    out.write_bytes(b"old")
    splice.lay(world.section, world.host, AT, out)
    assert int(stream(probe(out), "video")["nb_read_packets"]) == 180


# ---------------------------------------------------------------- other shapes of host and section

def test_section_at_another_frame_rate_is_conformed_to_the_host(world, tmp_path):
    folder = make_section(tmp_path / "s24", fps=24)                    # 48 frames at 24 fps, 2.0 s
    out = tmp_path / "o.mp4"
    splice.lay(folder, world.host, AT, out)
    video = stream(probe(out), "video")
    assert video["r_frame_rate"] == "30/1" and int(video["nb_read_packets"]) == 180
    fs, src = frames(out), frames(folder / "out" / "render.mp4")
    found = [i for i, f in enumerate(fs) if is_section(f)]
    assert found == list(range(60, 120)), "2.0 s of 24 fps picture should fill 60 host frames"
    best = [max(range(len(src)), key=lambda m: psnr(fs[i], src[m])) for i in found]       # which section frame each window frame is
    for j, (i, m) in enumerate(zip(found, best)):
        assert psnr(fs[i], src[m]) >= PICTURE_DB, f"window frame {j} is none of the section's frames"
        assert abs(m - 0.8 * j) <= 1, f"window frame {j} (at {j / 30:.3f} s) shows section frame {m}, which is at {m / 24:.3f} s: the rates were not conformed"
    assert best == sorted(best), "the section's frames came out of order"
    assert best[0] == 0 and best[-1] >= 46, "the section does not run its full length across the window"


# ---------------------------------------------------------------- the command

def test_command_line_runs_under_isolated_python(world, tmp_path):
    out = tmp_path / "cli.mp4"
    cmd = [sys.executable, "-I", str(ENGINE / "splice.py"), str(world.section), str(world.host), "--at", "2.0", "-o", str(out)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert out.is_file() and int(stream(probe(out), "video")["nb_read_packets"]) == 180
    assert "2.000" in r.stdout, "the summary should say where the window starts"


def test_command_line_failure_exits_nonzero_with_cause_and_fix(world, tmp_path):
    cmd = [sys.executable, "-I", str(ENGINE / "splice.py"), str(world.section), str(world.host), "--at", "5.5", "-o", str(tmp_path / "o.mp4")]
    r = subprocess.run(cmd, capture_output=True, text=True)
    assert r.returncode != 0 and "Fix:" in r.stderr and "Traceback" not in r.stderr
