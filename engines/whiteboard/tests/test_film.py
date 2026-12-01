"""Film tests: real scene.js through the real timeline, then real frames through `hyperframes snapshot`.

Each module-scoped film is built once and snapped in one go, because a snapshot launches a browser. Pixels are the
instrument: a seek through the production path, then numpy on the PNG. The stress fixture is generated on demand and
stays in pytest's temp folder, never in git.
"""
import json
import math
import os
import re
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw
from scipy import ndimage as ndi

from conftest import ENGINE

HF = ["npx", "--yes", "hyperframes@0.8.185"]
SKINS = ("cream", "chalkboard")


# ---------------------------------------------------------------- building films

def hex_rgb(h):
    return np.array([int(h[i:i + 2], 16) for i in (1, 3, 5)], float)


def load_skin(slug):
    return json.loads((ENGINE / "skins" / f"{slug}.json").read_text())


def env():
    e = dict(os.environ)
    e.pop("GEMINI_API_KEY", None)  # keeps HyperFrames snapshot's optional AI frame captions off
    return e


def write_mask(path, coverage):
    a = (np.clip(coverage, 0, 1) * 255 + 0.5).astype(np.uint8)
    Image.fromarray(np.dstack([np.full_like(a, 255), a])).save(path)


def line_art(traced_dir, id, w, h, strokes, width=8, pen_width=None, fill=None, fill_role=None):
    """A traced drawing made without the tracer: strokes painted into the ink mask, plus an optional rectangle fill."""
    im = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(im)
    for s in strokes:
        d.line([tuple(p) for p in s], fill=255, width=width)
    write_mask(traced_dir / f"{id}.ink.png", np.asarray(im, float) / 255)
    cover = np.zeros((h, w))
    scribble = []
    if fill:
        x0, y0, x1, y1 = fill
        cover[y0:y1, x0:x1] = 1
        rows = range(y0, y1 + 40, 40)
        for i, y in enumerate(rows):
            scribble += [[x1, y], [x0, y]] if i % 2 else [[x0, y], [x1, y]]
    write_mask(traced_dir / f"{id}.fill.png", cover)
    data = {
        "id": id, "w": w, "h": h, "strokes": strokes, "fill_role": fill_role, "scribble": scribble,
        "pen_width": pen_width or width + 4, "scribble_width": 72 if fill else 0,
    }
    (traced_dir / f"{id}.json").write_text(json.dumps(data))
    return data


def make_episode(root, name, scene, dur, skin_slug, frame="1920x1080", mode="full", art=None):
    """Writes an episode folder, compiles it with the real timeline CLI, builds the film. Returns the episode path."""
    ep = root / name
    traced = ep / "build" / "traced"
    traced.mkdir(parents=True)
    if art:
        art(traced)
    (ep / "scene.js").write_text("S.hold(0);\n" + scene)
    words = {"words": [{"w": "end", "t0": dur - 0.1, "t1": dur}]}
    (ep / "build" / "words.json").write_text(json.dumps(words))
    subprocess.run(
        ["node", str(ENGINE / "js" / "timeline.js"), str(ep), "--frame", frame, "--mode", mode,
         "--skin", str(ENGINE / "skins" / f"{skin_slug}.json")],
        check=True, capture_output=True, text=True,
    )
    import film
    film.build(ep)
    return ep


def snapshot(ep, times, out):
    """Real frames, in the order asked, from one page. Returns RGB arrays."""
    out = Path(out)
    r = subprocess.run(
        HF + ["snapshot", str(ep / "film"), "--at", ",".join(f"{t:g}" for t in times), "--no-end", "--json", "-o", str(out), "--timeout", "60000"],
        capture_output=True, text=True, env=env(),
    )
    assert r.returncode == 0, f"snapshot failed.\n{r.stdout[-2000:]}\n{r.stderr[-2000:]}"
    report = json.loads(r.stdout[r.stdout.index("{"):])
    paths = sorted(out.glob("frame-*.png")) or sorted(out.glob("*.png"))
    frames = report.get("frames") or report.get("snapshots") or report.get("paths")
    if frames:
        paths = [Path(f["path"] if isinstance(f, dict) else f) for f in frames]
    paths = [p if p.is_absolute() else out / p for p in paths]
    assert len(paths) == len(times), f"asked for {len(times)} frames, got {paths}; report: {str(report)[:600]}"
    return [np.asarray(Image.open(p).convert("RGB"), float) for p in paths]


def probe(ep, plan):
    r = subprocess.run(
        HF[:2] + ["-p", "hyperframes@0.8.185", "-c", f"node {shq(ENGINE / 'tests' / 'film_probe.cjs')} {shq(ep / 'film')} {shq(json.dumps(plan))}"],
        capture_output=True, text=True, env=env(),
    )
    assert r.returncode == 0, f"probe failed.\n{r.stdout[-1500:]}\n{r.stderr[-1500:]}"
    return json.loads(r.stdout)


def shq(v):
    return "'" + str(v).replace("'", "'\\''") + "'"


def composite(board, layers):
    """board colour, then each (mask alpha 0-1, colour) over it: what the finished film must equal."""
    out = np.broadcast_to(board, layers[0][0].shape + (3,)).copy() if layers else None
    for alpha, colour in layers:
        out = out * (1 - alpha[..., None]) + colour * alpha[..., None]
    return out


def mask_alpha(path):
    return np.asarray(Image.open(path).convert("LA"), float)[..., 1] / 255


# ---------------------------------------------------------------- the main test film

BASIC_SCENE = """
S.art('box', {x: 200, y: 200});
S.art('wave', {x: 1000, y: 300});
S.marks('rule', [[[200, 800], [1400, 800]]], {color: 'problem', w: 10});
S.draw('box', 1, 3.2);
S.draw('wave', 3.6, 6);
S.draw('rule', 9, 11);
"""
BASIC_DUR = 13


def basic_art(traced):
    line_art(traced, "box", 400, 300, [
        [[20, 20], [380, 20]], [[380, 20], [380, 280]], [[380, 280], [20, 280]], [[20, 280], [20, 20]],
    ], fill=(60, 60, 340, 240), fill_role="highlight")
    line_art(traced, "wave", 600, 400, [
        [[30 + x, 60 + int(30 * math.sin(x / 40))] for x in range(0, 540, 12)],
        [[30 + x, 260 + int(30 * math.cos(x / 40))] for x in range(0, 540, 12)],
    ])


@pytest.fixture(scope="module")
def basic(tmp_path_factory):
    """t -> frame on both skins' version of one job list, all snapped at once."""
    root = tmp_path_factory.mktemp("basic")
    times = [0, 1.9, 2, 3.4, 5, 2, 5, 7.5, 10, 12.9]
    out = {}
    for slug in SKINS:
        ep = make_episode(root, slug, BASIC_SCENE, BASIC_DUR, slug, art=basic_art)
        out[slug] = {"ep": ep, "frames": snapshot(ep, times, root / f"{slug}-shots"), "times": times}
    return out


def frame_at(film, t, n=0):
    hits = [i for i, x in enumerate(film["times"]) if x == t]
    return film["frames"][hits[n]]


def expected_final(film, slug):
    skin = load_skin(slug)
    traced = film["ep"] / "build" / "traced"
    box_ink, box_fill = mask_alpha(traced / "box.ink.png"), mask_alpha(traced / "box.fill.png")
    wave = mask_alpha(traced / "wave.ink.png")
    frame_h, frame_w = 1080, 1920
    layers = []
    for mask, x, y, colour in ((box_fill, 200, 200, skin["highlight"]), (box_ink, 200, 200, skin["ink"]), (wave, 1000, 300, skin["ink"])):
        a = np.zeros((frame_h, frame_w))
        a[y:y + mask.shape[0], x:x + mask.shape[1]] = mask
        layers.append((a, hex_rgb(colour)))
    return layers


# ---------------------------------------------------------------- the brief's six

def test_seek_is_deterministic(basic):
    """Frames at t=2, 5, 2, 5, in one page: each pair matches. t=5 has a finished drawing in its layer and t=2 does not,
    so the second t=2 only matches if the backward seek really rebuilt the layer."""
    film = basic["cream"]
    assert np.abs(frame_at(film, 5, 0) - frame_at(film, 5, 1)).max() == 0, "t=5 painted differently after a seek back to t=2"
    assert np.abs(frame_at(film, 2, 0) - frame_at(film, 2, 1)).max() == 0, "t=2 painted differently after a seek ahead to t=5"
    assert np.abs(frame_at(film, 5, 0) - frame_at(film, 2, 0)).mean() > 0.1, "t=2 and t=5 are the same picture, so this proves nothing"


@pytest.mark.parametrize("slug", SKINS)
def test_final_frame_matches_mask_composite(basic, slug):
    """End of film equals the tinted art within one level, on every pixel the art covers and every pixel it does not.

    The board's circuit traces are drawn under the art, so that skin is compared on the art's own pixels only."""
    film = basic[slug]
    frame = frame_at(film, 12.9)
    skin = load_skin(slug)
    layers = expected_final(film, slug)
    # the rule is a vector mark with no mask to compare to, so it is left out here
    want = composite(hex_rgb(skin["board"]), layers)
    region = np.ones(frame.shape[:2], bool)
    region[770:830, 150:1450] = False
    if skin["circuit_traces"]:
        region &= np.max([a for a, _ in layers], axis=0) > 0.99
    diff = np.abs(frame - want).max(axis=-1)[region]
    assert diff.max() <= 1, f"{(diff > 1).sum()} px differ by more than 1 level (worst {diff.max()})"


def test_skin_swap_recolours_same_jobs(basic):
    """Same scene, same masks, two skins: the board pixel equals each skin's hex and the job list is unchanged."""
    jobs = {}
    for slug in SKINS:
        film = basic[slug]
        data = json.loads((film["ep"] / "build" / "jobs.json").read_text())
        jobs[slug] = [(j["kind"], j["id"], j["t0"], j["t1"], j["bbox"]) for j in data["jobs"]]
        board = frame_at(film, 0)
        skin = load_skin(slug)
        # a corner with no art; on the traces skin the board's most common colour is still the hex
        pixels, counts = np.unique(board.reshape(-1, 3), axis=0, return_counts=True)
        assert np.array_equal(pixels[counts.argmax()], hex_rgb(skin["board"])), f"{slug}: board is {pixels[counts.argmax()]}"
        # ink: the middle of the box's top edge at the finish, in this skin's ink colour
        final = frame_at(film, 12.9)
        assert np.abs(final[220, 400] - hex_rgb(skin["ink"])).max() <= 1, f"{slug}: ink is {final[220, 400]}"
        assert np.abs(final[350, 400] - hex_rgb(skin["highlight"])).max() <= 1, f"{slug}: fill is {final[350, 400]}"
    assert jobs[SKINS[0]] == jobs[SKINS[1]]


def real_label(traced, text, size=120, pen_width=None):
    """A real Inter label from the real tracer, which needs the trace venv (scikit-image)."""
    python = ENGINE / ".venv" / "bin" / "python"
    assert python.exists(), f"{python} is missing, and labels need scikit-image. Fix: create the trace venv (requirements-trace.txt)."
    code = (
        "import json, sys; from pathlib import Path; sys.path.insert(0, sys.argv[1]); import labels; "
        "d = labels.trace_label(sys.argv[3], Path(sys.argv[2]), 'word', int(sys.argv[4])); "
        "Path(sys.argv[2], 'word.json').write_text(json.dumps(d))"
    )
    subprocess.run([str(python), "-I", "-c", code, str(ENGINE), str(traced), text, str(size)], check=True, capture_output=True, text=True)
    if pen_width:
        data = json.loads((traced / "word.json").read_text())
        data["pen_width"] = pen_width
        (traced / "word.json").write_text(json.dumps(data))


LABEL_SCENE = "S.text('word', {x: 300, y: 300, color: 'solution'});\nS.draw('word', 1, 5);\n"


@pytest.fixture(scope="module")
def label_film(tmp_path_factory):
    return make_episode(tmp_path_factory.mktemp("label"), "ep", LABEL_SCENE, 8, "cream", art=lambda traced: real_label(traced, "illinois"))


def test_inter_rendered(label_film, tmp_path):
    """Label pixels equal the trace masks in the label's colour, and no font is loaded in the browser at all."""
    ep = label_film
    final = snapshot(ep, [7.5], tmp_path / "shots")[0]
    mask = mask_alpha(ep / "build" / "traced" / "word.ink.png")
    skin = load_skin("cream")
    h, w = mask.shape
    want = composite(hex_rgb(skin["board"]), [(mask, hex_rgb(skin["solution"]))])
    diff = np.abs(final[300:300 + h, 300:300 + w] - want).max(axis=-1)
    assert diff.max() <= 1, f"worst {diff.max()} levels off the mask"
    assert probe(ep, {})["fonts"] == 0, "a font was loaded in the browser; labels must come from their masks"
    page = (ep / "film" / "assets" / "runtime.js").read_text() + (ep / "film" / "index.html").read_text()
    assert "fillText" not in page and "font-family" not in page and "@font-face" not in page


def test_no_radial_gradient_in_film(basic):
    film = basic["chalkboard"]["ep"] / "film"
    files = [film / "index.html", film / "assets" / "runtime.js", ENGINE / "js" / "runtime.js"]
    source = "\n".join(p.read_text() for p in files)
    assert "createRadialGradient" not in source and "radial-gradient" not in source


STRESS_BOARDS = 5
STRESS_DRAWINGS_PER_BOARD = 9
STRESS_DUR = 300


def stress_art(traced):
    """Nine different 48-stroke drawings per board, with masks the size of real art, so drawing them all each frame would show."""
    for b in range(STRESS_BOARDS):
        for i in range(STRESS_DRAWINGS_PER_BOARD):
            strokes = []
            for k in range(48):
                y = 12 + k * 11
                x0 = 12 + (k * 37 + i * 11 + b * 5) % 120
                strokes.append([[x0 + x, y + 4 * math.sin(x / 15 + k + i)] for x in range(0, 300, 30)])
            strokes = [[[x * 1.8, y * 1.8] for x, y in stroke] for stroke in strokes]   # 1008 px, the size of real traced art
            line_art(traced, f"b{b}d{i}", 1008, 1008, strokes, width=9, pen_width=13)


def stress_scene():
    """Five boards side by side. The camera visits each in turn and the film ends on a pull-back over all of them."""
    lines, t = [], 2.0
    per = (STRESS_DUR - 10) / (STRESS_BOARDS * STRESS_DRAWINGS_PER_BOARD)
    for b in range(STRESS_BOARDS):
        bx = b * 2400
        lines.append(f"S.cam({t - 1:.3f}, {bx + 960}, 540, 1, 1);" if b else "S.view(960, 540, 1);")
        for i in range(STRESS_DRAWINGS_PER_BOARD):
            x, y = bx + 40 + (i % 3) * 620, -50 + (i // 3) * 400
            lines.append(f"S.art('b{b}d{i}', {{x: {x}, y: {y}, w: 400}});")
            lines.append(f"S.draw('b{b}d{i}', {t:.3f}, {t + per - 1.2:.3f});")
            t += per
    lines.append(f"S.cam({STRESS_DUR - 6}, {2 * 2400 + 960}, 540, 0.15, 3);")
    return "\n".join(lines)


@pytest.fixture(scope="module")
def stress(tmp_path_factory):
    return make_episode(tmp_path_factory.mktemp("stress"), "ep", stress_scene(), STRESS_DUR, "cream", art=stress_art)


@pytest.mark.slow
def test_stress_fixture_is_what_it_claims(stress):
    data = json.loads((stress / "film" / "assets" / "film-data.js").read_text()[len("window.FILM = "):-2])
    assert sum(len(a["strokes"]) for a in data["art"].values()) >= 2000
    assert data["dur"] == pytest.approx(300)
    assert len(data["art"]) == STRESS_BOARDS * STRESS_DRAWINGS_PER_BOARD


@pytest.mark.slow
def test_late_frames_not_slower(stress):
    """Review Focus 4: a frame at t=280 costs within 1.5x of one at t=20, with four boards of finished drawings behind it."""
    frames = 90
    early = [20 + i / 30 for i in range(frames)]
    late = [280 + i / 30 for i in range(frames)]
    pullback = [297 + i / 30 for i in range(frames)]      # every board in view at once, 45 finished drawings
    result = probe(stress, {"runs": [early, late, pullback, early, late, pullback]})
    # the first pass bakes what came before: the costs under test are the steady ones of the second pass
    e, l, p = (float(np.median(r[10:])) for r in result["runs"][3:])
    assert result["boards"] == STRESS_BOARDS, f"expected one layer per board, got {result['boards']}"
    assert l <= e * 1.5, f"t=280 costs {l:.2f} ms a frame, t=20 costs {e:.2f} ms"
    assert p <= e * 1.5, f"the pull-back over all five boards costs {p:.2f} ms a frame, t=20 costs {e:.2f} ms"


# ---------------------------------------------------------------- the pen

def test_frame_zero_is_a_clean_board(basic):
    frame = frame_at(basic["cream"], 0)
    assert np.abs(frame - hex_rgb(load_skin("cream")["board"])).max() == 0, "something is on the board at t=0"


def test_reveal_runs_in_order_and_stops_at_the_pen(tmp_path_factory, tmp_path):
    """Half way through the first stroke, its first half is inked and nothing past the pen is."""
    scene = "S.marks('rule', [[[200, 500], [1400, 500]], [[200, 700], [1400, 700]]], {color: 'problem', w: 12});\nS.draw('rule', 1, 5);\n"
    ep = make_episode(tmp_path_factory.mktemp("order"), "ep", scene, 7, "cream")
    mid = snapshot(ep, [1.8], tmp_path / "shots")[0]
    colour = hex_rgb(load_skin("cream")["problem"])
    row = np.abs(mid[500] - colour).max(axis=-1) < 12
    second = np.abs(mid[700] - colour).max(axis=-1) < 12
    drawn = np.nonzero(row)[0]
    assert drawn.size, "no ink on the first stroke"
    assert drawn[0] <= 205 and 300 < drawn[-1] < 1400, f"first stroke runs {drawn[0]} to {drawn[-1]}"
    assert not second.any(), "the second stroke started before the first ended"


@pytest.fixture(scope="module")
def tip_film(tmp_path_factory):
    """A long straight stroke drawn at board scale 1, then again after a pull-back to half scale."""
    scene = """
S.marks('a', [[[100, 300], [1500, 300]]], {color: 'problem', w: 10});
S.marks('b', [[[100, 300], [3100, 300]]], {color: 'solution', w: 10});
S.draw('a', 1, 3);
S.cam(4, 1600, 1000, 0.5, 0.5);
S.draw('b', 5, 9);
"""
    root = tmp_path_factory.mktemp("tip")
    ep = make_episode(root, "ep", scene, 11, "cream")
    return ep, snapshot(ep, [2, 7], root / "shots")


def hand_error(frame, tip_x, tip_y, k, spec, png):
    """Mean difference between the frame and the hand PNG at scale k with its tip at (tip_x, tip_y), opaque pixels only."""
    im = Image.open(png).convert("RGBA")
    im = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS)
    a = np.asarray(im, float)
    left, top = round(tip_x - spec["tip"][0] * k), round(tip_y - spec["tip"][1] * k)
    ys, xs = np.nonzero(a[..., 3] > 250)
    ys_f, xs_f = ys + top, xs + left
    keep = (ys_f >= 0) & (ys_f < frame.shape[0]) & (xs_f >= 0) & (xs_f < frame.shape[1])
    return float(np.abs(frame[ys_f[keep], xs_f[keep]] - a[ys[keep], xs[keep], :3]).mean())


# the pen half way along each stroke: a at board scale 1; b after the pull-back to 0.5, centred on (1600, 1000)
PEN_ON_SCREEN = [(800, 300), (960 + 0.5 * (100 + 1500 - 1600), 540 + 0.5 * (300 - 1000))]


@pytest.mark.parametrize("which", [0, 1])
def test_hand_sits_on_the_pen_at_its_own_size(tip_film, which):
    """The picture of the hand lands exactly on the pen, same size at scale 1 and after a pull-back to 0.5."""
    frame = tip_film[1][which]
    x, y = PEN_ON_SCREEN[which]
    spec = json.loads((ENGINE / "hands" / "hands.json").read_text())["dark"]
    png = ENGINE / "hands" / spec["file"]
    at_tip = hand_error(frame, x, y, spec["scale"], spec, png)
    assert at_tip < 7, f"the hand is not at the pen: {at_tip:.1f} levels off"
    for dx, dy in ((12, 0), (-12, 0), (0, 12), (0, -12)):
        assert hand_error(frame, x + dx, y + dy, spec["scale"], spec, png) > at_tip + 3, "the match is not sharp, so it proves nothing"
    assert hand_error(frame, x, y, spec["scale"] * 1.1, spec, png) > at_tip + 3, "a bigger hand fits as well, so size is unproved"


def test_hand_scales_with_frame_width_on_a_vertical_frame(tmp_path_factory, tmp_path):
    """On a 1080-wide frame the hand is 1080/1920 of its size, its tip on the pen, and its sleeve still leaves the frame."""
    scene = "S.marks('a', [[[100, 400], [900, 400]]], {color: 'problem', w: 10});\nS.draw('a', 1, 3);\n"
    ep = make_episode(tmp_path_factory.mktemp("vertical"), "ep", scene, 5, "cream", frame="1080x1920")
    frame = snapshot(ep, [2], tmp_path / "shots")[0]
    assert frame.shape[:2] == (1920, 1080)
    spec = json.loads((ENGINE / "hands" / "hands.json").read_text())["dark"]
    png = ENGINE / "hands" / spec["file"]
    k = spec["scale"] * 1080 / 1920
    at_tip = hand_error(frame, 500, 400, k, spec, png)
    assert at_tip < 8, f"the hand is not at the pen at frame scale: {at_tip:.1f} levels off"
    assert hand_error(frame, 500, 400, spec["scale"], spec, png) > at_tip + 3, "the 1920-wide size fits as well"
    board = hex_rgb(load_skin("cream")["board"])
    edge = (np.abs(frame[:, -1] - board).max(axis=-1) > 30).sum() + (np.abs(frame[-1] - board).max(axis=-1) > 30).sum()
    assert edge > 40, "the sleeve stops inside the vertical frame"


def test_hand_shadow_fades_out_without_an_edge(tip_film):
    """The soft shadow around the hand fades to the board: no step between neighbouring pixels of bare board or shadow."""
    frame = tip_film[1][0]
    board = hex_rgb(load_skin("cream")["board"])
    # the pale outer part of the shadow, well clear of the hand's own keyed edge
    shadow_or_board = ndi.binary_erosion(np.abs(frame - board).max(axis=-1) < 15, iterations=6)
    assert (np.abs(frame - board).max(axis=-1)[shadow_or_board] > 3).sum() > 2000, "no shadow to test"
    steps = [np.abs(np.diff(frame, axis=axis)).max(axis=-1) for axis in (0, 1)]
    worst = max(steps[0][shadow_or_board[:-1] & shadow_or_board[1:]].max(), steps[1][shadow_or_board[:, :-1] & shadow_or_board[:, 1:]].max())
    assert worst <= 2, f"a {worst}-level step in the shadow: its blur is being cut off"


def test_hand_exits_on_a_long_gap_and_stays_on_a_short_one(basic):
    """wave ends at 6 and the rule starts at 9: at 7.5 the hand is gone. box to wave is 0.4 s: at 3.4 it is on screen."""
    film = basic["cream"]
    skin = load_skin("cream")
    gone = frame_at(film, 7.5)
    want = composite(hex_rgb(skin["board"]), expected_final(film, "cream"))
    assert np.abs(gone - want).max() <= 1, "something beyond the finished art is on screen at 7.5 s"
    travelling = frame_at(film, 3.4)
    skin_tone = ((travelling[..., 0] > 170) & (travelling[..., 2] < 170) & (travelling[..., 0] - travelling[..., 2] > 40)).sum()
    assert skin_tone > 5000, f"only {skin_tone} px of hand on screen between two jobs, gap 0.4 s"


def test_hand_moves_like_a_hand_frame_to_frame(basic):
    """Every 30 fps frame of the basic film: no hand on the opening frames, no teleport between frames, the lift stays
    0-1 and changes smoothly, and the hand appears or vanishes only from beyond the frame edge."""
    ep = basic["cream"]["ep"]
    # sampled at 120 a second: the fastest thing allowed is a pen lift at HOP_SPEED (6000 px/s), eased, so under 100 px a step
    times = [i / 120 for i in range(int(BASIC_DUR * 120) + 1)]
    hand = probe(ep, {"hand": times})["hand"]
    assert not hand[0]["on"], "the first frame has no hand flying in from a default spot"
    for a, b, t in zip(hand, hand[1:], times[1:]):
        assert 0 <= b["lift"] <= 1
        if a["on"] and b["on"]:
            assert math.hypot(b["x"] - a["x"], b["y"] - a["y"]) < 100, f"the hand jumps at {t:.3f} s: {a} -> {b}"
            assert abs(b["lift"] - a["lift"]) < 0.1, f"the lift jumps at {t:.3f} s: {a} -> {b}"
        elif a["on"] != b["on"]:
            edge = a if a["on"] else b
            assert edge["x"] > 1920 or edge["y"] > 1080, f"the hand pops in or out on screen at {t:.3f} s: {edge}"
    drawing = [h for h, t in zip(hand, times) if 1.2 < t < 3.0]
    assert all(h["on"] for h in drawing), "the hand stays while the box is drawn"
    assert sum(h["lift"] < 0.01 for h in drawing) > 0.8 * len(drawing), "and its pen is on the paper but for the lift to the fill"


@pytest.mark.parametrize("first", [0.0, 0.1, 0.45])
def test_no_hand_at_frame_0_however_soon_the_first_job(tmp_path, first):
    """A first job at 0, inside the hand's shortest entry, or just past it: frame 0 shows no hand, the hand comes in from
    beyond the frame edge without a jump, and it is on the pen by max(start, entry)."""
    scene = f"S.art('box', {{x: 760, y: 390}});\nS.draw('box', {first}, {first + 2});\n"
    ep = make_episode(tmp_path, f"first{int(first * 100)}", scene, 4, "cream", mode="section", art=basic_art)
    times = [i / 120 for i in range(0, 121)]
    hand = probe(ep, {"hand": times})["hand"]
    assert not hand[0]["on"], f"the hand is on frame 0: {hand[0]}"
    for a, b, t in zip(hand, hand[1:], times[1:]):
        if a["on"] and b["on"]:
            assert math.hypot(b["x"] - a["x"], b["y"] - a["y"]) < 100, f"the hand jumps at {t:.3f} s: {a} -> {b}"
        elif b["on"] and not a["on"]:
            assert b["x"] > 1920 or b["y"] > 1080, f"the hand pops in on screen at {t:.3f} s: {b}"
    landed = max(first, 0.3) + 1 / 120
    after = [h for h, t in zip(hand, times) if t > landed + 0.05]
    assert after and all(h["on"] and h["x"] < 1920 and h["y"] < 1080 for h in after), "the hand is on the board once it has come in"


CORNERS = {
    "top-left": (40, 40), "top-right": (1880, 40), "bottom-left": (40, 1040), "bottom-right": (1880, 1040),
    "centre": (960, 540), "top-middle": (960, 40), "left-middle": (40, 540),
}
# set between the flawed strip (seam 2.0, wander 0.11, widening -15, blur 1.75, repeat 0.93) and the fixed one (0.64, 0.83, 14, 3.5, 0.05)
SEAM_MAX, JOIN_STEP_MAX, WANDER_MIN, BLUR_MIN, REPEAT_MAX = 1.2, 5, 0.4, 2.5, 0.5
ARM_ON_SCREEN = {"top-left", "centre", "top-middle", "left-middle"}   # the sleeve itself shows; elsewhere the hand leaves first


@pytest.fixture(scope="module", params=["cream", "chalkboard"])
def corner_film(request, tmp_path_factory):
    """A small mark at each position, with a pause on each, on each hand. Circuit traces stay in: the arm must beat them too."""
    lines, times, t = [], {}, 1.0
    for name, (x, y) in CORNERS.items():
        id = name.replace("-", "_")
        lines.append(f"S.marks('{id}', [[[{x}, {y}], [{x + 1}, {y}]]], {{color: 'problem', w: 6}});")
        lines.append(f"S.draw('{id}', {t}, {t + 1});")
        times[name] = t + 0.5
        t += 1.3
    root = tmp_path_factory.mktemp("corner")
    ep = make_episode(root, "ep", "\n".join(lines), t + 2, request.param)
    frames = snapshot(ep, list(times.values()), root / "shots")
    return request.param, dict(zip(times, frames))


@pytest.mark.parametrize("corner", CORNERS)
def test_sleeve_runs_off_frame_from_every_position(corner_film, corner):
    """Wherever the tip is, the hand's connected shape reaches the frame edge, and where the sleeve is on screen it leaves
    the frame as wide as a forearm: no sleeve end, no thin sliver, no hard cut inside the frame."""
    slug, frames = corner_film
    skin = load_skin(slug)
    mask = ndi.binary_opening(np.abs(frames[corner] - hex_rgb(skin["board"])).max(axis=-1) > 30, iterations=2)
    labelled, n = ndi.label(mask)
    assert n, "no hand on screen"
    shape = labelled == 1 + int(np.argmax(ndi.sum(mask, labelled, range(1, n + 1))))
    right, bottom = int(shape[:, -1].sum()), int(shape[-1].sum())
    assert right + bottom > 0, f"{corner}: the hand stops inside the frame"
    if corner in ARM_ON_SCREEN:
        assert max(right, bottom) > 120, f"{corner}: the arm meets the frame edge only {max(right, bottom)} px wide (right {right}, bottom {bottom})"


def sleeve_profile(frame, spec, arm, tip=(40, 40)):
    """Walks the forearm from just before the PNG's cut toward the elbow. Returns stations (frame px along the arm), the
    lower and upper edge offsets at each, the edge's blur width (px, 10% to 90%), and centre-line brightness."""
    k = spec["scale"]
    axis = np.array(arm["axis"])
    normal = np.array([axis[1], -axis[0]])
    p1, p2 = np.array(arm["p1"]), np.array(arm["p2"])
    start = np.array(tip) + ((p1 + p2) / 2 - np.array(spec["tip"])) * k
    stations = np.arange(-60.0, 900.0, 6.0)
    across = np.arange(-120.0, 120.0, 0.25)
    grey = frame.mean(axis=-1)
    low, high, blur, centre = [], [], [], []
    for u in stations:
        points = start + axis * u + normal[None, :] * across[:, None]
        line = ndi.map_coordinates(grey, [points[:, 1], points[:, 0]], order=1)
        on = line > 70
        mid = len(across) // 2
        i = mid
        while i > 0 and on[i]:
            i -= 1
        j = mid
        while j < len(across) - 1 and on[j]:
            j += 1
        low.append(across[i])
        high.append(across[j])
        tail = line[j:j + 48]                       # the upper edge, outward from the 70-level crossing
        head = line[max(0, j - 48):j]
        level = float(np.median(head)) if len(head) else 0
        lo_i = np.argmax(np.r_[head, tail] < level * 0.9)
        hi_i = np.argmax(np.r_[head, tail] < level * 0.15)
        blur.append((hi_i - lo_i) * 0.25)
        centre.append(float(line[mid - 120:mid + 120].mean()))
    return stations, np.array(low), np.array(high), np.array(blur), np.array(centre)


def sleeve_metrics(frame, slug="chalkboard"):
    """The numbers the sleeve flaw was judged by, on a frame with the tip at the top left of a dark board."""
    import film
    spec = json.loads((ENGINE / "hands" / "hands.json").read_text())[load_skin(slug)["hand"]]
    arm = film.measure_arm(ENGINE / "hands" / spec["file"])
    u, low, high, blur, centre = sleeve_profile(frame, spec, arm)
    join = (u > -40) & (u < 120)
    past = u > 150
    fit = lambda edge: edge[past] - np.polyval(np.polyfit(u[past], edge[past], 1), u[past])
    width = high - low
    lag = round(arm["slab_len"] * 2 * spec["scale"] / 6)   # one repeat of the cloth, in stations
    c = centre[past] - ndi.uniform_filter1d(centre[past], 40)
    # the PNG's bottom cut, as a row of the frame: how much harder is the jump across it than across a row nearby
    grey = frame.mean(axis=-1)
    h = Image.open(ENGINE / "hands" / spec["file"]).height
    row = round(40 + (h - spec["tip"][1]) * spec["scale"])
    x0, x1 = round(40 + (arm["p1"][0] - spec["tip"][0]) * spec["scale"]) + 10, round(40 + (arm["p2"][0] - spec["tip"][0]) * spec["scale"]) - 10
    jump = lambda y: float(np.abs(grey[y - 1, x0:x1].mean() - grey[y + 1, x0:x1].mean()))
    return {
        "seam": jump(row),
        "join_step": float(np.abs(np.diff(high[join])).max()),
        "wander": float(np.std(fit(high))),
        "widening": float(width[u > 750].mean() - width[(u > 150) & (u < 300)].mean()),
        "blur": float(np.median(blur[past])),
        "repeat": float(np.corrcoef(c[:-lag], c[lag:])[0, 1]),
    }


def test_sleeve_joins_and_runs_like_a_forearm(corner_film):
    """On the dark board, tip top left: no notch at the join, not a ruled plank, wider toward the elbow, soft edges, no strong repeat."""
    slug, frames = corner_film
    if slug != "chalkboard":
        pytest.skip("edges are measured against the dark board; the light board is judged by eye in the report")
    m = sleeve_metrics(frames["top-left"])
    assert m["seam"] <= SEAM_MAX, f"the PNG's cut shows as a {m['seam']:.1f}-level line across the sleeve: {m}"
    assert m["join_step"] <= JOIN_STEP_MAX, f"a {m['join_step']:.1f} px step in the upper edge at the join: {m}"
    assert m["wander"] >= WANDER_MIN, f"the edge is ruled: {m}"
    assert 3 <= m["widening"] <= 50, f"the arm should widen very slightly toward the elbow: {m}"
    assert m["blur"] >= BLUR_MIN, f"the strip's edge is hard: {m}"
    assert m["repeat"] <= REPEAT_MAX, f"the cloth repeats visibly: {m}"


def test_sleeve_colour_comes_from_the_png(corner_film):
    """Well past the PNG's cut on the forearm, the strip has the sleeve's measured colour."""
    slug, frames = corner_film
    import film
    spec = json.loads((ENGINE / "hands" / "hands.json").read_text())[load_skin(slug)["hand"]]
    arm = film.measure_arm(ENGINE / "hands" / spec["file"])
    frame = frames["top-left"]
    k = spec["scale"]
    mid = np.array(arm["p1"]) + (np.array(arm["p2"]) - np.array(arm["p1"])) / 2
    tip_png = np.array(spec["tip"])
    point = np.array(CORNERS["top-left"]) + (mid - tip_png) * k + np.array(arm["axis"]) * 200
    x, y = int(point[0]), int(point[1])
    patch = frame[y - 15:y + 15, x - 15:x + 15].reshape(-1, 3).mean(axis=0)
    assert np.abs(patch - np.array(arm["colour"])).max() < 30, f"strip {patch} vs sleeve {arm['colour']}"


def test_label_reveal_stays_in_its_own_column(tmp_path_factory, tmp_path):
    """A label has one pen width, wide enough for its widest letter. While the first letter is written, the next letter's
    ink stays hidden, though the pen reaches it. Real Inter, a tight pair, and a pen widened so the reach is not marginal."""
    ep = make_episode(tmp_path_factory.mktemp("column"), "ep", LABEL_SCENE, 8, "cream", art=lambda traced: real_label(traced, "rv", pen_width=70))
    data = json.loads((ep / "build" / "traced" / "word.json").read_text())
    strokes, glyphs = data["strokes"], data["glyphs"]

    def length(a, b):
        return sum(math.dist(s[i], s[i + 1]) for s in strokes[a:b] for i in range(len(s) - 1))

    t = 1 + 4 * 0.95 * length(*glyphs[0]) / length(0, len(strokes))   # hops take a little of the time, so this is inside the r
    frame = snapshot(ep, [t], tmp_path / "shots")[0]
    mask = mask_alpha(ep / "build" / "traced" / "word.ink.png")
    h, w = mask.shape
    first_x = [p[0] for s in strokes[glyphs[0][0]:glyphs[0][1]] for p in s]
    second_x = [p[0] for s in strokes[glyphs[1][0]:glyphs[1][1]] for p in s]
    boundary = (max(first_x) + min(second_x)) / 2
    inked = np.abs(frame[300:300 + h, 300:300 + w] - hex_rgb(load_skin("cream")["solution"])).max(axis=-1) < 25
    past = np.arange(w) > boundary + 2
    assert (mask[:, past] > 0.5).any() and min(second_x) - max(first_x) < 35, "the pen could not reach the next letter, so this proves nothing"
    assert not (inked & (mask > 0.5))[:, past].any(), "ink past the first letter's column is showing while the first letter is written"
    assert (inked & (mask > 0.5))[:, ~past].sum() > 200, "the first letter has hardly any ink, so this proves nothing"


# ---------------------------------------------------------------- real assets, never tinted

def test_logo_and_subscribe_keep_their_own_colours(tmp_path_factory, tmp_path):
    """On both skins the logo shows its own pixels and the subscribe graphic is YouTube red."""
    colour = (30, 120, 200, 255)

    def logo(traced):
        assets = traced.parents[1] / "assets"
        assets.mkdir()
        Image.new("RGBA", (200, 100), colour).save(assets / "brand.png")
        (assets / "vector.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><rect width="10" height="10" fill="rgb(30,120,200)"/></svg>')

    scene = "S.logo('assets/brand.png', 300, 300, 100, 1);\nS.logo('assets/vector.svg', 800, 300, 100, 2);\nS.subscribe(3);\n"
    for slug in SKINS:
        ep = make_episode(tmp_path_factory.mktemp("logo"), "ep", scene, 5, slug, art=logo)
        frame = snapshot(ep, [4.5], tmp_path / slug)[0]
        assert np.abs(frame[350, 400] - np.array(colour[:3])).max() <= 1, f"{slug}: the PNG logo is {frame[350, 400]}"
        assert np.abs(frame[350, 850] - np.array(colour[:3])).max() <= 1, f"{slug}: the SVG logo is {frame[350, 850]}"
        red = (np.abs(frame[900:] - np.array([255, 0, 0])).max(axis=-1) <= 2).sum()
        assert red > 5000, f"{slug}: only {red} px of YouTube red in the lower band"


def test_a_plate_makes_a_black_logo_readable_on_the_dark_skin_without_touching_the_logo(tmp_path_factory, tmp_path):
    """A black logo vanishes on a near-black board; {plate: true} sits it on a flat plate in the skin's ink
    colour. The plate is flat (no glow), rounded, appears with the logo, and every logo pixel stays exactly what the file says."""
    black, blue = (0, 0, 0), (30, 120, 200)

    def logo(traced):
        assets = traced.parents[1] / "assets"
        assets.mkdir()
        image = Image.new("RGBA", (200, 100), black + (255,))
        image.paste(Image.new("RGBA", (100, 100), blue + (255,)), (100, 0))     # half black, half a real brand colour
        image.save(assets / "mark.png")

    scene = "S.logo('assets/mark.png', 300, 300, 100, 1, {plate: true});\nS.logo('assets/mark.png', 900, 300, 100, 2, {id: 'bare'});\n"
    ep = make_episode(tmp_path_factory.mktemp("plate"), "ep", scene, 5, "chalkboard", art=logo)
    skin = load_skin("chalkboard")
    ink, board = hex_rgb(skin["ink"]), hex_rgb(skin["board"])
    before, after = snapshot(ep, [0.5, 4.5], tmp_path / "shots")
    px = lambda frame, x, y: frame[y, x]
    assert np.abs(px(before, 294, 350) - board).max() <= 2, "the plate is on the board before its logo arrives"
    assert np.abs(px(after, 294, 350) - ink).max() <= 1, f"the plate's margin is {px(after, 294, 350)}, not the skin's ink {ink}"
    assert np.abs(px(after, 290, 350) - ink).max() <= 1 and np.abs(px(after, 298, 350) - ink).max() <= 1, "the plate is flat to its edge: no gradient, no glow"
    assert np.abs(px(after, 280, 350) - board).max() <= 2, "and nothing spills past the plate (no shadow, no bloom)"
    assert np.abs(px(after, 340, 350) - np.array(black)).max() <= 1, f"the logo's black stays black: {px(after, 340, 350)}"
    assert np.abs(px(after, 440, 350) - np.array(blue)).max() <= 1, f"the logo's own colour stays untinted: {px(after, 440, 350)}"
    assert np.abs(px(after, 506, 350) - ink).max() <= 1 and np.abs(px(after, 520, 350) - board).max() <= 2, "the plate runs 12% of the logo's height (12 px) past the logo"
    assert np.abs(px(after, 289, 289) - board).max() <= 2, "the plate's corner is rounded: the pixel at the corner of its box is board"
    assert np.abs(px(after, 940, 350) - np.array(black)).max() <= 1 and np.abs(px(after, 894, 350) - board).max() <= 2, "a logo without a plate has none"
    contrast = np.abs(px(after, 340, 350) - px(after, 294, 350)).max()
    assert contrast > 200, f"black on the plate reads at {contrast} of 255; on the bare board it reads at {np.abs(px(after, 940, 350) - board).max()}"


# ---------------------------------------------------------------- the build

def test_composition_is_picture_only_and_passes_check(basic):
    film = basic["cream"]["ep"] / "film"
    page = (film / "index.html").read_text()
    assert "<audio" not in page and "<video" not in page
    assert 'data-composition-id="main"' in page and 'window.__timelines["main"]' in page
    assert re.search(r'data-duration="13(\.0+)?"', page)
    r = subprocess.run(HF + ["check", str(film), "--json"], capture_output=True, text=True, env=env())
    report = json.loads(r.stdout[r.stdout.index("{"):])
    errors = report.get("errors") or report.get("errorCount") or report.get("lint", {}).get("errorCount")
    assert not errors, f"hyperframes check found errors: {r.stdout[:1500]}"


def test_runtime_and_tips_share_one_pen(tmp_path_factory):
    """The hand the runtime draws is exactly where jobs.json's tips say the pen is, at every sample, hops included.
    The art is scaled 2x so its lifts run long enough that their time depends on the scale, which both sides must use."""
    # uneven on purpose: with equal strokes the samples land at the same point of each stroke whatever the hops cost
    strokes = [[[20 + i * 90, 40], [60 + i * 90, 60 + (i * i * 47) % 330]] for i in range(8)]
    ep = make_episode(tmp_path_factory.mktemp("parity"), "ep", "S.art('hops', {x: 100, y: 100, w: 1600});\nS.draw('hops', 1, 3);\n", 5, "cream",
                      art=lambda traced: line_art(traced, "hops", 800, 400, strokes))
    job = json.loads((ep / "build" / "jobs.json").read_text())["jobs"][0]
    assert job["hop_time"] > 0.1
    inside = [t for t in job["tips"] if t[0] < job["t1"]]
    hand = probe(ep, {"hand": [t[0] for t in inside]})["hand"]
    for (t, x, y), h in zip(inside, hand):
        assert abs(h["x"] - x) < 0.02 and abs(h["y"] - y) < 0.02, f"at {t}: tip says {x}, {y}, the runtime draws {h}"


def test_awkward_asset_names_still_load(tmp_path_factory, tmp_path):
    """A # or ? in a filename is part of the name, not the end of the URL: a logo and a drawing with them both appear."""
    colour = (30, 120, 200)

    def art(traced):
        assets = traced.parents[1] / "assets"
        assets.mkdir()
        Image.new("RGBA", (200, 100), colour + (255,)).save(assets / "our logo #1?.png")
        line_art(traced, "car#2?", 200, 200, [[[20, 100], [180, 100]]])

    scene = "S.logo('assets/our logo #1?.png', 300, 300, 100, 1);\nS.art('car#2?', {x: 800, y: 300});\nS.draw('car#2?', 2, 3);\n"
    ep = make_episode(tmp_path_factory.mktemp("names"), "ep", scene, 5, "cream", art=art)
    frame = snapshot(ep, [4.5], tmp_path / "shots")[0]
    assert np.abs(frame[350, 400] - np.array(colour)).max() <= 1, f"the logo is {frame[350, 400]}"
    assert np.abs(frame[400, 900] - hex_rgb(load_skin("cream")["ink"])).max() <= 1, f"the drawing's ink is {frame[400, 900]}"


@pytest.mark.parametrize("damage,message", [
    ("no-list", "hands.json.*Restore it from git"),
    ("bad-list", "not valid JSON.*Restore it from git"),
    ("no-png", "does not exist.*Restore it from git"),
    ("bad-png", "cannot read.*Restore it from git"),
])
def test_hand_problems_state_cause_and_fix(tmp_path, monkeypatch, damage, message):
    import film
    engine = tmp_path / "engine"
    shutil.copytree(ENGINE / "hands", engine / "hands")
    monkeypatch.setattr(film, "ENGINE", engine)
    if damage == "no-list":
        (engine / "hands" / "hands.json").unlink()
    elif damage == "bad-list":
        (engine / "hands" / "hands.json").write_text("{")
    elif damage == "no-png":
        (engine / "hands" / "dark.png").unlink()
    else:
        (engine / "hands" / "dark.png").write_text("not a picture")
    ep = tmp_path / "ep"
    (ep / "build").mkdir(parents=True)
    (ep / "build" / "jobs.json").write_text(json.dumps({"jobs": [], "cams": [], "dur": 1, "frame": {"w": 1920, "h": 1080}, "skin": load_skin("cream")}))
    with pytest.raises(SystemExit, match=message):
        film.build(ep)


def test_build_refuses_missing_inputs(tmp_path):
    import film
    with pytest.raises(SystemExit, match="film step"):
        film.build(tmp_path)
    (tmp_path / "build").mkdir()
    jobs = {"jobs": [{"kind": "art", "id": "x", "src": "x", "fill_role": None}], "cams": [], "dur": 1, "frame": {"w": 1920, "h": 1080}, "skin": load_skin("cream")}
    (tmp_path / "build" / "jobs.json").write_text(json.dumps(jobs))
    with pytest.raises(SystemExit, match="`trace` step"):
        film.build(tmp_path)


@pytest.mark.parametrize("variant", ["dark", "light"])
def test_forearm_measure_finds_the_cut(variant):
    import film
    spec = json.loads((ENGINE / "hands" / "hands.json").read_text())[variant]
    png = ENGINE / "hands" / spec["file"]
    arm = film.measure_arm(png)
    w, h = Image.open(png).size
    assert arm["p1"][1] == h and arm["p2"][0] == w
    assert 0.5 < arm["axis"][0] < 0.9 and 0.4 < arm["axis"][1] < 0.85, "the forearm runs down and to the right"
    assert 200 < arm["width"] < 500 and arm["width"] / 2 <= arm["slab"][1] - arm["slab"][0] <= arm["width"]
    grey = np.array(arm["colour"])
    assert grey.max() - grey.min() < 30, f"the sleeve is grey; measured {grey}"
