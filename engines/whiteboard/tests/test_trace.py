"""Tracer tests. Every image is drawn here; nothing comes from real art."""
import numpy as np
import pytest
from PIL import Image, ImageDraw
from scipy import ndimage as ndi

import trace

SIZE = 400


def blank(size=(SIZE, SIZE), colour="white"):
    return Image.new("RGB", size, colour)


def save(img, tmp_path, name="src.png", **kw):
    p = tmp_path / name
    img.save(p, **kw)
    return p


def alpha(out_dir, id, kind="ink"):
    return np.asarray(Image.open(out_dir / f"{id}.{kind}.png").getchannel("A"))


def dark(img):
    return np.asarray(img.convert("L")) < 128


def distance_to(paths, w, h):
    """Distance in pixels from every pixel centre to the nearest path."""
    canvas = Image.new("1", (w, h), 0)
    d = ImageDraw.Draw(canvas)
    for path in paths:
        pts = [(x - 0.5, y - 0.5) for x, y in path]
        d.line(pts, fill=1) if len(pts) > 1 else d.point(pts, fill=1)
    return ndi.distance_transform_edt(~np.asarray(canvas))


def path_length(path):
    p = np.asarray(path)
    return float(np.hypot(*np.diff(p, axis=0).T).sum())


def travel(strokes):
    return sum(np.hypot(*np.subtract(b[0], a[-1])) for a, b in zip(strokes, strokes[1:]))


def nearest_neighbour_travel(strokes):
    """The baseline: from the first stroke's end, always go to the closest free stroke end."""
    left = [np.asarray(s, float) for s in strokes[1:]]
    pen = np.asarray(strokes[0][-1], float)
    total = 0.0
    while left:
        costs = [min(np.hypot(*(s[0] - pen)), np.hypot(*(s[-1] - pen))) for s in left]
        i = int(np.argmin(costs))
        total += costs[i]
        s = left.pop(i)
        pen = s[0] if np.hypot(*(s[-1] - pen)) == costs[i] else s[-1]
    return total


def line_art(d):
    """A small drawing: a box, a circle and a separate line."""
    d.rectangle((60, 60, 170, 170), outline="black", width=9)
    d.ellipse((220, 60, 340, 180), outline="black", width=9)
    d.line((60, 260, 340, 330), fill="black", width=9)


def test_l_shape_is_one_ordered_stroke(tmp_path):
    img = blank()
    ImageDraw.Draw(img).line([(80, 60), (80, 300), (300, 300)], fill="black", width=9, joint="curve")
    res = trace.trace_image(save(img, tmp_path), tmp_path, "l")
    assert {"id", "w", "h", "strokes", "fill_role", "scribble"} <= set(res)
    assert res["id"] == "l" and (res["w"], res["h"]) == (SIZE, SIZE)
    assert len(res["strokes"]) == 1
    s = res["strokes"][0]
    ends = sorted([s[0], s[-1]])
    assert np.hypot(*np.subtract(ends[0], (80.5, 60.5))) < 8.5
    assert np.hypot(*np.subtract(ends[1], (300.5, 300.5))) < 8.5
    assert path_length(s) == pytest.approx(460, rel=0.04)


def test_t_junction_merges_without_gaps(tmp_path):
    img = blank()
    d = ImageDraw.Draw(img)
    d.line((60, 100, 340, 100), fill="black", width=9)
    d.line((200, 100, 200, 340), fill="black", width=9)
    res = trace.trace_image(save(img, tmp_path), tmp_path, "t")
    assert len(res["strokes"]) == 2
    field = distance_to(res["strokes"], res["w"], res["h"])
    assert field[dark(img)].max() <= 8.5
    assert field[alpha(tmp_path, "t") > 0].max() <= 8.5
    bar, stem = sorted(res["strokes"], key=lambda s: abs(s[0][1] - s[-1][1]))
    assert path_length(bar) == pytest.approx(280, rel=0.05)
    # the stem's top end lands on the bar, not short of it
    top = min(stem, key=lambda p: p[1])
    assert abs(top[1] - 100.5) <= 1.5


def test_strokes_are_pen_ordered(tmp_path):
    rng = np.random.default_rng(7)
    cells = [(x, y) for x in range(6) for y in range(6)]
    rng.shuffle(cells)
    img = blank()
    d = ImageDraw.Draw(img)
    for cx, cy in cells:
        x, y = 30 + cx * 60, 30 + cy * 60
        d.line((x, y, x + 25, y + int(rng.integers(0, 25))), fill="black", width=7)
    res = trace.trace_image(save(img, tmp_path), tmp_path, "o")
    assert len(res["strokes"]) == 36
    assert travel(res["strokes"]) < nearest_neighbour_travel(res["strokes"]) * 1.1
    # the drawing starts at the top of the page, like a person would
    assert res["strokes"][0][0][1] < 60


def test_ink_mask_is_alpha_only_and_even_weight(tmp_path):
    img = blank()
    d = ImageDraw.Draw(img)
    rows = {80: 5, 200: 9, 320: 18}  # thin, right and thick source lines
    for y, w in rows.items():
        d.line((50, y, 350, y), fill="black", width=w)
    res = trace.trace_image(save(img, tmp_path), tmp_path, "w", line_weight=8.5)
    mask = Image.open(tmp_path / "w.ink.png")
    assert mask.mode == "LA"
    assert mask.getchannel("L").getextrema() == (255, 255)
    assert (mask.width, mask.height) == (res["w"], res["h"])
    a = np.asarray(mask.getchannel("A")) / 255
    for y in rows:
        widths = a[y - 30:y + 30, 100:300].sum(axis=0)
        assert abs(np.median(widths) - 8.5) <= 8.5 * 0.15, f"line at y={y} is {np.median(widths)} wide"
    assert (tmp_path / "w.fill.png").exists()


def test_fill_mask_separates_from_ink(tmp_path):
    img = blank()
    d = ImageDraw.Draw(img)
    d.rectangle((100, 120, 300, 280), fill=(230, 30, 30), outline="black", width=9)
    res = trace.trace_image(save(img, tmp_path), tmp_path, "f", fill_role="problem")
    assert res["fill_role"] == "problem"
    fill, ink = alpha(tmp_path, "f", "fill"), alpha(tmp_path, "f")
    filled = Image.open(tmp_path / "f.fill.png")
    assert filled.mode == "LA" and filled.getchannel("L").getextrema() == (255, 255)
    assert fill[200, 200] == 255 and ink[200, 200] == 0
    assert fill[50, 50] == 0 and fill[350, 350] == 0
    # no bare seam: inside the outline's centre line, ink or fill covers every pixel
    assert (np.maximum(fill, ink)[125:276, 105:296] >= 128).all()
    pts = np.asarray(res["scribble"])
    half = res["scribble_width"] / 2
    assert pts[:, 0].min() <= 109 + half and pts[:, 0].max() >= 291 - half
    assert pts[:, 1].min() <= 129 + half and pts[:, 1].max() >= 271 - half
    field = distance_to([res["scribble"]], res["w"], res["h"])
    assert field[fill > 0].max() <= half


def test_solid_mass_keeps_its_shape_and_is_reachable(tmp_path):
    img = blank()
    d = ImageDraw.Draw(img)
    line_art(d)
    d.ellipse((150, 230, 250, 330), fill="black")  # a tyre: far too wide to be a line, with a hole
    d.ellipse((190, 270, 210, 290), fill="white")
    res = trace.trace_image(save(img, tmp_path), tmp_path, "s")
    a = alpha(tmp_path, "s") >= 128
    blob = dark(img)[230:331, 150:251]
    assert (a[230:331, 150:251] & blob).sum() / blob.sum() > 0.98
    assert not a[280, 200], "the hole in the mass stays open"
    # still revealed by a line-weight pen, not by one as wide as the mass
    assert res["pen_width"] <= 8.5 + 6
    field = distance_to(res["strokes"], res["w"], res["h"])
    assert field[a].max() <= res["pen_width"] / 2


def test_no_fill_role_means_no_fill(tmp_path):
    img = blank()
    ImageDraw.Draw(img).rectangle((100, 120, 300, 280), fill=(230, 30, 30), outline="black", width=9)
    res = trace.trace_image(save(img, tmp_path), tmp_path, "n")
    assert res["fill_role"] is None and res["scribble"] == []
    assert alpha(tmp_path, "n", "fill").max() == 0


def test_fill_role_on_art_without_colour_fails_with_id(tmp_path):
    img = blank()
    line_art(ImageDraw.Draw(img))
    with pytest.raises(SystemExit) as e:
        trace.trace_image(save(img, tmp_path), tmp_path, "plain_art", fill_role="problem")
    assert "plain_art" in str(e.value) and "regenerate with a flat colour fill" in str(e.value)


@pytest.mark.parametrize("shape", ["ellipse", "rectangle"])
def test_art_that_is_one_solid_mass_fails_with_id(tmp_path, shape):
    # the mass is most of the art, so it sets the art's typical width and is not seen as solid;
    # without the gate this traces to a dot with no error
    img = blank()
    getattr(ImageDraw.Draw(img), shape)((100, 100, 300, 300), fill="black")
    with pytest.raises(SystemExit) as e:
        trace.trace_image(save(img, tmp_path), tmp_path, "blob_art")
    assert "blob_art" in str(e.value) and "regenerate" in str(e.value)


def test_final_mask_reproduces_source(tmp_path):
    img = blank()
    line_art(ImageDraw.Draw(img))
    res = trace.trace_image(save(img, tmp_path), tmp_path, "r", line_weight=9)
    # the pen, at its stated width, reveals the whole mask: the last frame is exact
    field = distance_to(res["strokes"], res["w"], res["h"])
    a = alpha(tmp_path, "r")
    revealed = (a >= 128) & (field <= res["pen_width"] / 2)
    assert (revealed == (a >= 128)).all()
    src = dark(img)
    iou = (revealed & src).sum() / (revealed | src).sum()
    assert iou > 0.98, f"IoU {iou:.4f}"


def test_flip_mirrors_strokes_and_masks(tmp_path):
    img = blank()
    d = ImageDraw.Draw(img)
    d.rectangle((60, 120, 220, 280), fill=(30, 200, 230), outline="black", width=9)
    d.line((260, 60, 350, 340), fill="black", width=9)
    p = save(img, tmp_path)
    a = trace.trace_image(p, tmp_path, "a", fill_role="solution")
    b = trace.trace_image(p, tmp_path, "b", fill_role="solution", flip=True)
    assert (alpha(tmp_path, "a")[:, ::-1] == alpha(tmp_path, "b")).all()
    assert (alpha(tmp_path, "a", "fill")[:, ::-1] == alpha(tmp_path, "b", "fill")).all()
    assert len(a["strokes"]) == len(b["strokes"])
    for sa, sb in zip(a["strokes"], b["strokes"]):
        assert np.allclose(np.asarray(sb), [[SIZE - x, y] for x, y in sa], atol=0.011)
    assert np.allclose(np.asarray(b["scribble"]), [[SIZE - x, y] for x, y in a["scribble"]], atol=0.011)


def test_off_white_jpeg_noise_traces_clean(tmp_path):
    clean = blank()
    d = ImageDraw.Draw(clean)
    line_art(d)
    d.rectangle((90, 90, 140, 140), fill=(120, 40, 220))
    res_clean = trace.trace_image(save(clean, tmp_path), tmp_path, "clean", fill_role="problem")

    arr = np.asarray(clean).astype(float)
    whites = arr.min(axis=-1) > 240
    arr[whites] = (247, 244, 236)
    arr += np.random.default_rng(3).normal(0, 3.5, arr.shape)
    noisy = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))
    p = save(noisy, tmp_path, "noisy.jpg", quality=55)
    res_noisy = trace.trace_image(p, tmp_path, "noisy", fill_role="problem")

    assert abs(len(res_noisy["strokes"]) - len(res_clean["strokes"])) <= 1
    a, b = alpha(tmp_path, "clean", "fill") > 127, alpha(tmp_path, "noisy", "fill") > 127
    assert (a & b).sum() / (a | b).sum() > 0.9


def test_specks_dropped(tmp_path):
    img = blank()
    d = ImageDraw.Draw(img)
    line_art(d)
    base = len(trace.trace_image(save(img, tmp_path), tmp_path, "base")["strokes"])
    side = int(trace.SPECK_MIN_AREA ** 0.5) - 1
    spots = [(20 + i * 12, 370) for i in range(25)]
    for x, y in spots:
        d.rectangle((x, y, x + side - 1, y + side - 1), fill="black")
    res = trace.trace_image(save(img, tmp_path), tmp_path, "sp")
    assert len(res["strokes"]) == base
    assert alpha(tmp_path, "sp")[365:385, :].max() == 0


def test_dot_above_the_floor_is_kept(tmp_path):
    img = blank()
    d = ImageDraw.Draw(img)
    line_art(d)
    base = len(trace.trace_image(save(img, tmp_path), tmp_path, "base")["strokes"])
    side = int(trace.SPECK_MIN_AREA ** 0.5) + 2
    d.rectangle((20, 370, 20 + side - 1, 370 + side - 1), fill="black")
    res = trace.trace_image(save(img, tmp_path), tmp_path, "dot")
    assert len(res["strokes"]) == base + 1


def test_runaway_density_fails_with_id(tmp_path):
    img = blank((1024, 1024))
    d = ImageDraw.Draw(img)
    side = int(trace.SPECK_MIN_AREA ** 0.5) + 2
    gap = 2 * side
    for y in range(4, 1020, gap):
        for x in range(4, 1020, gap):
            d.rectangle((x, y, x + side - 1, y + side - 1), fill="black")
    with pytest.raises(SystemExit) as e:
        trace.trace_image(save(img, tmp_path), tmp_path, "busy_art")
    assert "busy_art" in str(e.value) and "regenerate" in str(e.value)


def test_dark_background_fails_with_id(tmp_path):
    img = blank(colour=(12, 12, 16))
    ImageDraw.Draw(img).ellipse((100, 100, 300, 300), outline="white", width=9)
    with pytest.raises(SystemExit) as e:
        trace.trace_image(save(img, tmp_path), tmp_path, "night_art")
    assert "night_art" in str(e.value) and "regenerate" in str(e.value)


def test_blank_image_fails_with_id(tmp_path):
    with pytest.raises(SystemExit) as e:
        trace.trace_image(save(blank(), tmp_path), tmp_path, "empty_art")
    assert "empty_art" in str(e.value) and "regenerate" in str(e.value)


def test_missing_image_fails_with_id(tmp_path):
    with pytest.raises(SystemExit) as e:
        trace.trace_image(tmp_path / "nope.png", tmp_path, "gone_art")
    assert "gone_art" in str(e.value) and "nope.png" in str(e.value)


# ---- the smoother and the colouring path, on their own

def test_smooth_leaves_an_open_strokes_ends_in_place_and_takes_out_the_stairs():
    stairs = np.array([[i // 2 + (i % 2), i // 2] for i in range(30)], float)
    out = trace._smooth(stairs)
    assert len(out) == len(stairs)
    assert (out[0] == stairs[0]).all() and (out[-1] == stairs[-1]).all()
    wobble = lambda p: np.abs(p[:, 0] - p[:, 1] - 0.5).max()                       # distance off the straight line through the stairs
    assert wobble(out[3:-3]) < 0.5 * wobble(stairs)


def test_smooth_keeps_a_closed_loop_closed_and_round():
    angle = np.linspace(0, 2 * np.pi, 301)        # about a pixel a point, as a traced loop is
    loop = np.column_stack([100 + 50 * np.cos(angle), 100 + 50 * np.sin(angle)])
    loop[-1] = loop[0]
    out = trace._smooth(loop)
    assert len(out) == len(loop) and (out[0] == out[-1]).all()
    radius = np.hypot(*(out - 100).T)
    assert radius.max() - radius.min() < 0.05, "the seam is treated like every other point"
    assert radius.mean() == pytest.approx(50, abs=0.5)


@pytest.mark.parametrize("n", [2, 3, 4])
def test_smooth_leaves_a_short_stroke_alone(n):
    short = np.array([[i * 3.0, (i % 2) * 7.0] for i in range(n)])
    assert (trace._smooth(short) == short).all()


@pytest.mark.parametrize("mask", ["box", "ring", "two", "sliver", "dot"])
def test_scribble_reaches_every_pixel_of_a_fill(mask):
    fill = np.zeros((400, 400), bool)
    if mask == "box":
        fill[120:280, 100:300] = True
    elif mask == "ring":
        yy, xx = np.mgrid[:400, :400]
        fill = (np.hypot(xx - 200, yy - 200) < 150) & (np.hypot(xx - 200, yy - 200) > 90)
    elif mask == "two":
        fill[50:120, 50:120] = True
        fill[280:350, 280:350] = True
    elif mask == "sliver":
        fill[200:206, 40:360] = True
    else:
        fill[200, 200] = True
    width = 30.0
    path = trace._scribble(fill, width)
    assert path.ndim == 2 and path.shape[1] == 2 and len(path) >= 2
    reveal = trace.reveal_width(fill, [path], 400, 400)
    field = distance_to([path], 400, 400)
    assert field[fill].max() <= reveal / 2
    assert reveal <= 3 * width, "the passes are near enough that the reveal stays a marker's width, not a block"


def test_scribble_goes_back_and_forth():
    fill = np.zeros((400, 400), bool)
    fill[100:300, 80:320] = True
    path = trace._scribble(fill, 30.0)
    runs = np.diff(path, axis=0)
    long_runs = runs[np.hypot(*runs.T) > 100]
    assert len(long_runs) >= 5
    assert (long_runs[:-1, 0] * long_runs[1:, 0] < 0).all(), "each pass runs the opposite way to the one before"


def test_scribble_of_an_empty_mask_is_empty():
    assert trace._scribble(np.zeros((10, 10), bool), 5.0).shape == (0, 2)


def test_soft_ink_is_a_smooth_falling_curve_with_flat_ends():
    v = np.linspace(0, 1, 1001)
    w = trace._soft_ink(v)
    assert w[0] == 1 and w[-1] == 0, "a line core is all ink, white paper none"
    assert (np.diff(w) <= 1e-7).all(), "darker never means less ink"
    assert np.abs(np.diff(w)).max() < 0.005, "no step anywhere: a soft edge"
    assert trace._soft_ink(np.array([0.05]))[0] == 1 and trace._soft_ink(np.array([0.95]))[0] == 0, "grain at either end is flattened out"
    assert abs(trace._soft_ink(np.array([0.5]))[0] - 0.5) < 0.05, "a half-covered pixel is about half ink"
