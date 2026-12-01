"""Label tests: real Inter, written glyph by glyph."""
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw
from scipy import ndimage as ndi

import labels


def alpha(out_dir, id, kind="ink"):
    return np.asarray(Image.open(out_dir / f"{id}.{kind}.png").getchannel("A"))


def test_label_uses_real_inter(tmp_path, monkeypatch):
    assert labels.load_font(64).getname()[0] == "Inter"
    monkeypatch.setattr(labels, "FONT_FILE", tmp_path / "fonts" / "Nope.ttf")
    with pytest.raises(SystemExit) as e:
        labels.trace_label("Hi", tmp_path, "x", 64)
    assert "fonts/" in str(e.value)


def test_label_records_its_size(tmp_path):
    assert labels.trace_label("Hi", tmp_path, "s", 73)["size"] == 73


def test_label_glyphs_read_left_to_right(tmp_path):
    res = labels.trace_label("Fix it. Now", tmp_path, "lbl", 64)
    assert {"id", "w", "h", "strokes", "fill_role", "scribble", "glyphs"} <= set(res)
    assert res["fill_role"] is None and res["scribble"] == []
    assert len(res["glyphs"]) == len("Fix it. Now".replace(" ", ""))
    centres = []
    next_start = 0
    for start, end in res["glyphs"]:
        assert start == next_start and end > start
        next_start = end
        xs = [x for s in res["strokes"][start:end] for x, _ in s]
        centres.append((min(xs) + max(xs)) / 2)
    assert next_start == len(res["strokes"])
    assert centres == sorted(centres)


def test_label_mask_is_the_real_font_with_kerning(tmp_path):
    text = "AVATAR Toy"
    size = 72
    res = labels.trace_label(text, tmp_path, "k", size)
    mask = Image.open(tmp_path / "k.ink.png")
    assert mask.mode == "LA" and mask.getchannel("L").getextrema() == (255, 255)
    a = np.asarray(mask.getchannel("A")) >= 128
    # the whole string set by Pillow in one go, aligned on the ink's bounding box
    font = labels.load_font(size)
    ref = Image.new("L", (res["w"], res["h"]), 0)
    ImageDraw.Draw(ref).text((labels.pad(size), labels.pad(size) + font.getmetrics()[0]), text, font=font, fill=255, anchor="ls")
    r = np.asarray(ref) >= 128
    assert (a & r).sum() / (a | r).sum() > 0.93
    assert font.getlength("AV") < font.getlength("A") + font.getlength("V")


def test_label_pen_reveals_the_whole_mask(tmp_path):
    res = labels.trace_label("Sage & bold", tmp_path, "p", 48)
    canvas = Image.new("1", (res["w"], res["h"]), 0)
    d = ImageDraw.Draw(canvas)
    for s in res["strokes"]:
        d.line([(x - 0.5, y - 0.5) for x, y in s], fill=1)
    field = ndi.distance_transform_edt(~np.asarray(canvas))
    assert field[alpha(tmp_path, "p") > 0].max() <= res["pen_width"] / 2
    assert res["pen_width"] <= 48 * 0.5, "a pen this wide would uncover the next glyph early"


def test_blank_label_fails_with_id(tmp_path):
    with pytest.raises(SystemExit) as e:
        labels.trace_label("   ", tmp_path, "empty_label", 64)
    assert "empty_label" in str(e.value)


def test_labels_import_under_isolated_python():
    """-I drops the cwd from sys.path, and the stdlib has a module called trace too."""
    code = (
        f"import sys; sys.path.insert(0, {str(Path(labels.__file__).parent)!r}); "
        "import labels; print(hasattr(labels.trace, 'trace_image'))"
    )
    done = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True)
    assert done.stdout.strip() == "True", done.stderr
