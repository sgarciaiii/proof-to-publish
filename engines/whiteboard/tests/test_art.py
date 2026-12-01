"""Art step tests: the prompt recipe, Flux through a stand-in tool, and the tracer driven through the real .venv."""
import json
import os
import subprocess
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

import art

ENGINE = Path(art.__file__).resolve().parent
VENV_PY = ENGINE / ".venv" / "bin" / "python"

HEAD = ("Hand-drawn whiteboard explainer illustration in bold black marker: thick, even, confident black outlines of "
        "uniform line weight, rounded line ends, simple friendly shapes, minimal interior detail, no shading, no hatching, "
        "no gradients, no texture, no text or letters anywhere.")
TAIL = "Single subject centered on a pure flat white background with a wide empty margin, no ground shadow, no frame."


def line_art(path, fill=None, size=256):
    path.parent.mkdir(parents=True, exist_ok=True)
    im = Image.new("RGB", (size, size), "white")
    ImageDraw.Draw(im).rectangle([50, 50, size - 50, size - 50], fill=fill or "white", outline="black", width=10)
    im.save(path)


def write_drawings(ep, entries):
    ep.mkdir(parents=True, exist_ok=True)
    (ep / "drawings.json").write_text(json.dumps(entries))


def entry(id, **kw):
    return {"id": id, "subject": f"A {id}", "fill": None, "fill_role": None, "layout": None, "flip": False, **kw}


def fake_flux(tmp_path, fail_after=None, stderr="error: HTTP 429 from Workers AI - {\"errors\":[{\"code\":4006}]}"):
    """A stand-in for tools/flux-image.py that records its arguments and writes a real PNG."""
    log = tmp_path / "flux-calls.json"
    tool = tmp_path / "fake_flux.py"
    tool.write_text(f"""
import json, sys
from pathlib import Path
from PIL import Image
log = Path({str(log)!r})
calls = json.loads(log.read_text()) if log.exists() else []
if {fail_after!r} is not None and len(calls) >= {fail_after!r}:
    sys.exit({stderr!r})
calls.append(sys.argv[1:])
log.write_text(json.dumps(calls))
out = sys.argv[sys.argv.index("--out") + 1]
Path(out).parent.mkdir(parents=True, exist_ok=True)
Image.new("RGB", (8, 8), "white").save(out, format="PNG")
""")
    return tool, log


# ---- the prompt

def test_prompt_contains_recipe_verbatim():
    p = art.base_prompt("A car")
    assert p == f"A car. {HEAD} {TAIL}"
    p = art.base_prompt("A car", "red fill on the roof")
    assert p == f"A car. {HEAD} Flat solid red fill on the roof only; everything else unfilled white. {TAIL}"


def test_layout_clause_included_when_given():
    layout = "Two separate objects side by side with a clear gap, the box occupying the left quarter"
    p = art.base_prompt("A box and a truck", None, layout)
    assert f"{layout}." in p and HEAD in p
    assert "Single subject" not in p, "the recipe's single-subject line contradicts a two-object layout"
    assert p.endswith("a pure flat white background with a wide empty margin, no ground shadow, no frame.")
    assert p.index(HEAD) < p.index(layout)
    assert "Single subject" in art.base_prompt("A box", layout=None)


# ---- validation

@pytest.mark.parametrize("bad, needle", [
    ({"id": "a/b", "subject": "x"}, "a/b"),
    ({"id": "..", "subject": "x"}, ".."),
    ({"id": "a", "subject": ""}, "subject"),
    ({"id": "a", "subject": "x", "fill": "red on it", "fill_role": "purple"}, "purple"),
    ({"id": "a", "subject": "x", "flip": "yes"}, "flip"),
])
def test_bad_drawing_entries_state_cause_and_fix(tmp_path, bad, needle):
    write_drawings(tmp_path, [bad])
    with pytest.raises(SystemExit) as e:
        art.load_drawings(tmp_path)
    assert needle in str(e.value) and "Fix" in str(e.value)


def test_duplicate_ids_across_drawings_and_labels_stop(tmp_path):
    write_drawings(tmp_path, [entry("same")])
    (tmp_path / "labels.json").write_text(json.dumps([{"id": "same", "text": "Hi", "size": 60}]))
    line_art(tmp_path / "art" / "same.png")
    with pytest.raises(SystemExit) as e:
        art.check_sources(tmp_path)
    assert "same" in str(e.value) and "Fix" in str(e.value)


def test_bad_label_entry_stops(tmp_path):
    (tmp_path / "labels.json").write_text(json.dumps([{"id": "x", "text": "Hi", "size": "big"}]))
    with pytest.raises(SystemExit) as e:
        art.load_labels(tmp_path)
    assert "size" in str(e.value) and "Fix" in str(e.value)


# ---- Flux

def test_art_calls_flux_at_1024_and_skips_existing(tmp_path, monkeypatch):
    tool, log = fake_flux(tmp_path)
    monkeypatch.setattr(art, "FLUX", tool)
    ep = tmp_path / "ep"
    write_drawings(ep, [entry("have"), entry("need", fill="red fill on the roof", fill_role="problem", layout="Side by side")])
    line_art(ep / "art" / "have.png")
    before = (ep / "art" / "have.png").read_bytes()

    art.generate(ep)

    calls = json.loads(log.read_text())
    assert len(calls) == 1, "the image that exists is not generated again"
    args = calls[0]
    assert args[args.index("--model") + 1] == "flux-2-klein-4b"
    assert args[args.index("--width") + 1] == "1024" and args[args.index("--height") + 1] == "1024"
    assert args[args.index("--out") + 1] == str(ep / "art" / "need.png")
    assert args[0] == art.base_prompt("A need", "red fill on the roof", "Side by side")
    assert (ep / "art" / "need.png").is_file()
    assert (ep / "art" / "have.png").read_bytes() == before


def test_daily_limit_stops_with_reset_time_and_keeps_images(tmp_path, monkeypatch):
    tool, log = fake_flux(tmp_path, fail_after=1)
    monkeypatch.setattr(art, "FLUX", tool)
    ep = tmp_path / "ep"
    write_drawings(ep, [entry("one"), entry("two"), entry("three")])

    with pytest.raises(SystemExit) as e:
        art.generate(ep)
    msg = str(e.value)
    assert "resets 00:00 UTC" in msg and "429" in msg and "4006" in msg
    assert "two" in msg, "names what is still missing"
    assert (ep / "art" / "one.png").is_file(), "images already made are kept"
    assert not (ep / "art" / "two.png").exists()

    (tmp_path / "again").mkdir()
    tool, log = fake_flux(tmp_path / "again")
    monkeypatch.setattr(art, "FLUX", tool)
    art.generate(ep)
    assert len(json.loads(log.read_text())) == 2, "the re-run makes only the two still missing"


def test_other_flux_failure_is_not_called_the_daily_limit(tmp_path, monkeypatch):
    tool, _ = fake_flux(tmp_path, fail_after=0, stderr="error: HTTP 401 from Workers AI - bad token")
    monkeypatch.setattr(art, "FLUX", tool)
    ep = tmp_path / "ep"
    write_drawings(ep, [entry("one")])
    with pytest.raises(SystemExit) as e:
        art.generate(ep)
    assert "401" in str(e.value) and "00:00 UTC" not in str(e.value)


def test_real_flux_tool_is_where_art_looks():
    assert art.FLUX.is_file() and art.FLUX.name == "flux-image.py"


# ---- trace, through the .venv as the build runs it

def run_trace(ep):
    return subprocess.run([str(VENV_PY), "-I", str(ENGINE / "art.py"), "trace", str(ep)], capture_output=True, text=True)


def test_trace_writes_art_and_labels_and_retraces_only_newer_sources(tmp_path):
    ep = tmp_path / "ep"
    write_drawings(ep, [entry("plain"), entry("tinted", fill="blue fill on it", fill_role="solution"), entry("flipped", flip=True)])
    (ep / "labels.json").write_text(json.dumps([{"id": "word", "text": "Door", "size": 70}]))
    line_art(ep / "art" / "plain.png")
    line_art(ep / "art" / "tinted.png", fill=(40, 90, 230))
    im = Image.new("RGB", (256, 256), "white")
    ImageDraw.Draw(im).rectangle([20, 60, 120, 180], outline="black", width=10)
    im.save(ep / "art" / "flipped.png")

    r = run_trace(ep)
    assert r.returncode == 0, r.stderr
    traced = ep / "build" / "traced"
    for id in ("plain", "tinted", "flipped", "word"):
        assert (traced / f"{id}.json").is_file() and (traced / f"{id}.ink.png").is_file()
    assert json.loads((traced / "tinted.json").read_text())["fill_role"] == "solution"
    assert json.loads((traced / "tinted.json").read_text())["scribble"]
    assert json.loads((traced / "plain.json").read_text())["fill_role"] is None
    xs = [x for s in json.loads((traced / "flipped.json").read_text())["strokes"] for x, _ in s]
    assert min(xs) > 128, "flip reaches the tracer: the box drawn on the left comes out on the right"
    label = json.loads((traced / "word.json").read_text())
    assert label["size"] == 70 and label["glyphs"]

    # nothing changed: nothing is re-traced
    stamps = {p.name: p.stat().st_mtime_ns for p in traced.glob("*.json")}
    r = run_trace(ep)
    assert r.returncode == 0, r.stderr
    assert {p.name: p.stat().st_mtime_ns for p in traced.glob("*.json")} == stamps

    # one source newer: only that one is re-traced
    src = ep / "art" / "plain.png"
    future = (traced / "plain.json").stat().st_mtime + 5
    os.utime(src, (future, future))
    r = run_trace(ep)
    assert r.returncode == 0, r.stderr
    after = {p.name: p.stat().st_mtime_ns for p in traced.glob("*.json")}
    assert after["plain.json"] != stamps["plain.json"]
    assert all(after[k] == stamps[k] for k in stamps if k != "plain.json")


def test_trace_never_passes_a_role_without_a_fill(tmp_path):
    """The tracer exits on colourless art given a role, so a stray fill_role on an unfilled drawing must not reach it."""
    ep = tmp_path / "ep"
    write_drawings(ep, [entry("plain", fill=None, fill_role="solution")])
    line_art(ep / "art" / "plain.png")
    r = run_trace(ep)
    assert r.returncode == 0, r.stderr + r.stdout
    assert json.loads((ep / "build" / "traced" / "plain.json").read_text())["fill_role"] is None


def test_missing_image_names_the_art_step(tmp_path):
    ep = tmp_path / "ep"
    write_drawings(ep, [entry("gone")])
    with pytest.raises(SystemExit) as e:
        art.check_sources(ep)
    assert "gone" in str(e.value) and "`art`" in str(e.value)


def test_no_lists_means_nothing_to_do(tmp_path):
    art.check_sources(tmp_path)
    assert art.load_drawings(tmp_path) == [] and art.load_labels(tmp_path) == []
    art.generate(tmp_path)
    assert run_trace(tmp_path).returncode == 0
