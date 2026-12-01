#!/usr/bin/env python3
"""One whiteboard film, end to end. Run from anywhere:

    python3 -I build.py <film folder> <step> [<step> ...]

steps, normally in this order:
    timeline   the voice -> vo/vo.wav and build/words.json
    art        drawings.json -> art/*.png through Flux; skips images that exist
    trace      art and labels -> build/traced/, under .venv
    film       scene.js -> build/jobs.json, the checks, then film/index.html
    check      the checks again, then npx hyperframes check
    sheet      one real frame per job -> out/sheet.jpg
    music      the satire engine's local MusicGen bed -> film/assets/music/bed.wav, if film.json asks for one
    render     film -> out/render.mp4 (silent picture), then the frames are checked for a blank board
    mix        out/mix.wav: the voice and the ducked bed; full films only (a section is a silent picture over the host)
    captions   out/captions.srt
    master     out/render.mp4 + out/mix.wav -> out/final.mp4 at -14 LUFS; full films only

Solves: one command from a film folder to a finished picture and sound, stopping with cause and fix at the first thing that
is missing, stale or wrong. Does not cover: writing the script or the scene, judging the art, or publishing. Failure mode if
misapplied: re-running only a late step after an early input changed; every step that reads a built input checks it is still
current and stops, rather than draw against old times.

film.json:
    {"channel": "<skin slug>", "mode": "full"|"section", "frame": [1920, 1080],
     "voice": {"kind": "charon"} | {"kind": "file", "path", "start", "end"},
     "music": {"prompt", "seed"} | null, "pauses": [{"after_word", "dur"}]}

`pauses` is optional and refused in section mode: a section runs over the host video's continuous voice. The satire
engine's narrator, music and master (../satire) are reused unchanged, the first two loaded by path; its mix is never
imported. Only `trace` needs .venv.

A file voice's relative path is read from the film folder, then from $WHITEBOARD_MEDIA if that is set (a folder of takes
kept outside the film, e.g. on an external drive). Everything the build writes stays inside the film folder.
"""
import hashlib
import importlib.util
import json
import os
import re
import shlex
import shutil
import socket
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SATIRE = HERE.parent / "satire"
sys.path.insert(0, str(HERE))    # ahead of the stdlib's own module called `trace`
sys.path.insert(1, str(SATIRE))

import art    # noqa: E402
import render_stamp    # noqa: E402
import skin   # noqa: E402

HF = "hyperframes@0.8.185"
VENV_PY = HERE / ".venv" / "bin" / "python"
FRAME_CHECK = HERE.parents[1] / "tools" / "frame-content-check.py"


def _voicestudio_addr():
    """(host, port) of VoiceStudio: $VOICESTUDIO_URL, the same variable the satire narrator reads, default 127.0.0.1:3900."""
    from urllib.parse import urlsplit
    url = urlsplit(os.environ.get("VOICESTUDIO_URL", "http://127.0.0.1:3900"))
    return (url.hostname or "127.0.0.1", url.port or (443 if url.scheme == "https" else 80))


VOICESTUDIO = _voicestudio_addr()

VOICE_SR = 48000
WINDOW_SLACK_S = 0.05    # an extracted window this much shorter than asked ran off the end of the take
OPENING_SLACK_S = 1.0    # the clean board may read as empty until this long after the first job starts: its first strokes take a moment
INK_DIFF = 48            # 0-255; a pixel this far from the board's colour is more than compression noise
INK_MIN_SHARE = 0.0002   # of the frame; about 400 px of 1920x1080


def satire(name):
    """A module of the satire engine (../satire), loaded by path so it cannot be mistaken for one of ours."""
    path = SATIRE / f"{name}.py"
    if not path.is_file():
        raise SystemExit(f"{path} does not exist, and this step reuses the satire engine's {name}.py. Fix: keep engines/satire/ beside engines/whiteboard/.")
    spec = importlib.util.spec_from_file_location(f"satire_{name}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run(cmd, what, fix, cwd=None):
    print("$", " ".join(map(str, cmd)), flush=True)
    env = {k: v for k, v in os.environ.items() if k != "GEMINI_API_KEY"}   # keeps HyperFrames snapshot's optional AI frame captions off
    done = subprocess.run([str(c) for c in cmd], cwd=cwd, env=env)
    if done.returncode != 0:
        raise SystemExit(f"{what} (exit {done.returncode}). Fix: {fix}")


def hf(*args, what, fix, cwd):
    run(["npx", "--yes", HF, *args], what, fix, cwd=cwd)


# ---------------------------------------------------------------- film.json

def _stop(message, fix):
    raise SystemExit(f"film.json: {message}. Fix: {fix}")


def load_film(ep):
    path = ep / "film.json"
    if not path.is_file():
        raise SystemExit(f"No film.json in {ep}. Fix: write one (see the top of build.py), or point at the film's folder.")
    try:
        f = json.loads(path.read_text())
    except json.JSONDecodeError as e:
        raise SystemExit(f"film.json is not valid JSON ({e}). Fix: correct {path}.")
    if not isinstance(f, dict):
        _stop("it is not an object", "see the top of build.py for its shape")

    channel = f.get("channel")
    if not (isinstance(channel, str) and (skin.SKINS_DIR / f"{channel}.json").is_file()):
        names = ", ".join(sorted(p.stem for p in skin.SKINS_DIR.glob("*.json")))
        _stop(f"unknown channel {channel!r}, which has no skin", f"use one of {names}")
    skin.load(channel)

    if f.get("mode") not in ("full", "section"):
        _stop(f"unknown mode {f.get('mode')!r}", 'use "full" or "section"')

    frame = f.get("frame")
    good = isinstance(frame, list) and len(frame) == 2 and all(isinstance(v, int) and not isinstance(v, bool) and v > 0 and v % 2 == 0 for v in frame)
    if not good:
        _stop(f"frame is {frame!r}, not [width, height] in positive even px", "use [1920, 1080], or [1080, 1920] for a vertical board")

    voice = f.get("voice")
    kind = voice.get("kind") if isinstance(voice, dict) else None
    if kind == "file":
        if not (isinstance(voice.get("path"), str) and voice["path"]):
            _stop("a file voice needs a path", 'add "path": "<the take>"')
        start, end = voice.get("start", 0), voice.get("end")
        number = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)
        if not (number(start) and start >= 0):
            _stop(f"voice start is {start!r}", "use seconds, 0 or more")
        if not (end is None or (number(end) and end > start)):
            _stop(f"voice end is {end!r} with start {start!r}", "use seconds after the start, or null for the rest of the take")
    elif kind != "charon":
        _stop(f"unknown voice kind {kind!r}", 'use {"kind": "charon"} or {"kind": "file", "path", "start", "end"}')

    music = f.get("music")
    if music is not None and not (isinstance(music, dict) and isinstance(music.get("prompt"), str) and isinstance(music.get("seed"), int)):
        _stop(f"music is {music!r}, which needs a text prompt and a whole-number seed", 'use {"prompt": "...", "seed": 7}, or null')
    if music is not None and f["mode"] == "section":
        _stop("a section has music, but the host video carries the only bed", "set music to null")
    if not isinstance(f.get("pauses", []), list):
        _stop(f"pauses is {f['pauses']!r}", 'use a list of {"after_word": <index>, "dur": <seconds>}, or leave it out')
    f["music"], f["pauses"] = music, f.get("pauses", [])
    return f


# ---------------------------------------------------------------- preflights

def preflight_voicestudio(addr=VOICESTUDIO):
    try:
        socket.create_connection(addr, timeout=3).close()
    except OSError as e:
        raise SystemExit(f"VoiceStudio is not answering at {addr[0]}:{addr[1]} ({e}), and the 'charon' voice is generated there. Fix: start VoiceStudio, then run the `timeline` step again; or record the narration yourself and use a file voice ({{'kind': 'file', 'path': ...}}), which needs no VoiceStudio.")


def preflight_npx():
    for tool in ("npx", "node"):
        if not shutil.which(tool):
            raise SystemExit(f"{tool} is not on the PATH, and the film steps run HyperFrames and the timeline through it. Fix: install Node, or run this from a shell that has it.")


def preflight_venv():
    if not VENV_PY.exists():
        raise SystemExit(f"No tracer environment at {VENV_PY}. Fix: cd {HERE} && python3 -m venv .venv && .venv/bin/pip install -r requirements-trace.txt")


def voice_source(ep, voice):
    given = Path(voice["path"]).expanduser()
    tried = [given] if given.is_absolute() else [ep / given]
    media = os.environ.get("WHITEBOARD_MEDIA")
    if media and not given.is_absolute():
        tried.append(Path(media).expanduser() / given)
    for path in tried:
        if path.is_file():
            return path
    where = " or ".join(str(p) for p in tried)
    drive = ""
    if any(p.parts[:2] == ("/", "Volumes") for p in tried):
        drive = " If the take lives on an external drive, mount it first."
    raise SystemExit(f"Voice file not found: {where}.{drive} Fix: correct the path in film.json (relative paths are read from the film folder, then from $WHITEBOARD_MEDIA).")


# ---------------------------------------------------------------- what is current

def _vo(ep):
    return ep / "vo" / "vo.wav"


def _stamp(ep):
    return ep / "build" / "film.ok"


def clock_inputs(ep):
    """Hash of what vo/vo.wav and the word clock are made from: film.json's voice and pauses, and for Charon the script."""
    f = json.loads((ep / "film.json").read_text())
    voice = f.get("voice")
    script = (ep / "script.txt").read_text() if isinstance(voice, dict) and voice.get("kind") == "charon" and (ep / "script.txt").is_file() else None
    made_from = json.dumps({"voice": voice, "pauses": f.get("pauses", []), "script": script}, sort_keys=True)
    return hashlib.sha256(made_from.encode()).hexdigest()


def require_clock(ep):
    if not _vo(ep).is_file():
        raise SystemExit(f"No voice track at {_vo(ep)}. Fix: run the `timeline` step first.")
    import clock
    clock.require_fresh(ep, _vo(ep))
    words = ep / "build" / "words.json"
    if json.loads(words.read_text()).get("inputs") != clock_inputs(ep):
        raise SystemExit(
            f"The word clock is stale: {words} was not made from today's film.json voice block and pauses (and script.txt, for a Charon voice), "
            "so the voice and the cues would not match what those files now say. Fix: run the `timeline` step again.")


def require_traced(ep):
    """Every listed drawing and label has a traced JSON at least as new as what it was traced from."""
    traced = ep / "build" / "traced"
    entries = []
    if (ep / "drawings.json").is_file():
        entries += [(d["id"], [ep / "art" / f"{d['id']}.png", ep / "drawings.json"]) for d in art.load_drawings(ep)]
    if (ep / "labels.json").is_file():
        entries += [(l["id"], [ep / "labels.json"]) for l in art.load_labels(ep)]
    stale = []
    for id, sources in entries:
        target = traced / f"{id}.json"
        if not target.is_file():
            stale.append(f"{id} (never traced)")
            continue
        newer = [s.name for s in sources if s.is_file() and s.stat().st_mtime > target.stat().st_mtime]
        if newer:
            stale.append(f"{id} ({', '.join(newer)} is newer)")
    if stale:
        raise SystemExit(f"build/traced/ is behind its sources, so the film would draw old art: {'; '.join(stale)}. Fix: run the `trace` step, then the `film` step.")


def require_film(ep):
    """The voice still matches the clock, and film/ and build/jobs.json were written from today's inputs."""
    require_clock(ep)
    require_traced(ep)
    stamp = _stamp(ep)
    if not stamp.is_file():
        raise SystemExit(f"No current film in {ep}: the `film` step has not finished since its inputs last changed, or its checks failed. Fix: run the `film` step.")
    channel = json.loads((ep / "film.json").read_text())["channel"]
    sources = [ep / "film.json", ep / "scene.js", ep / "build" / "words.json", skin.SKINS_DIR / f"{channel}.json", *(ep / "build" / "traced").glob("*.json")]
    newer = [s.name for s in sources if s.is_file() and s.stat().st_mtime > stamp.stat().st_mtime]
    if newer:
        raise SystemExit(f"build/jobs.json is stale: {', '.join(newer)} changed after it was compiled, so times and art would not match. Fix: run the `film` step again.")


def _jobs(ep):
    return json.loads((ep / "build" / "jobs.json").read_text())


# ---------------------------------------------------------------- the voice

def sentences(script):
    text = " ".join(script.split())
    return [s.strip() for s in re.findall(r".+?(?:[.!?…]+[\"'”’)\]]*(?=\s|$)|$)", text) if s.strip()]


def charon_voice(ep):
    """The satire engine's narrator, a sentence at a time, laid end to end as vo/vo.wav. Returns the script.
    A film folder holding narrator/ref.wav + narrator/ref.txt reads against that reference instead of the narrator's default."""
    import numpy as np
    import soundfile as sf

    path = ep / "script.txt"
    script = path.read_text() if path.is_file() else ""
    lines = sentences(script)
    if not lines:
        raise SystemExit(f"The Charon voice reads {path}, which is missing or empty. Fix: write the narration there.")
    narrator = satire("narrator")
    ref = ep / "narrator"
    ref = ref if (ref / "ref.wav").is_file() else None
    parts = []
    for n, line in enumerate(lines):
        wav = ep / "vo" / "lines" / f"{n:04d}.wav"
        if ref is None:
            narrator.say(line, wav)
        else:
            narrator.say(line, wav, ref=ref)
        data, sr = sf.read(wav, dtype="int16")
        if sr != VOICE_SR:
            raise SystemExit(f"The narrator wrote {wav} at {sr} Hz, not {VOICE_SR}. Fix: delete vo/lines/ and run the `timeline` step again; if it repeats, check narrator.py.")
        parts.append(data)
    sf.write(_vo(ep), np.concatenate(parts), VOICE_SR, subtype="PCM_16")
    print(f"timeline: {len(lines)} sentences -> {_vo(ep)}", flush=True)
    return script


def file_voice(ep, voice, src):
    """The take's window as vo/vo.wav: 48 kHz mono, level untouched (no loudness or dynamics filter runs here)."""
    start, end = voice.get("start", 0), voice.get("end")
    cmd = ["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-i", src, "-vn", "-ss", f"{start}"]
    if end is not None:
        cmd += ["-t", f"{end - start}"]
    cmd += ["-ac", "1", "-ar", str(VOICE_SR), "-c:a", "pcm_s24le", _vo(ep)]
    run(cmd, f"ffmpeg could not read the voice from {src}", "check that the file plays and holds audio")

    import soundfile as sf
    got = sf.info(_vo(ep)).duration
    if end is not None and got < end - start - WINDOW_SLACK_S:
        raise SystemExit(f"The voice window {start} to {end} s runs past the end of {src} (only {got:.2f} s came out). Fix: correct start and end in film.json.")


# ---------------------------------------------------------------- steps

def step_timeline(ep, f):
    voice = f["voice"]
    if voice["kind"] == "charon":
        preflight_voicestudio()
    else:
        src = voice_source(ep, voice)
    _vo(ep).parent.mkdir(parents=True, exist_ok=True)

    import clock
    import pace
    if voice["kind"] == "charon":
        words = clock.transcribe(_vo(ep), script=charon_voice(ep))
    else:
        file_voice(ep, voice, src)
        words = clock.transcribe(_vo(ep))     # no script: cues bind to what was actually said
    if not words:
        raise SystemExit(f"Whisper heard no words in {_vo(ep)}, so scenes have nothing to cue on. Fix: check the voice track, and the start and end in film.json.")
    words = pace.apply(_vo(ep), words, f["pauses"], _vo(ep), section=f["mode"] == "section")
    clock.write(ep, words, clock.hash_wav(_vo(ep)), inputs=clock_inputs(ep))
    print(f"timeline: {len(words)} words -> {ep / 'build' / 'words.json'}", flush=True)


def step_art(ep, f):
    art.generate(ep)


def step_trace(ep, f):
    preflight_venv()
    art.check_sources(ep)
    run([VENV_PY, "-I", HERE / "art.py", "trace", ep], "The tracer stopped", "act on its message above, regenerate the image with the `art` step if the art is at fault")


def step_film(ep, f):
    preflight_npx()
    require_clock(ep)
    require_traced(ep)
    _stamp(ep).unlink(missing_ok=True)      # from here until the end of this step, no later step may use what is on disk

    import soundfile as sf
    w, h = f["frame"]
    cmd = ["node", HERE / "js" / "timeline.js", ep, "--frame", f"{w}x{h}", "--mode", f["mode"], "--skin", skin.SKINS_DIR / f"{f['channel']}.json"]
    if f["mode"] == "section":
        cmd += ["--dur", f"{sf.info(_vo(ep)).duration:.6f}"]    # a section is exactly its host window: no tail, whatever S.hold says
    run(cmd, "scene.js did not compile", "correct scene.js as the message above says")
    run_checks(ep)

    import film
    bed = ep / "film" / "assets" / "music"
    keep = ep / "build" / "music-keep"
    if f["music"] is not None and bed.is_dir():        # film.build clears its assets; a bed takes minutes to make
        shutil.rmtree(keep, ignore_errors=True)
        shutil.move(bed, keep)
    try:
        film.build(ep)
    finally:
        if keep.is_dir():
            bed.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(keep, bed)
    _stamp(ep).touch()
    print(f"film: {ep / 'film' / 'index.html'}", flush=True)


def run_checks(ep):
    run(["node", HERE / "js" / "checks.js", ep / "build" / "jobs.json"], "The checks found errors, so no film was written",
        "correct scene.js as the ERROR lines above say, then run the `film` step again")


def step_check(ep, f):
    preflight_npx()
    require_film(ep)
    run_checks(ep)
    hf("check", what="hyperframes check failed", fix="read its findings above; a problem in the film is fixed in scene.js or film.py, never in film/index.html", cwd=ep / "film")


def sheet_marks(jobs):
    """([(time, job id)] one per job, the distinct times in order). A job is shown near its end; jobs that land on the same
    10 ms share one snapshot and each still gets its own tile."""
    marks = [(round(job["t0"] + 0.8 * (job["t1"] - job["t0"]), 2), job["id"]) for job in jobs]
    return marks, list(dict.fromkeys(t for t, _ in marks))


def step_sheet(ep, f):
    preflight_npx()
    require_film(ep)
    data = _jobs(ep)
    marks, times = sheet_marks(data["jobs"])
    frames = ep / "out" / "frames"
    if frames.exists():
        shutil.rmtree(frames)
    frames.mkdir(parents=True)
    hf("snapshot", "--at", ",".join(f"{t:g}" for t in times), "--keep", "--no-end", "--describe", "false", "-o", frames,
       what="hyperframes snapshot failed", fix="read the error above; run the `check` step", cwd=ep / "film")
    args = []
    for t, id in marks:
        frame = frames / f"at-{t:g}s.png"
        if not frame.exists():
            raise SystemExit(f"sheet: no frame came back for {id!r} at {t:g} s (looked for {frame}). Fix: run the `sheet` step again; if it repeats, list {frames} to see what hyperframes wrote.")
        args += ["-label", f"{id}  {t:.2f}s", frame]
    w, h = data["frame"]["w"], data["frame"]["h"]
    tile, geometry = ("7x", "270x480+6+6") if h > w else ("5x", "400x225+6+6")
    run(["montage", *args, "-tile", tile, "-geometry", geometry, "-font", HERE / "fonts" / "Inter-Bold.ttf", "-pointsize", "16",
         "-fill", "#eee", "-background", "#111", ep / "out" / "sheet.jpg"], "montage could not build the sheet", "check that ImageMagick is installed (brew install imagemagick)")
    print(f"sheet: {len(marks)} frames -> {ep / 'out' / 'sheet.jpg'}", flush=True)


def step_music(ep, f):
    require_film(ep)
    if f["music"] is None:
        print("music: film.json has no music, nothing to do", flush=True)
        return
    satire("music").build(ep, f["music"], _jobs(ep)["dur"])


def _has_ink(frame_png, board_hex, min_share=INK_MIN_SHARE):
    import numpy as np
    from PIL import Image
    a = np.asarray(Image.open(frame_png).convert("RGB"), np.float32)
    board = np.array([int(board_hex[i:i + 2], 16) for i in (1, 3, 5)], np.float32)
    return float((np.abs(a - board).max(axis=-1) > INK_DIFF).mean()) >= min_share


def verify_picture(ep):
    """HyperFrames exits 0 on a film whose runtime died. Check the encoded pixels; a bad render is moved out of `master`'s reach, and only
    a render that passes gets out/render.ok, which `master` and `splice` require."""
    render_stamp.clear(ep)
    render = ep / "out" / "render.mp4"
    data = _jobs(ep)
    jobs = data["jobs"]
    failed = ep / "out" / "render.failed.mp4"
    kept = f"The bad file is kept at {failed}."
    redo = "run the `film` step again and re-render; if it repeats, run the `check` step, which loads the page and reports what failed"
    cause = f"A failed asset or a runtime error leaves the board blank and still exits 0. Fix: {redo}. {kept}"

    # the clean board before the first job reads as empty on a near-black board, and that opening is by design. Nothing else is.
    cmd = [sys.executable, "-I", str(FRAME_CHECK), str(render)]
    if jobs:
        first = min(j["t0"] for j in jobs) + OPENING_SLACK_S
        cmd += ["--allow", f"0-{first:.2f}"]
        print(f"render: the clean board before the first job, 0 to {first:.2f} s, is allowed to read as empty", flush=True)
    done = subprocess.run(cmd)
    if done.returncode != 0:
        if done.returncode == 2:     # the tool's code for "could not extract frames": the picture was never judged, so nothing says it is bad
            raise SystemExit(
                f"frame-content-check could not read frames from {render} (exit 2, details above), so the picture was never checked. That is not a pass, "
                "and it says nothing about the film: the file is missing or not a file, or unreadable, or Pillow or numpy is not installed for the checker. "
                f"The render is left where it is, UNCHECKED, and `master` and `splice` will refuse it: only this step can clear it. To see what is wrong, run "
                f"`{shlex.join(str(c) for c in cmd)}` yourself. Fix: act on the details above (`pip3 install pillow numpy`; `ffplay` the file), then run the `render` step again.")
        if render.is_file():
            shutil.move(render, failed)
        raise SystemExit(
            f"The render has a run of empty or frozen picture (frame-content-check exit {done.returncode}, run listed above). Two causes look the same to it. "
            "(1) A failed asset or a runtime error leaves the board blank and still exits 0; the run then reaches from the first mark to the end. "
            "(2) On a dark board, a clean board in view for 2 s or more after the opening (the camera on an unmarked patch, or the pen waiting on its next cue) "
            "reads as an empty screen though nothing is broken; the run then sits between two marks, or is a hold of 20 s or more. "
            f"Fix: for (1), {redo}; for (2), start the next mark sooner (an earlier T() cue, or S.then straight after the last one), or put the camera on something already drawn. {kept}")

    # a light board is never "empty" to that tool, so a dead film on a cream board needs its own check: at the last job's end,
    # with the camera on it (cut-by-edge passed), the frame holds ink or the film did not draw.
    marks = [j for j in jobs if j["kind"] != "subscribe"]
    if marks:
        t = min(max(j["t1"] for j in marks), data["dur"] - 0.05)
        shot = ep / "out" / "last-mark.png"
        run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-ss", f"{t:.3f}", "-i", render, "-frames:v", "1", shot],
            "ffmpeg could not read a frame back from the render", "check out/render.mp4 plays")
        ink = _has_ink(shot, data["skin"]["board"])
        shot.unlink()
        if not ink:
            shutil.move(render, failed)
            raise SystemExit(f"The render is a blank board: at {t:.2f} s, when the last drawing has finished, the frame holds no ink. {cause}")
    render_stamp.write(ep)


def step_render(ep, f):
    preflight_npx()
    require_film(ep)
    render = ep / "out" / "render.mp4"
    render_stamp.clear(ep)
    render.unlink(missing_ok=True)
    hf("render", "-o", render, "--quality", "delivery", what="hyperframes render failed", fix="read the error above; run the `check` step", cwd=ep / "film")
    verify_picture(ep)
    print(f"render: {render}", flush=True)


def step_mix(ep, f):
    require_film(ep)
    import mix
    if f["mode"] == "section":
        raise SystemExit("mix: this film is a section, which has no sound of its own: splice.py lays its silent picture over the host, whose audio "
                         "is kept as it is. Fix: drop `mix` from the steps and run splice.py on the rendered section.")
    if f["music"] is not None and not (ep / "film" / "assets" / "music" / "bed.wav").is_file():
        raise SystemExit("film.json asks for music but there is no film/assets/music/bed.wav, so this would mix silently without it. Fix: run the `music` step, or set music to null.")
    mix.full(ep)


def step_captions(ep, f):
    require_clock(ep)
    import captions
    words = json.loads((ep / "build" / "words.json").read_text())["words"]
    captions.write(words, ep / "out" / "captions.srt")
    print(f"captions: {ep / 'out' / 'captions.srt'}", flush=True)


def step_master(ep, f):
    if f["mode"] == "section":
        raise SystemExit("master: this film is a section, which has no master of its own: the host video masters once. Fix: lay out/render.mp4 over the host with splice.py, or set mode to full in film.json.")
    require_film(ep)
    stamp = _stamp(ep).stat().st_mtime
    for name, step in (("render.mp4", "render"), ("mix.wav", "mix")):
        path = ep / "out" / name
        if not path.is_file():
            raise SystemExit(f"master needs {path}, which does not exist. Fix: run the `{step}` step first.")
        if path.stat().st_mtime < stamp:
            raise SystemExit(f"{path} is older than the film, so it no longer matches it. Fix: run the `{step}` step again.")
    wrong = render_stamp.problem(ep)
    if wrong:
        raise SystemExit(f"master: {wrong}. Fix: run the `render` step again, which checks the picture and records it.")
    run(["bash", SATIRE / "master.sh", ep / "out" / "render.mp4", ep / "out" / "mix.wav", ep / "out" / "final.mp4"],
        "master.sh failed", "read the ffmpeg error above", cwd=ep)


STEPS = {
    "timeline": step_timeline, "art": step_art, "trace": step_trace, "film": step_film, "check": step_check, "sheet": step_sheet,
    "music": step_music, "render": step_render, "mix": step_mix, "captions": step_captions, "master": step_master,
}


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] in ("-h", "--help"):
        print("Needs: ffmpeg, Node/npx (HyperFrames) + headless Chrome, faster_whisper; the trace venv (requirements-trace.txt) for `trace`; "
              "optional: VoiceStudio (charon voice), CLOUDFLARE_WORKERS_AI_TOKEN (art), torch + transformers (music). See README.md.\n")
        print(__doc__)
        return
    if len(argv) < 2:
        raise SystemExit(f"usage: python3 -I build.py <film folder> <step> [<step> ...]\nsteps: {' '.join(STEPS)}")
    ep, steps = Path(argv[0]).resolve(), argv[1:]
    unknown = [s for s in steps if s not in STEPS]
    if unknown:
        raise SystemExit(f"Unknown step(s): {', '.join(unknown)}. Fix: use {', '.join(STEPS)}.")
    f = load_film(ep)
    (ep / "out").mkdir(exist_ok=True)
    for name in steps:
        print(f"== {name}", flush=True)
        STEPS[name](ep, f)


if __name__ == "__main__":
    main()
