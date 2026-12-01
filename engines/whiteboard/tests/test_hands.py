"""Hand image tests.

These read the two shipped PNGs and hands.json. They check what code can check:
real alpha, the tip on ink, the sleeve running off the far edge, one connected
shape, clean keyed edges, enough contrast on the boards each hand is used on,
and the on-screen size. They cannot check that the hand is generic (no face,
jewellery, tattoos, logos, text): that is a visual look recorded in the task
report, composited on the board colours.
"""
import json

import numpy as np
import pytest
from PIL import Image
from scipy import ndimage as ndi

from conftest import ENGINE

HANDS = ENGINE / "hands"
FRAME_W = 1920

# Board colours each hand is used on: the dark marker on the light boards
# (cream, example), the light marker on the near-black board (chalkboard).
BOARDS = {"dark": ["#FAFAF7", "#F7F3ED"], "light": ["#0E0F12"]}


def hex_rgb(h):
    h = h.lstrip("#")
    return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], dtype=float)


def luma(rgb):
    """Rec. 709 luma of 0-255 RGB, scaled to 0-1."""
    rgb = np.asarray(rgb, dtype=float)
    return (rgb[..., 0] * 0.2126 + rgb[..., 1] * 0.7152 + rgb[..., 2] * 0.0722) / 255


@pytest.fixture(scope="module")
def spec():
    path = HANDS / "hands.json"
    assert path.exists(), f"{path} is missing. Generate the hands, then write hands.json."
    return json.loads(path.read_text())


@pytest.fixture(scope="module", params=["dark", "light"])
def variant(request, spec):
    name = request.param
    assert name in spec, f"hands.json has no {name!r} entry. Add it with file, tip and scale."
    entry = spec[name]
    img = Image.open(HANDS / entry["file"])
    return name, entry, img


def rgba(img):
    assert img.mode == "RGBA", f"{img.mode}: the hand PNG needs an alpha channel. Re-key it to RGBA."
    return np.asarray(img)


def test_spec_shape(spec):
    assert set(spec) == {"dark", "light"}
    for name, entry in spec.items():
        assert set(entry) == {"file", "tip", "scale"}, f"{name}: keys are {sorted(entry)}"
        assert (HANDS / entry["file"]).is_file(), f"{name}: {entry['file']} is not in {HANDS}"
        assert len(entry["tip"]) == 2 and all(isinstance(v, int) for v in entry["tip"])
        assert isinstance(entry["scale"], float) and 0 < entry["scale"] <= 1


def test_size_and_real_alpha(variant):
    name, _, img = variant
    a = rgba(img)[..., 3]
    assert 1000 <= max(img.size) <= 1400, f"{name}: long side {max(img.size)} px, want 1000-1400"
    n = a.size
    assert (a == 0).sum() / n > 0.20, f"{name}: under 20% transparent, the background was not keyed out"
    assert (a == 255).sum() / n > 0.12, f"{name}: under 12% opaque, the hand was keyed away"
    soft = ((a > 0) & (a < 255)).sum() / n
    assert 0.0005 < soft < 0.06, f"{name}: {soft:.4%} soft pixels. 0 means hard jagged edges, a lot means a blurry matte"


def test_tip_is_on_opaque_pixels_upper_left(variant):
    name, entry, img = variant
    a = rgba(img)[..., 3]
    x, y = entry["tip"]
    h, w = a.shape
    assert 0 <= x < w and 0 <= y < h, f"{name}: tip {entry['tip']} is outside {w}x{h}"
    patch = a[max(0, y - 1):y + 2, max(0, x - 1):x + 2]
    assert patch.min() >= 250, f"{name}: tip {entry['tip']} is not on solid pixels (alpha {patch.min()}). Set it from a zoomed look."
    assert x < w * 0.5 and y < h * 0.5, f"{name}: tip {entry['tip']} should be in the upper left of {w}x{h}"


def test_tip_is_the_furthest_ink_toward_upper_left(variant):
    name, entry, img = variant
    a = rgba(img)[..., 3]
    ys, xs = np.nonzero(a >= 250)
    x, y = entry["tip"]
    # Nothing solid may sit more than 4% of the image further up-left than the tip along the pen axis.
    h, w = a.shape
    reach = (xs + ys).min()
    assert (x + y) - reach <= 0.04 * (w + h), (
        f"{name}: solid pixels reach {(x + y) - reach} px further up-left than tip {entry['tip']}. Move the tip to the real point."
    )


def test_sleeve_reaches_the_far_edge(variant):
    name, _, img = variant
    a = rgba(img)[..., 3]
    h, w = a.shape

    def longest_run(line):
        best = cur = 0
        for v in line >= 250:
            cur = cur + 1 if v else 0
            best = max(best, cur)
        return best

    right = longest_run(a[:, -1]) / h
    bottom = longest_run(a[-1, :]) / w
    assert max(right, bottom) >= 0.12, (
        f"{name}: sleeve touches only {max(right, bottom):.0%} of the right/bottom edge. "
        "It has to run off the frame, so crop the PNG tight to the sleeve cut, not inside it."
    )
    # The far end is the lower right: the top and left edges are not where the arm comes in.
    assert longest_run(a[0, :]) / w < 0.25 and longest_run(a[:, 0]) / h < 0.25


def test_one_connected_shape_no_stray_marks(variant):
    name, _, img = variant
    a = rgba(img)[..., 3]
    solid = a >= 128
    labels, n = ndi.label(solid)
    sizes = sorted(ndi.sum(solid, labels, range(1, n + 1)), reverse=True)
    stray = sizes[1:]
    assert not stray or max(stray) < 20, (
        f"{name}: {n} separate shapes, the second is {int(max(stray))} px. Remove floating specks, shadows, marks or text."
    )
    # No holes bigger than the gap between fingers and marker: a keyed hole means the key ate the inside.
    holes = ndi.binary_fill_holes(solid) & ~solid
    hl, hn = ndi.label(holes)
    biggest = max(ndi.sum(holes, hl, range(1, hn + 1)), default=0)
    assert biggest < 0.01 * solid.sum(), f"{name}: a {int(biggest)} px hole inside the hand. The key ate colour that was not background."


def test_edges_carry_no_fringe(variant):
    """Soft edge pixels must keep the colour of the body next to them.

    A keyed edge that still holds the white background shows as a bright fringe
    on the dark board, and one that holds a dark rim shows as a halo on the
    light boards. Both mean the straight RGB under a soft alpha is not the
    hand's own colour.
    """
    name, _, img = variant
    arr = rgba(img)
    a = arr[..., 3]
    rgb = arr[..., :3].astype(float)
    solid = a >= 250
    soft = (a > 0) & (a < 250)
    assert soft.any()
    _, (iy, ix) = ndi.distance_transform_edt(~solid, return_indices=True)
    body = rgb[iy, ix]
    diff = np.abs(rgb - body).max(axis=-1)[soft]
    bad = (diff > 45).mean()
    assert bad < 0.02, f"{name}: {bad:.1%} of soft edge pixels differ from the body colour by more than 45. Decontaminate the edge colour."
    # And on the board it is used on, the soft ring must not be brighter (dark board) or darker (light boards) than the body.
    for board in BOARDS[name]:
        bg = hex_rgb(board)
        al = (a[..., None] / 255.0)
        comp = rgb * al + bg * (1 - al)
        ring = luma(comp)[soft]
        inner = luma(body)[soft]
        al_s = a[soft] / 255.0
        # Expected: the blend of body and board. Allow 0.06 of luma either way.
        expect = inner * al_s + luma(bg) * (1 - al_s)
        assert np.abs(ring - expect).mean() < 0.03, f"{name} on {board}: edge ring is off its expected blend by {np.abs(ring - expect).mean():.3f}"


def colour_gap(rgb, board):
    """Distance from each pixel to the board colour, 0 (same) to 1 (black vs white)."""
    return np.linalg.norm(rgb - hex_rgb(board), axis=-1) / 255 / np.sqrt(3)


def test_reads_on_its_boards(variant):
    """The outline has to separate from the board, or the hand melts into it.

    Pale skin highlights near a cream board are fine inside the hand; what
    matters is the 3 px just inside the edge, where a viewer finds the shape.
    """
    name, _, img = variant
    arr = rgba(img)
    a = arr[..., 3]
    rgb = arr[..., :3].astype(float)
    solid = a >= 250
    ring = solid & (ndi.distance_transform_edt(a > 0) <= 3)
    for board in BOARDS[name]:
        gap = colour_gap(rgb, board)
        assert np.median(gap[ring]) >= 0.10, (
            f"{name} on {board}: outline is only {np.median(gap[ring]):.2f} from the board colour. "
            "Choose a sleeve and skin that separate from this board."
        )
        assert (gap[ring] < 0.05).mean() < 0.05, f"{name} on {board}: {(gap[ring] < 0.05).mean():.1%} of the outline matches the board"
        assert (gap[solid] < 0.05).mean() < 0.05, f"{name} on {board}: {(gap[solid] < 0.05).mean():.1%} of the hand matches the board"
    L = luma(rgb[solid])
    if name == "light":
        assert L.mean() > 0.30, f"light hand mean luma {L.mean():.2f}: too dark to sit on a near-black board"
    else:
        assert L.mean() < 0.85, f"dark hand mean luma {L.mean():.2f}: too pale to sit on a cream board"


def test_scale_gives_a_natural_on_screen_size(variant):
    name, entry, img = variant
    a = rgba(img)[..., 3]
    ys, xs = np.nonzero(a >= 250)
    solid_w = xs.max() - xs.min() + 1
    assert solid_w >= 0.97 * a.shape[1], (
        f"{name}: the hand fills {solid_w / a.shape[1]:.0%} of the image width. Crop the PNG tight so its width is the hand's width."
    )
    width = solid_w * entry["scale"] / FRAME_W
    assert 0.22 <= width <= 0.28, f"{name}: hand is {width:.1%} of a 1920 frame at scale {entry['scale']}. Want 22-28%."
