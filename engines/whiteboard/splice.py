#!/usr/bin/env python3
"""Lay a section over a host video.

    python3 -I splice.py <section dir> <host.mp4> --at <seconds> -o <out.mp4>
    lay(section_dir, host, at, out)

A section is a silent picture (out/render.mp4) made to sit over a host video's continuous voice; the drawing has no
sound. This writes a copy of the host in which the section's
picture replaces the host's for exactly the section's length, and everything else, the sound included, is the host's.

Solves: putting a section into an already-edited host export without touching the host, the host's voice or the host's
length. A section whose render is older than its film, whose film is older than its own sources (art, traced drawings,
scene.js, the skin, the voice and word clock: the check build.py's later steps make), or whose render did not pass its
picture check, is refused.
Does not cover: building the section (build.py ... render), cutting the host, a host whose picture is not
yuv420p/tv/bt709 or whose rate varies, mastering (the host is already mastered), or anything but the first video stream.
Failure mode if misapplied: pointing -o at the host or at the section's render (both refused, by file identity, so a
symlink or hard link does not get past it).

Picture. The window starts on the host frame nearest `at` (half a frame rounds up) and holds one section frame per host frame
for the section's length. The host is decoded and re-encoded whole (libx264, crf 12, yuv420p, tv, bt709, its own frame
rate); a frame outside the window comes back within a high-quality re-encode of itself. A section at another frame rate is
conformed to the host's with ffmpeg's fps filter; a section of another SIZE is refused, never scaled.

Colour. The tags go on with `setparams` inside the filter graph, which labels the frames and changes no pixel. They are NOT
set as bare output options: with ffmpeg 9.0.2 `-colorspace bt709` on untagged frames converts the pixels silently
(measured: luma 229.5 became 220.3). Both inputs are required to be yuv420p, limited range and bt709 (an untagged field
reads as the standard value, the way a player reads it); anything else stops, because the splice cannot know which way a
wrong one was meant to be converted.

Sound. The host's audio streams are copied as they are (no decode, no re-encode), so the voice is bit-for-bit the
host's. A host with no audio gives a copy with no audio.

The output is built in a hidden folder beside it, checked (frame count, length, tags, audio streams) and only then moved
into place; a failed run leaves nothing behind.
"""
import argparse
import json
import math
import os
import subprocess
import sys
import tempfile
from fractions import Fraction
from pathlib import Path

ENGINE = Path(__file__).resolve().parent
sys.path.append(str(ENGINE))
import build as _build    # noqa: E402  the same source checks the build's later steps use
import render_stamp    # noqa: E402

CRF, PRESET = 12, "medium"
TAGS = "range=tv:colorspace=bt709:color_primaries=bt709:color_trc=bt709"
RATE_TOLERANCE = Fraction(1, 1000)       # r_frame_rate against avg_frame_rate: a host further apart than this is variable rate
HOUSE_FIX = ("re-export it as yuv420p, limited range (tv), BT.709, for example with "
             "ffmpeg -i <file> -vf scale=out_range=tv:out_color_matrix=bt709 -pix_fmt yuv420p -color_range tv -colorspace bt709 "
             "-color_primaries bt709 -color_trc bt709 <fixed.mp4>")


def _t(seconds) -> str:
    return f"{float(seconds):.3f}"


def _s(seconds) -> str:
    return f"{_t(seconds)} s"


def _run(cmd, what: str, fix: str):
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(f"splice: {what} (exit {r.returncode}: {r.stderr.strip()[-300:]}). Fix: {fix}")
    return r


def _probe(path: Path, what: str) -> dict:
    if not path.is_file():
        raise SystemExit(f"splice: {what} {path} does not exist. Fix: check the path.")
    r = subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_streams", "-show_format", "-count_packets", str(path)],
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(f"splice: ffprobe could not read {what} {path} ({r.stderr.strip()[-200:]}). Fix: check it plays with `ffplay {path}`.")
    return json.loads(r.stdout)


def _streams(info: dict, kind: str) -> list:
    return [s for s in info["streams"] if s["codec_type"] == kind]


def _same_file(a: Path, b: Path) -> bool:
    if a.resolve() == b.resolve():
        return True
    return a.exists() and b.exists() and os.path.samefile(a, b)


# ---------------------------------------------------------------- checking the inputs

def _video(info: dict, who: str, path: Path) -> dict:
    """The first video stream, after the checks that make frame arithmetic and colour trustworthy: constant rate, standard colour."""
    found = _streams(info, "video")
    if not found:
        raise SystemExit(f"splice: {who} {path} has no picture. Fix: pass a video file.")
    v = found[0]
    try:
        avg, real = Fraction(v["avg_frame_rate"]), Fraction(v["r_frame_rate"])
    except (KeyError, ValueError, ZeroDivisionError):
        raise SystemExit(f"splice: {who} {path} reports no frame rate (avg {v.get('avg_frame_rate')}, real {v.get('r_frame_rate')}). Fix: re-export it with a constant frame rate.")
    if avg <= 0 or abs(avg - real) > real * RATE_TOLERANCE:
        raise SystemExit(
            f"splice: {who} {path} is variable frame rate ({float(real):.3f} fps real, {float(avg):.3f} fps average), so a frame's number does not give its time "
            "and the window would land off the voice. Fix: re-export it at a constant frame rate, for example ffmpeg -i <file> -vf fps=30 -c:a copy <fixed.mp4>."
        )
    bad = []
    if v.get("pix_fmt") != "yuv420p":
        bad.append(f"pixel format {v.get('pix_fmt')} (needs yuv420p)")
    if v.get("color_range") in ("pc", "jpeg"):
        bad.append("full-range (needs tv, limited)")
    elif v.get("color_range") not in (None, "unknown", "tv", "mpeg"):
        bad.append(f"range {v.get('color_range')} (needs tv)")
    for key, label in (("color_space", "matrix"), ("color_primaries", "primaries"), ("color_transfer", "transfer")):
        if v.get(key) not in (None, "unknown", "bt709"):
            bad.append(f"{label} {v[key]} (needs bt709)")
    if bad:
        raise SystemExit(f"splice: {who} {path} is {', '.join(bad)}. That would read as crushed blacks or shifted colour once spliced, and nothing would error. Fix: {HOUSE_FIX}.")
    v["_rate"] = avg
    return v


def _audio(info: dict, picture: dict, host: Path) -> list:
    """The host's audio streams, which are copied as they are; each must start with the picture so the copy stays in sync."""
    found = _streams(info, "audio")
    for a in found:
        apart = abs(float(picture.get("start_time", 0)) - float(a.get("start_time", 0)))
        if apart > 0.5 / float(picture["_rate"]):
            raise SystemExit(
                f"splice: the host's picture starts at {_s(picture.get('start_time', 0))} and its audio at {_s(a.get('start_time', 0))}, {_s(apart)} apart, so which frame is "
                "which sample is not clear. Fix: re-export the host so the picture and the voice both start at 0."
            )
    return found


def _require_current(section: Path, render: Path):
    """The section's picture was built from its current film, and the picture is the one that passed its check."""
    built = section / "build" / "film.ok"
    build = f"python3 -I {ENGINE / 'build.py'} {section}"
    if not built.is_file():
        raise SystemExit(f"splice: {section} has no build/film.ok, so its film has not finished since its inputs last changed, or its checks failed. Fix: {build} film render.")
    try:                                   # art, scene.js, the skin, the voice and the clock all still match the film
        _build.require_film(section)
    except SystemExit as e:
        raise SystemExit(f"splice: {section} is not the section its render was made from. {e} Then {build} render.") from None
    if render.stat().st_mtime < built.stat().st_mtime:
        raise SystemExit(f"splice: {render} is older than the section's film, so it no longer matches it. Fix: {build} render.")
    wrong = render_stamp.problem(section)
    if wrong:
        raise SystemExit(f"splice: {wrong}. Fix: run the `render` step again, which checks the picture and records it: {build} render.")


# ---------------------------------------------------------------- the splice

def lay(section_dir, host, at, out) -> None:
    """Write `out`: `host` with the section's picture from the host frame nearest `at` seconds; the host's sound is kept."""
    section_dir, host, out = Path(section_dir), Path(host), Path(out)
    render = section_dir / "out" / "render.mp4"

    if not render.is_file():
        raise SystemExit(f"splice: {section_dir} has no out/render.mp4, so the section is not built. "
                         f"Fix: python3 -I {ENGINE / 'build.py'} {section_dir} render (its film.json needs \"mode\": \"section\").")
    _require_current(section_dir, render)
    for what, path in (("the host", host), ("the section's render.mp4", render)):
        if _same_file(out, path):
            raise SystemExit(f"splice: -o points at {what} ({path}), and writing there would destroy it. Fix: give -o a new file; the splice writes a copy and never changes its inputs.")
    if out.suffix.lower() != ".mp4":
        raise SystemExit(f"splice: -o {out} is not an .mp4, and the file written is an mp4. Fix: name the output with a .mp4 ending.")
    if not math.isfinite(at) or at < 0:
        raise SystemExit(f"splice: --at {at} is not a time in the host. Fix: give --at as seconds from the start of the host, 0 or more.")

    host_info, section_info = _probe(host, "the host"), _probe(render, "the section's render.mp4")
    hv, sv = _video(host_info, "the host", host), _video(section_info, "the section's render.mp4", render)
    ha = _audio(host_info, hv, host)
    if (hv["width"], hv["height"]) != (sv["width"], sv["height"]):
        raise SystemExit(
            f"splice: the section is {sv['width']}x{sv['height']} and the host is {hv['width']}x{hv['height']}. The splice never scales a picture. "
            f"Fix: set \"frame\": [{hv['width']}, {hv['height']}] in the section's film.json and run python3 -I {ENGINE / 'build.py'} {section_dir} timeline film render."
        )

    fps = hv["_rate"]                                              # host frames per second, exact
    host_frames, section_frames = int(hv["nb_read_packets"]), int(sv["nb_read_packets"])
    k = math.floor(Fraction(section_frames) / sv["_rate"] * fps + Fraction(1, 2))      # the section's length in host frames
    n0 = math.floor(Fraction(at) * fps + Fraction(1, 2))                                # the host frame nearest `at`
    start = Fraction(n0) / fps                                     # seconds: where the window begins
    window = Fraction(k) / fps
    if k < 1:
        raise SystemExit(f"splice: the section's render.mp4 has {section_frames} frames, which is under one host frame. Fix: build the section again: python3 -I {ENGINE / 'build.py'} {section_dir} render.")
    host_len = Fraction(host_frames) / fps
    if n0 + k > host_frames:
        latest = (host_frames - k) / fps
        if k > host_frames:
            why = f"the section ({_s(window)}) is longer than the whole host ({_s(host_len)})"
            fix = "use a longer host or build a shorter section"
        elif n0 >= host_frames:
            why = f"--at {at:g} is past the end of the host ({_s(host_len)}); the section runs {_s(window)}"
            fix = f"use --at {_t(latest)} or earlier"
        else:
            why = f"the section runs {_s(window)} from {_s(start)}, so it ends at {_s(start + window)}, after the host's end at {_s(host_len)}"
            fix = f"use --at {_t(latest)} or earlier (the host's length minus the section's), or build a shorter section"
        raise SystemExit(f"splice: {why}. Fix: {fix}.")

    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".splice-", dir=out.parent) as work:
        made = Path(work) / "out.mp4"
        fn, fd = fps.numerator, fps.denominator
        graph = (
            f"[0:v:0]format=yuv420p,setparams={TAGS},setpts=round(N*{fd}/({fn}*TB))[h];"
            f"[1:v:0]format=yuv420p,setparams={TAGS},fps={fn}/{fd},tpad=stop=3:stop_mode=clone,trim=end_frame={k},setpts=round((N+{n0})*{fd}/({fn}*TB))[s];"
            f"[h][s]overlay=x=0:y=0:eof_action=pass:format=yuv420:enable='between(n,{n0},{n0 + k - 1})',setparams={TAGS}[v]"
        )
        _run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-i", host, "-i", render, "-filter_complex", graph,
              "-map", "[v]", "-map", "0:a?",
              "-c:v", "libx264", "-preset", PRESET, "-crf", CRF, "-pix_fmt", "yuv420p",
              "-color_range", "tv", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-fps_mode", "passthrough",
              "-c:a", "copy", "-movflags", "+faststart", "-f", "mp4", made],
             "ffmpeg could not write the spliced video", "read the error; check the host and the section play, and that the disk has room")

        _verify(made, host_info, hv, ha, host_frames)
        os.replace(made, out)

    print(f"splice: {k} frames ({_s(window)}) of {section_dir.name} over host frames {n0} to {n0 + k - 1}, from {_s(start)} "
          f"(--at {at:g} snapped to the nearest host frame); host audio copied as it is; wrote {out}")


def _verify(made: Path, host_info: dict, hv: dict, ha: list, host_frames: int) -> None:
    """The finished file against the host: same frames, same length, standard colour, the same audio streams. Stops if not; the temp is deleted."""
    info = _probe(made, "the spliced file")
    v, audio = _streams(info, "video")[0], _streams(info, "audio")
    frame = float(1 / hv["_rate"])
    wrong = []
    if int(v["nb_read_packets"]) != host_frames:
        wrong.append(f"{v['nb_read_packets']} frames against the host's {host_frames}")
    drift = abs(float(info["format"]["duration"]) - float(host_info["format"]["duration"]))
    if drift > frame:
        wrong.append(f"{_s(drift)} longer or shorter than the host (one frame is {_s(frame)})")
    if (v.get("pix_fmt"), v.get("color_range"), v.get("color_space"), v.get("color_primaries"), v.get("color_transfer")) != ("yuv420p", "tv", "bt709", "bt709", "bt709"):
        wrong.append(f"colour fields {v.get('pix_fmt')}/{v.get('color_range')}/{v.get('color_space')}/{v.get('color_primaries')}/{v.get('color_transfer')}")
    shape = lambda streams: [(a.get("codec_name"), a.get("sample_rate"), a.get("channels")) for a in streams]
    if shape(audio) != shape(ha):
        wrong.append(f"audio {shape(audio)} against the host's {shape(ha)}")
    if wrong:
        raise SystemExit(f"splice: the finished file is not the host's shape: {'; '.join(wrong)}. Nothing was written to -o. "
                         "Fix: run it again; if it repeats, check the host and the section with ffprobe and report the numbers above.")


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="splice.py", description="Lay a section's silent picture (out/render.mp4) over a host video; the host is never changed.")
    ap.add_argument("section", help="a built section folder: out/render.mp4 inside it")
    ap.add_argument("host", help="the host video (mp4), left untouched")
    ap.add_argument("--at", type=float, required=True, help="seconds into the host where the section begins, snapped to the nearest host frame")
    ap.add_argument("-o", "--out", required=True, help="the copy to write (.mp4); never the host and never a section file")
    a = ap.parse_args(argv)
    lay(Path(a.section), Path(a.host), a.at, Path(a.out))


if __name__ == "__main__":
    main()
