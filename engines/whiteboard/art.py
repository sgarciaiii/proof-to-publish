"""The film's art: drawings.json -> art/*.png through Flux, then art and labels -> build/traced/.

    art.base_prompt(subject, fill=None, layout=None) -> the spec's prompt recipe
    art.generate(ep)                                 -> art/<id>.png for every drawing that lacks one
    art.check_sources(ep)                            -> stops unless the lists are sound and every image exists
    python art.py trace <ep>                         -> build/traced/<id>.json plus masks (runs under .venv)

Solves: turning a film's two lists into traced drawings and labels the timeline can place. Does not cover: judging a
drawing (the skill regenerates a fussy one), recurring characters (Flux has no character lock), or
placing anything on the board (scene.js does). Failure mode if misapplied: tracing art made outside the recipe, so a
photo or a dark background reaches the tracer, which stops rather than draw it.

    drawings.json  [{"id", "subject", "fill": "<X fill on PART>"|null, "fill_role": role|null, "layout": "..."|null, "flip": bool}]
    labels.json    [{"id", "text", "size"}]

Both lists are optional. `fill` is the recipe's X and PART together: "blue fill on the camera body". `layout` is for an
image with two objects, and replaces the recipe's "Single subject centered" line, which would contradict it.

This file loads under system python (the art step) and under .venv (the trace step). scikit-image is .venv only, so the
tracer is imported inside trace_all and nowhere else.
"""
import json
import re
import subprocess
import sys
from pathlib import Path

ENGINE = Path(__file__).resolve().parent
if str(ENGINE) not in sys.path:
    sys.path.insert(0, str(ENGINE))  # ahead of the stdlib's own module called `trace`

import skin  # noqa: E402

FLUX = ENGINE.parent.parent / "tools" / "flux-image.py"   # the repo's tools/flux-image.py (Cloudflare Workers AI)
MODEL = "flux-2-klein-4b"
SIZE = 1024

RECIPE = ("Hand-drawn whiteboard explainer illustration in bold black marker: thick, even, confident black outlines of "
          "uniform line weight, rounded line ends, simple friendly shapes, minimal interior detail, no shading, no hatching, "
          "no gradients, no texture, no text or letters anywhere.")
BACKGROUND = "a pure flat white background with a wide empty margin, no ground shadow, no frame."


def base_prompt(subject, fill=None, layout=None):
    parts = [f"{subject.rstrip().rstrip('.')}.", RECIPE]
    if fill:
        parts.append(f"Flat solid {fill} only; everything else unfilled white.")
    if layout:
        parts += [f"{layout.rstrip().rstrip('.')}.", f"On {BACKGROUND}"]
    else:
        parts.append(f"Single subject centered on {BACKGROUND}")
    return " ".join(parts)


def _read_list(ep, name):
    path = Path(ep) / name
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text())
    except json.JSONDecodeError as e:
        raise SystemExit(f"{name} is not valid JSON ({e}). Fix: correct {path}.")
    if not isinstance(data, list) or not all(isinstance(e, dict) for e in data):
        raise SystemExit(f"{name} must be a list of objects. Fix: correct {path}.")
    return data


def _check_id(entry, name):
    id = entry.get("id")
    if not (isinstance(id, str) and id and not id.startswith(".") and not re.search(r"[/\\\0]", id)):
        raise SystemExit(f"{name}: id {id!r} cannot name a file. Fix: use a plain name like 'camera', with no slashes and no leading dot.")
    return id


def load_drawings(ep):
    out = []
    for e in _read_list(ep, "drawings.json"):
        id = _check_id(e, "drawings.json")
        where = f"drawings.json: {id!r}"
        if not (isinstance(e.get("subject"), str) and e["subject"].strip()):
            raise SystemExit(f"{where} has no subject, so there is nothing to ask Flux for. Fix: describe it, e.g. \"subject\": \"A simple camera\".")
        for key in ("fill", "layout"):
            if not (e.get(key) is None or isinstance(e[key], str)):
                raise SystemExit(f"{where}: {key} is {e[key]!r}. Fix: use a string or null.")
        role = e.get("fill_role")
        if role is not None and role not in skin.ROLES:
            raise SystemExit(f"{where}: fill_role {role!r} is not a skin role. Fix: use one of {', '.join(skin.ROLES)}, or null.")
        if not isinstance(e.get("flip", False), bool):
            raise SystemExit(f"{where}: flip is {e['flip']!r}. Fix: use true or false.")
        out.append({"id": id, "subject": e["subject"], "fill": e.get("fill"), "fill_role": role, "layout": e.get("layout"), "flip": e.get("flip", False)})
    return out


def load_labels(ep):
    out = []
    for e in _read_list(ep, "labels.json"):
        id = _check_id(e, "labels.json")
        if not (isinstance(e.get("text"), str) and e["text"].strip()):
            raise SystemExit(f"labels.json: {id!r} has no text. Fix: give it the words to write.")
        size = e.get("size")
        if not (isinstance(size, int) and not isinstance(size, bool) and size >= 1):
            raise SystemExit(f"labels.json: {id!r} has size {size!r}. Fix: give the font size as a whole number of px, e.g. 90.")
        out.append({"id": id, "text": e["text"], "size": size})
    return out


def check_sources(ep):
    """The lists are sound, no id is used twice, and every drawing has its image. Runs before the tracer is started."""
    ep = Path(ep)
    drawings, labels = load_drawings(ep), load_labels(ep)
    ids = [d["id"] for d in drawings] + [l["id"] for l in labels]
    twice = sorted({i for i in ids if ids.count(i) > 1})
    if twice:
        raise SystemExit(f"These ids are used twice across drawings.json and labels.json: {', '.join(twice)}. They would write over each other in build/traced/. Fix: rename them.")
    missing = [d["id"] for d in drawings if not (ep / "art" / f"{d['id']}.png").is_file()]
    if missing:
        raise SystemExit(f"No image in art/ for: {', '.join(missing)}, so there is nothing to trace. Fix: run the `art` step first.")


def generate(ep):
    """Ask Flux for every drawing without an image. An image already there is never replaced: delete it to regenerate."""
    ep = Path(ep)
    drawings = load_drawings(ep)
    todo = [d for d in drawings if not (ep / "art" / f"{d['id']}.png").exists()]
    print(f"art: {len(drawings) - len(todo)} of {len(drawings)} images already exist, {len(todo)} to generate", flush=True)
    for n, d in enumerate(todo):
        out = ep / "art" / f"{d['id']}.png"
        cmd = [sys.executable, "-I", str(FLUX), base_prompt(d["subject"], d["fill"], d["layout"]),
               "--model", MODEL, "--width", str(SIZE), "--height", str(SIZE), "--out", str(out)]
        r = subprocess.run(cmd, capture_output=True, text=True)
        said = (r.stderr + r.stdout).strip()
        if r.returncode != 0:
            left = ", ".join(x["id"] for x in todo[n:])
            if "429" in said and "4006" in said:
                raise SystemExit(
                    f"art: Workers AI's daily image limit is used up (HTTP 429, code 4006); the allowance resets 00:00 UTC. "
                    f"{n} image(s) made this run are kept; still to generate: {left}. Fix: run the `art` step again after the reset, it skips what exists.")
            raise SystemExit(f"art: Flux failed on {d['id']!r} ({said[-400:]}). {n} image(s) made this run are kept; still to generate: {left}. Fix: resolve that error, then run the `art` step again.")
        if not out.is_file():
            raise SystemExit(f"art: Flux reported success on {d['id']!r} but wrote no {out}. Fix: run tools/flux-image.py (at the repo root) by hand with that prompt and read its output.")
        print(f"art: {d['id']} -> {out}", flush=True)


def _stale(target, *sources):
    return not target.is_file() or any(s.stat().st_mtime > target.stat().st_mtime for s in sources)


def trace_all(ep):
    """Trace every drawing and label whose source is newer than its traced JSON. Runs under .venv."""
    import labels as label_tracer
    import trace

    ep = Path(ep)
    check_sources(ep)
    out = ep / "build" / "traced"
    out.mkdir(parents=True, exist_ok=True)
    done = kept = 0
    for d in load_drawings(ep):
        src, target = ep / "art" / f"{d['id']}.png", out / f"{d['id']}.json"
        if not _stale(target, src, ep / "drawings.json"):
            kept += 1
            continue
        role = d["fill_role"] if d["fill"] else None   # the tracer exits on colourless art given a role
        if d["fill_role"] and not d["fill"]:
            print(f"trace: {d['id']} has fill_role {d['fill_role']!r} but no fill, so it is traced without a role", flush=True)
        target.write_text(json.dumps(trace.trace_image(src, out, d["id"], fill_role=role, flip=d["flip"])))
        done += 1
    for l in load_labels(ep):
        target = out / f"{l['id']}.json"
        if not _stale(target, ep / "labels.json"):
            kept += 1
            continue
        target.write_text(json.dumps(label_tracer.trace_label(l["text"], out, l["id"], l["size"])))
        done += 1
    print(f"trace: {done} traced, {kept} already current -> {out}", flush=True)


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] != "trace":
        raise SystemExit("usage: .venv/bin/python -I art.py trace <film folder>")
    trace_all(sys.argv[2])
