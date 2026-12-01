#!/usr/bin/env python3
"""One project, end to end. Run from anywhere:

    python3 -I build.py <project dir> <step> [<step> ...]

Needs: a project folder holding plan.py and film/assets/js/scenes.js (start from examples/hello), Python 3.9+ with
numpy, soundfile and scipy, ffmpeg, and Node (npx) for check/sheet/render. Narration: your own recording, one file per
line (NARRATOR = {"takes": "takes/"} in plan.py; the `takes` step lists them), or the VoiceStudio app running locally.

steps (in order; `all` = timeline film check):
    takes      takes/lines.txt: the file name and words for every narrator line, plus the takes still missing
    timeline   narrator lines (your takes, or VoiceStudio's with a cache) -> beats.json, vo/vo.wav, captions.srt
    film       beats.json -> film/index.html
    check      npx hyperframes check (the pinned CLI)
    sheet      a contact sheet of every shot's midpoint -> out/sheet.jpg (plus out/frames/)
    music      the bed from plan.py's MUSIC (your file, MusicGen, or none) -> film/assets/music/bed.wav
    render     film -> out/render.mp4 (picture + narration)
    mix        narration + ducked music + effects -> out/mix.wav
    master     out/render.mp4 + out/mix.wav -> out/final.mp4 at -14 LUFS (linear gain + limiter)

vertical Shorts (each takes the Short's name from the project's shorts.py; see vertical.py):
    vertical <name>   film-v-<name>/index.html (1080x1920 windows onto the same drawings) + hyperframes check
    vsheet <name>     review stills with the Shorts UI zones drawn on -> out/v-<name>/sheet.jpg
    vrender <name>    picture -> out/v-<name>/render.mp4 (2 workers)
    vfinish <name>    audio window + rebased SRT + burned captions -> <library>/shorts/<name>.mp4, plan.json
"""
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

ENGINE = Path(__file__).resolve().parent
sys.path.insert(0, str(ENGINE))
HF = "hyperframes@0.8.185"


def plan_of(ep):
    spec = importlib.util.spec_from_file_location("plan", ep / "plan.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def run(cmd, cwd=None):
    print("$", " ".join(map(str, cmd)), flush=True)
    subprocess.run(cmd, cwd=cwd, check=True)


def need(path, hint):
    if not path.exists():
        raise SystemExit(f"{path} is missing: {hint}.")


def main():
    args = sys.argv[1:]
    if not args or args[0] in ("-h", "--help"):
        print(__doc__)
        raise SystemExit(0 if args else 2)
    ep, steps = Path(args[0]).resolve(), args[1:]
    need(ep / "plan.py", f"{ep} is not a project folder (it needs a plan.py; start from examples/hello)")
    if not steps:
        raise SystemExit(f"Name at least one step. {__doc__}")
    if steps == ["all"]:
        steps = ["timeline", "film", "check"]
    out = ep / "out"
    out.mkdir(exist_ok=True)
    beats = ep / "beats.json"
    it = iter(steps)
    for st in it:
        if st in ("vertical", "vsheet", "vrender", "vfinish"):
            import vertical
            name = next(it, None)
            if name is None:
                raise SystemExit(f"`{st}` needs the Short's name from the project's shorts.py, e.g. `{st} idea`.")
            need(beats, "run timeline first")
            {"vertical": vertical.build, "vsheet": vertical.sheet, "vrender": vertical.render, "vfinish": vertical.finish}[st](ep, name)
        elif st == "takes":
            import timeline
            timeline.write_takes_list(ep)
        elif st == "timeline":
            import timeline
            timeline.build(ep)
        elif st == "film":
            need(beats, "run timeline first")
            import film
            film.build(ep, getattr(plan_of(ep), "CSS", ""))
        elif st == "check":
            need(ep / "film" / "index.html", "run film first")
            run(["npx", "--yes", HF, "check"], cwd=ep / "film")
        elif st == "sheet":
            need(ep / "film" / "index.html", "run timeline and film first")
            import sheet
            sheet.build(ep)
        elif st == "music":
            need(beats, "run timeline first")
            import music
            p = plan_of(ep)
            music.build(ep, getattr(p, "MUSIC", None), json.loads(beats.read_text())["dur"])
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
            run(["bash", str(ENGINE / "master.sh"), str(out / "render.mp4"), str(out / "mix.wav"), str(out / "final.mp4")], cwd=ep)
        else:
            raise SystemExit(f"unknown step {st!r}. {__doc__}")


if __name__ == "__main__":
    main()
