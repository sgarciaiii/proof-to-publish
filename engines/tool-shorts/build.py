#!/usr/bin/env python3
"""One tool-Short, end to end. Run from anywhere:

    python3 -I build.py <short dir> <step> [<step> ...]

Needs: a Short folder holding plan.py (start from examples/hello), the satire engine at ../satire, Python 3.9+ with
numpy, soundfile and scipy, ffmpeg, and Node (npx) for check/sheet/render (ImageMagick for sheet). Narration: your own
recording, one file per line (NARRATOR = {"takes": "takes/"} in plan.py; the `takes` step lists them), or the
VoiceStudio app running locally.

steps (in order; `all` = timeline film check):
    takes      takes/lines.txt: the file name and words for every narrator line, plus the takes still missing
    timeline   narrator lines (your takes, or VoiceStudio's with a cache) -> beats.json, vo/vo.wav, captions.srt
    film       beats.json -> film/index.html (1080x1920, this engine's look)
    check      npx hyperframes check
    sheet      one real frame per shot -> out/sheet.jpg
    music      the bed from plan.py's MUSIC (your file, MusicGen, or none) -> film/assets/music/bed.wav
    render     film -> out/render.mp4
    mix        narration + ducked bed + effects -> out/mix.wav
    master     out/render.mp4 + out/mix.wav -> out/final.mp4 at -14 LUFS

The narrator, timeline, music, mix and master are the satire engine's own modules (../satire), imported unchanged.
"""
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SATIRE = HERE.parent / "satire"
sys.path.insert(0, str(HERE))
sys.path.insert(1, str(SATIRE))
HF = "hyperframes@0.8.185"


def plan_of(ep):
    spec = importlib.util.spec_from_file_location("plan", ep / "plan.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def run(cmd, cwd=None):
    print("$", " ".join(map(str, cmd)), flush=True)
    subprocess.run(cmd, cwd=cwd, check=True)


def sheet(ep):
    data = json.loads((ep / "beats.json").read_text())
    marks = [round(b["t0"] + 0.8 * (b["t1"] - b["t0"]), 2) for b in data["beats"]]
    frames = ep / "out" / "frames"
    frames.mkdir(parents=True, exist_ok=True)
    run(["npx", "--yes", HF, "snapshot", "--at", ",".join(f"{t:g}" for t in marks), "--keep", "--no-end", "--describe", "false",
         "-o", str(frames)], cwd=ep / "film")
    args = []
    for b, t in zip(data["beats"], marks):
        f = frames / f"at-{t:g}s.png"
        if f.exists():
            args += ["-label", f'{b["beat"]:02d} {b["key"]}  {t:.2f}s', str(f)]
    tile, geo = ("5x", "400x225+6+6") if getattr(plan_of(ep), "WIDE", False) else ("7x", "270x480+6+6")
    from sheet import font_args                    # the satire engine's sheet.py (MONTAGE_FONT overrides the font)
    run(["montage", *args, "-tile", tile, "-geometry", geo, *font_args(),
         "-pointsize", "16", "-fill", "#eee", "-background", "#111", str(ep / "out" / "sheet.jpg")])


def need(path, hint):
    if not path.exists():
        raise SystemExit(f"{path} is missing: {hint}.")


def main():
    args = sys.argv[1:]
    if not args or args[0] in ("-h", "--help"):
        print(__doc__)
        raise SystemExit(0 if args else 2)
    ep, steps = Path(args[0]).resolve(), args[1:]
    need(ep / "plan.py", f"{ep} is not a Short folder (it needs a plan.py; start from examples/hello)")
    if not steps:
        raise SystemExit(f"Name at least one step. {__doc__}")
    if steps == ["all"]:
        steps = ["timeline", "film", "check"]
    out = ep / "out"
    out.mkdir(exist_ok=True)
    beats = ep / "beats.json"
    for st in steps:
        if st == "takes":
            import timeline
            timeline.write_takes_list(ep)
        elif st == "timeline":
            import timeline
            timeline.build(ep)
        elif st == "film":
            need(beats, "run timeline first")
            if getattr(plan_of(ep), "WIDE", False):       # a long-form opts in; every vertical Short takes the else
                import film_wide as film
            else:
                import film
            film.build(ep, getattr(plan_of(ep), "WATERMARK", ""))
        elif st == "check":
            need(ep / "film" / "index.html", "run film first")
            run(["npx", "--yes", HF, "check"], cwd=ep / "film")
        elif st == "sheet":
            need(ep / "film" / "index.html", "run timeline and film first")
            sheet(ep)
        elif st == "music":
            need(beats, "run timeline first")
            import music
            music.build(ep, getattr(plan_of(ep), "MUSIC", None), json.loads(beats.read_text())["dur"])
        elif st == "render":
            need(ep / "film" / "index.html", "run timeline and film first")
            run(["npx", "--yes", HF, "render", "-o", str(out / "render.mp4"), "--quality", "delivery"], cwd=ep / "film")
        elif st == "mix":
            need(beats, "run timeline first")
            import mix
            mix.build(ep)
        elif st == "master":
            need(out / "render.mp4", "run render first")
            need(out / "mix.wav", "run mix first")
            run(["bash", str(SATIRE / "master.sh"), str(out / "render.mp4"), str(out / "mix.wav"), str(out / "final.mp4")], cwd=ep)
        else:
            raise SystemExit(f"unknown step {st!r}. {__doc__}")


if __name__ == "__main__":
    main()
