"""Proof that a render passed its picture check, and that the file on disk is the one that passed.

    write(ep)            out/render.ok <- the hash of out/render.mp4; called only when the picture check has passed
    clear(ep)            removes it; called before a render, and before a check that may not pass
    problem(ep) -> str   what is wrong with the render's proof, or "" if out/render.mp4 is the checked file

Solves: `master` and `splice` refusing a render that was swapped, or was never checked (frame-content-check exit 2 leaves
the render in place, unjudged). Does not cover: judging the picture (build.verify_picture). Failure mode if misapplied:
writing a stamp anywhere but after a passed check, which turns this into a lie the later steps trust.
"""
import hashlib
from pathlib import Path


def _render(ep) -> Path:
    return Path(ep) / "out" / "render.mp4"


def _stamp(ep) -> Path:
    return Path(ep) / "out" / "render.ok"


def _hash(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def write(ep) -> None:
    _stamp(ep).write_text(_hash(_render(ep)) + "\n")


def clear(ep) -> None:
    _stamp(ep).unlink(missing_ok=True)


def problem(ep) -> str:
    render, stamp = _render(ep), _stamp(ep)
    if not stamp.is_file():
        return f"{render} has no {stamp.name}, so its picture was never checked (the check could not read it, or the file came from somewhere else)"
    if stamp.read_text().strip() != _hash(render):
        return f"{render} is not the file that passed the picture check: its hash differs from {stamp.name}, so it was swapped or changed after the render"
    return ""
