"""Raster line art -> ordered pen strokes plus alpha-only masks.

    trace.trace_image(png, out_dir, id, line_weight=8.5, fill_role=None, flip=False) -> dict

Writes <id>.ink.png and <id>.fill.png, greyscale+alpha PNGs whose grey channel
is a constant 255: they hold coverage and no colour, so a skin change needs no
re-trace. Returns id, w, h, strokes, fill_role, scribble, and the two reveal
widths the runtime needs: pen_width (a pen this wide over every stroke uncovers
all of the ink mask) and scribble_width (the same for the scribble and the fill
mask).

Coordinates are canvas pixels at the source image's size: (0, 0) is the corner
of the top-left pixel, so pixel i's centre is i + 0.5 and x maps to w - x on a
flip.

Runs under .venv/bin/python (scikit-image). The stdlib also has a module called
`trace`: put this folder first on sys.path before importing this one.
"""
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi
from skimage.morphology import skeletonize

# Colour separation on a 0-1 scale, chosen on 17 proof drawings.
# Measured there: line cores sit at value 0.047 or darker (99.9th percentile), clean paper at 0.988 or brighter, fill
# bodies at value 0.659 and chroma 0.498 or more, and paper or ink in art with no fill never above chroma 0.031.
INK_MAX_VALUE = 0.51       # darker than this is line: a sweep of 0.35-0.65 left the fewest skeleton pixels uncovered here
FILL_MIN_SATURATION = 0.15 # chroma (max - min channel), not HSV saturation, so near-black grain never reads as colour:
                           # about 5x the paper's own and under a third of the palest fill measured
FILL_MIN_VALUE = 0.55      # a fill is also this bright; under it a coloured pixel is the blend where fill meets a black line
INK_SOLID, PAPER_CLEAR = 0.08, 0.92   # _soft_ink's knees: fully ink up to INK_SOLID, bare paper from PAPER_CLEAR

# Set against 14 real Flux images at 1024x1024 and 1500x500, which measured at most
# 62 strokes and 9.3% ink, with kept details from 31 pixels up. Test fixtures fail at 5329 strokes and 97% ink.
SPECK_MIN_AREA = 24        # ink islands under this many px are dirt: a 5 px blot; a deliberate dot one line weight wide is about 57
FILL_MIN_AREA = 100        # colour islands under this are JPEG fringe (measured at 2 px on the q55 test fixture); real fills were 2464 px and up
MAX_STROKES = 300          # more strokes than this is hatching, texture or noise, not a drawing
MAX_INK_COVERAGE = 0.30    # more of the image dark than this is a dark background, not line art
MAX_MEAN_LINE_WIDTH = 30   # non-solid ink per pixel of stroke; real art measured 5.4 to 17.5, a filled disc 31689

SMOOTH_TAPS = np.array([1, 4, 6, 4, 1]) / 16   # the stroke smoother's kernel
SMOOTH_MIN_POINTS = 5        # shorter strokes are left as they are
SCRIBBLE_SLANT = np.radians(-28)   # passes rise to the right, the way a right hand colours in

WEIGHT_TOLERANCE = 0.55      # px either way of line_weight/2 the source's own edge may sit: the median spread (IQR) of the
                             # proof lines' half-widths was 0.54 px, so a line's natural wobble survives and no more. At
                             # exactly 0.5 the band edge lands on a pixel boundary and shaves a row off a line already at
                             # the target weight (mask/source overlap 0.961 against 0.988 on the test drawing)

# A solid mass (hair, a black tyre) is not a line. It keeps its shape and gets zig-zagged in.
SOLID_MIN_LINE_WEIGHTS = 1.8   # half-width must reach this many line_weights...
SOLID_MIN_LINE_RATIO = 2.0     # ...and this many times the art's own typical half-width. On the proof art a line's widest point
                               # (a junction) was at most 1.75x its median and 1.88 line weights; real masses 2.4x and up

# Line-following, each value from a sweep over the proof art (strokes, uncovered skeleton px, pen-up travel):
STRAIGHT_THROUGH_MIN = 0.25  # cosine at a junction; a turn sharper than about 75 degrees lifts the pen (0.2-0.5 traced alike)
SPUR_FACTOR = 1.6            # branches under this many half-widths are skeleton whiskers; at 2.0 a real 52 px piece of
                             # the ballot box was pruned away, at 1.3-1.6 nothing real is lost
SIMPLIFY_TOLERANCE = 0.45    # px a simplified stroke may stray from the skeleton; 0.45 lost the least ink in the sweep
PRUNE_PASSES = 4             # whisker passes; every proof drawing settled by the second, and a pass that changes nothing ends it
PAGE_ACROSS = 0.15           # the first stroke is the one nearest the top, x weighing this much against y: least pen-up travel

EIGHT = np.ones((3, 3), bool)
NEIGHBOURS = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]


def drop_small(mask, min_area):
    """Remove 8-connected islands smaller than min_area pixels."""
    labelled, n = ndi.label(mask, structure=EIGHT)
    if not n:
        return mask
    keep = np.bincount(labelled.ravel()) >= min_area
    keep[0] = False
    return keep[labelled]


def write_mask(path, coverage):
    """Save 0-1 coverage as a PNG with no colour in it: grey 255 everywhere, coverage in alpha."""
    a = (np.clip(coverage, 0, 1) * 255 + 0.5).astype(np.uint8)
    Image.fromarray(np.dstack([np.full_like(a, 255), a])).save(path)


# ---- skeleton to graph -------------------------------------------------------

def _build_graph(skel):
    """Split a skeleton into nodes (line ends, junction clusters) and the pixel paths between them.

    Returns (node positions as (y, x), edges as [node_a, node_b, path], loops, dots).
    Loops are closed paths with no node on them; dots are lone pixels.
    """
    counts = ndi.convolve(skel.astype(np.uint8), np.array([[1, 1, 1], [1, 0, 1], [1, 1, 1]], np.uint8), mode="constant")
    counts = counts * skel
    node_of, positions = {}, []
    clusters, _ = ndi.label(counts >= 3, structure=EIGHT)
    members = {}
    for y, x in zip(*(c.tolist() for c in np.nonzero(clusters))):
        members.setdefault(int(clusters[y, x]), []).append((y, x))
    for pixels in members.values():
        positions.append(np.mean(pixels, axis=0))
        node_of.update((p, len(positions) - 1) for p in pixels)
    for p in zip(*(c.tolist() for c in np.nonzero(counts == 1))):
        positions.append(np.array(p, float))
        node_of[p] = len(positions) - 1

    on = set(zip(*(c.tolist() for c in np.nonzero(skel))))
    dots = list(zip(*(c.tolist() for c in np.nonzero(skel & (counts == 0)))))

    def around(p):
        return [q for q in ((p[0] + dy, p[1] + dx) for dy, dx in NEIGHBOURS) if q in on]

    edges, walked, direct = [], set(), set()
    for start, a in node_of.items():
        for q in around(start):
            if q in node_of:
                b = node_of[q]
                if b != a and (min(a, b), max(a, b)) not in direct:
                    direct.add((min(a, b), max(a, b)))
                    edges.append([a, b, []])
            elif q not in walked:
                path, prev, cur = [q], start, q
                walked.add(q)
                while True:
                    ahead = [r for r in around(cur) if r != prev]
                    at_node = [r for r in ahead if r in node_of]
                    if at_node:
                        end = node_of[at_node[0]]
                        break
                    free = [r for r in ahead if r not in walked]
                    if not free:
                        end = a
                        break
                    prev, cur = cur, free[0]
                    walked.add(cur)
                    path.append(cur)
                edges.append([a, end, path])

    loops = []
    for p in sorted(on - set(node_of) - walked - set(dots)):
        if p in walked:
            continue
        path, prev, cur = [p], None, p
        walked.add(p)
        while True:
            free = [r for r in around(cur) if r != prev and r not in walked]
            if not free:
                break
            prev, cur = cur, free[0]
            walked.add(cur)
            path.append(cur)
        loops.append(path + [p])
    return positions, edges, loops, dots


def _prune_spurs(positions, edges, half_width, spur_factor):
    """Remove the short whiskers skeletonising leaves at junctions and square line ends."""
    for _ in range(PRUNE_PASSES):
        degree = {}
        for a, b, _path in edges:
            degree[a] = degree.get(a, 0) + 1
            degree[b] = degree.get(b, 0) + 1
        at_node = {}
        for i, (a, b, _path) in enumerate(edges):
            if a == b or (degree[a] >= 3 and degree[b] == 1):
                at_node.setdefault(a, []).append(i)
            elif degree[b] >= 3 and degree[a] == 1:
                at_node.setdefault(b, []).append(i)
        drop = set()
        for node, candidates in at_node.items():
            y, x = np.round(positions[node]).astype(int)
            limit = spur_factor * half_width[y, x] + 2
            short = [i for i in candidates if len(edges[i][2]) < limit]
            kept_edges = sum(1 for a, b, _p in edges if a == node or b == node) - len(short)
            if kept_edges == 0 and short:  # every edge here is short: keep the longest, it is the shape
                short.remove(max(short, key=lambda i: len(edges[i][2])))
            drop.update(short)
        if not drop:
            return edges
        edges = [e for i, e in enumerate(edges) if i not in drop]
    return edges


def _edge_points(positions, edge):
    a, b, path = edge
    return [tuple(positions[a])] + [(float(y), float(x)) for y, x in path] + [tuple(positions[b])]


def _outward(points):
    """Unit direction leaving a node along a path that starts at it."""
    tail = np.asarray(points[min(10, len(points) - 1)], float) - np.asarray(points[0], float)
    n = np.hypot(*tail)
    return tail / n if n else tail


def _join_paths(positions, edges):
    """Chain edges through nodes. A two-way node always joins; at a real junction the straightest pair joins."""
    points = [_edge_points(positions, e) for e in edges]
    ends_at = {}
    for i, (a, b, _path) in enumerate(edges):
        ends_at.setdefault(a, []).append((i, 0))
        ends_at.setdefault(b, []).append((i, 1))
    partner = {}
    for ends in ends_at.values():
        if len(ends) == 2:
            partner[ends[0]], partner[ends[1]] = ends[1], ends[0]
            continue
        directions = {end: _outward(points[end[0]] if end[1] == 0 else points[end[0]][::-1]) for end in ends}
        scored = sorted(
            ((-float(directions[u] @ directions[v]), u, v) for k, u in enumerate(ends) for v in ends[k + 1:]),
            key=lambda t: -t[0],
        )
        for score, u, v in scored:
            if score >= STRAIGHT_THROUGH_MIN and u not in partner and v not in partner:
                partner[u], partner[v] = v, u

    used, chains = set(), []

    def follow(i, side):
        chain, cur, enter = [], i, side
        while True:
            used.add(cur)
            pts = points[cur] if enter == 0 else points[cur][::-1]
            chain.extend(pts if not chain else pts[1:])
            out = (cur, 1 - enter)
            if out not in partner:
                return chain
            cur, enter = partner[out]
            if cur in used:
                chain.extend(points[cur][:1] if enter == 0 else points[cur][-1:])
                return chain

    for i in range(len(edges)):
        for side in (0, 1):
            if i not in used and (i, side) not in partner:
                chains.append(follow(i, side))
    for i in range(len(edges)):
        if i not in used:
            chains.append(follow(i, 0))
    return chains


# ---- paths to strokes --------------------------------------------------------

def _smooth(points):
    """Take the pixel stairs out of a stroke with one 5-tap binomial average. Fewer than SMOOTH_MIN_POINTS points: unchanged.

    An open stroke is extended by mirroring it through each end, which holds both ends exactly where they are. A closed
    loop (first point = last) wraps round, so it has no seam and stays closed.
    """
    pts = np.asarray(points, float)
    if len(pts) < SMOOTH_MIN_POINTS:
        return pts
    reach = len(SMOOTH_TAPS) // 2
    closed = np.array_equal(pts[0], pts[-1])
    if closed:
        ring = pts[:-1]
        before, after = ring[-reach:], ring[:reach]
        run = ring
    else:
        before, after = 2 * pts[0] - pts[reach:0:-1], 2 * pts[-1] - pts[-2:-reach - 2:-1]
        run = pts
    padded = np.vstack([before, run, after])
    out = np.column_stack([np.convolve(padded[:, axis], SMOOTH_TAPS, "valid") for axis in (0, 1)])
    return np.vstack([out, out[:1]]) if closed else out


def _simplify(p, tolerance):
    """Ramer-Douglas-Peucker without recursion, so a long path cannot hit the stack limit."""
    keep = np.zeros(len(p), bool)
    keep[0] = keep[-1] = True
    stack = [(0, len(p) - 1)]
    while stack:
        i, j = stack.pop()
        if j <= i + 1:
            continue
        chord = p[j] - p[i]
        n = np.hypot(*chord)
        rel = p[i + 1:j] - p[i]
        d = np.hypot(*rel.T) if n < 1e-9 else np.abs(chord[0] * rel[:, 1] - chord[1] * rel[:, 0]) / n
        k = int(np.argmax(d))
        if d[k] > tolerance:
            k += i + 1
            keep[k] = True
            stack += [(i, k), (k, j)]
    return p[keep]


def strokes_from_mask(binary, spur_factor=SPUR_FACTOR):
    """Skeletonise a boolean mask into unordered strokes: arrays of (x, y) in canvas coordinates.

    Branches shorter than spur_factor half-widths are whiskers and go.
    """
    half_width = ndi.distance_transform_edt(binary)
    positions, edges, loops, dots = _build_graph(skeletonize(binary))
    edges = _prune_spurs(positions, edges, half_width, spur_factor)
    chains = _join_paths(positions, edges) + loops
    strokes = []
    for chain in chains:
        yx = np.asarray(chain, float)
        xy = _simplify(_smooth(yx[:, ::-1] + 0.5), SIMPLIFY_TOLERANCE)
        strokes.append(xy)
    for y, x in dots:  # a lone pixel still needs a stroke the pen can travel
        strokes.append(np.array([[x + 0.25, y + 0.5], [x + 0.75, y + 0.5]]))
    return strokes


def order_strokes(strokes):
    """Greedy pen order: begin at the top-left, always go to the nearest free stroke end."""
    if not strokes:
        return []
    heads = np.array([s[0] for s in strokes])
    tails = np.array([s[-1] for s in strokes])
    left = np.ones(len(strokes), bool)

    def page_rank(p):
        return p[:, 1] + PAGE_ACROSS * p[:, 0]

    ranks = np.minimum(page_rank(heads), page_rank(tails))
    i = int(np.argmin(ranks))
    flip_first = page_rank(tails[[i]])[0] < page_rank(heads[[i]])[0]
    first = strokes[i][::-1] if flip_first else strokes[i]
    left[i] = False
    ordered = [first]
    while left.any():
        pen = ordered[-1][-1]
        to_head = np.hypot(*(heads - pen).T)
        to_tail = np.hypot(*(tails - pen).T)
        best = np.where(left, np.minimum(to_head, to_tail), np.inf)
        i = int(np.argmin(best))
        left[i] = False
        ordered.append(strokes[i][::-1] if to_tail[i] < to_head[i] else strokes[i])
    return ordered


def _distance_to_paths(paths, w, h):
    """Distance from each pixel centre to the nearest path."""
    canvas = Image.new("1", (w, h), 0)
    draw = ImageDraw.Draw(canvas)
    for path in paths:
        pts = [(float(x) - 0.5, float(y) - 0.5) for x, y in path]
        draw.line(pts, fill=1)
    return ndi.distance_transform_edt(~np.asarray(canvas))


def reveal_width(mask, paths, w, h):
    """The narrowest whole-pixel pen that, run along every path, uncovers every pixel of the mask."""
    if not mask.any():
        return 0
    return int(np.ceil(2 * _distance_to_paths(paths, w, h)[mask].max())) + 1


def as_lists(strokes):
    return [[[round(float(x), 2), round(float(y), 2)] for x, y in s] for s in strokes]


def _soft_ink(value):
    """Ink weight 0-1 from brightness 0-1 (dark is ink): 1 up to INK_SOLID, 0 from PAPER_CLEAR, a raised-cosine between.

    The middle of the curve runs close to the straight line 1 - value, which is what an antialiased black edge on white
    paper means (a half-covered pixel is half bright). Its two flat ends map the grain of real line cores and of
    off-white or noisy paper to exactly 1 and exactly 0, so neither leaves a faint haze in the mask.
    """
    u = np.clip((np.asarray(value, np.float32) - INK_SOLID) / (PAPER_CLEAR - INK_SOLID), 0, 1)
    return (0.5 + 0.5 * np.cos(np.pi * u)).astype(np.float32)


def _solid_regions(ink, line_weight):
    """Masses too wide to be lines, as a boolean mask (a morphological opening of the ink)."""
    half_width = ndi.distance_transform_edt(ink)
    typical = float(np.median(half_width[skeletonize(ink)]))
    radius = max(SOLID_MIN_LINE_WEIGHTS * line_weight, SOLID_MIN_LINE_RATIO * typical)
    core = half_width >= radius
    if not core.any():
        return core
    return (ndi.distance_transform_edt(~core) <= radius + 1) & ink


def _even_ink(value, distance, line_weight):
    """The source's own soft edge, clamped to a band around the target weight.

    Inside the band the marker keeps its real shape and antialiasing; a line too
    thin is grown to the band's inner edge, one too thick is cut at its outer edge.
    """
    source = _soft_ink(value)
    half = line_weight / 2
    inner = np.clip(half - WEIGHT_TOLERANCE + 0.5 - distance, 0, 1)
    outer = np.clip(half + WEIGHT_TOLERANCE + 0.5 - distance, 0, 1)
    return np.clip(source, inner, outer)


# ---- fill --------------------------------------------------------------------

def _fill_mask(colour, source_ink, half_line):
    """Grow the colour under the source line to its centre, so re-weighted ink leaves no bare seam."""
    reach = ndi.distance_transform_edt(~colour) <= half_line + 1
    return np.clip(ndi.gaussian_filter((colour | (reach & source_ink)).astype(np.float32), 0.6), 0, 1)


def _scribble(fill, width):
    """A back-and-forth colouring path over a fill mask: (n, 2) x, y points, or an empty array for an empty mask.

    The hand colours on a slant, so the mask is read in coordinates turned by SCRIBBLE_SLANT: `across` runs along a
    pass and `down` steps between passes. Passes sit `width` apart and each runs the full reach of the mask's pixels in
    its own lane, so the reveal width worked out from this path covers every pixel of the mask. Gaps in a lane are
    crossed in one go; the reveal is held to the mask, so crossing one paints nothing.
    """
    ys, xs = np.nonzero(fill)
    if not len(xs):
        return np.empty((0, 2))
    cos, sin = np.cos(SCRIBBLE_SLANT), np.sin(SCRIBBLE_SLANT)
    px, py = xs + 0.5, ys + 0.5
    across, down = px * cos + py * sin, py * cos - px * sin
    step = max(float(width), 1.0)
    lanes = np.floor((down - down.min()) / step).astype(int)
    path = []
    for n, lane in enumerate(np.unique(lanes)):
        here = lanes == lane
        ends = [across[here].min(), across[here].max()]
        centre = float(down[here].mean())
        for a in ends[::-1] if n % 2 else ends:
            path.append((a * cos - centre * sin, a * sin + centre * cos))
    return np.asarray(path, float)


# ---- the tracer --------------------------------------------------------------

def _read_rgb(png, id):
    try:
        with Image.open(png) as im:
            rgba = np.asarray(im.convert("RGBA")).astype(np.float32) / 255
    except OSError as e:
        raise SystemExit(f"art {id!r}: cannot read {png} ({e}). Check the path, or regenerate the image.")
    see_through = rgba[..., 3:4]
    return 1 - see_through * (1 - rgba[..., :3])    # transparent pixels read as white paper


def trace_image(png: Path, out_dir: Path, id: str, line_weight: float = 8.5,
                fill_role: str | None = None, flip: bool = False) -> dict:
    rgb = _read_rgb(png, id)
    h, w = rgb.shape[:2]
    value = rgb.max(axis=-1)
    chroma = value - rgb.min(axis=-1)
    colour = (chroma >= FILL_MIN_SATURATION) & (value >= FILL_MIN_VALUE)
    ink = drop_small((value < INK_MAX_VALUE) & ~colour, SPECK_MIN_AREA)

    if not ink.any():
        raise SystemExit(
            f"art {id!r}: {png} has nothing dark enough to be a line, and the pen can only follow dark outlines. "
            f"Fix: regenerate the image with dark outlines drawn on plain white, then trace again."
        )
    coverage = float(ink.mean())
    if coverage > MAX_INK_COVERAGE:
        raise SystemExit(
            f"art {id!r}: {coverage:.0%} of {png} is dark (limit {MAX_INK_COVERAGE:.0%}), so the background "
            f"is not white or the art is a solid mass, so regenerate it as black line on pure white."
        )

    lines = strokes_from_mask(ink)
    solids = _solid_regions(ink, line_weight)
    labelled, n_solids = ndi.label(solids, structure=EIGHT)
    drawn_length = sum(float(np.hypot(*np.diff(s, axis=0).T).sum()) for s in lines)
    mean_width = float((ink & ~solids).sum()) / max(drawn_length, 1.0)
    if mean_width > MAX_MEAN_LINE_WIDTH:
        raise SystemExit(
            f"art {id!r}: its lines average {mean_width:.0f} px wide (limit {MAX_MEAN_LINE_WIDTH}), so it is a "
            f"filled mass the pen would reduce to a thin line, so regenerate it as black outlines with the mass unfilled."
        )
    strokes = lines + [_scribble(labelled == i, line_weight) for i in range(1, n_solids + 1)]
    if len(strokes) > MAX_STROKES:
        raise SystemExit(
            f"art {id!r}: {len(strokes)} strokes (limit {MAX_STROKES}), which means hatching, texture or "
            f"noise rather than a drawing, so regenerate it with fewer parts and no shading."
        )
    strokes = order_strokes(strokes)

    # weight comes from the line strokes only: a zig-zag crossing a tyre's hub must not paint it in
    ink_cover = _even_ink(value, _distance_to_paths(lines, w, h), line_weight)
    ink_cover[solids] = np.maximum(ink_cover[solids], _soft_ink(value)[solids])

    fill_cover = np.zeros((h, w), np.float32)
    scribble = np.empty((0, 2))
    scribble_width = 0
    if fill_role is not None:
        colour = drop_small(colour, FILL_MIN_AREA)
        if colour.any():
            half_line = float(np.median(ndi.distance_transform_edt(ink)[skeletonize(ink)]))
            fill_cover = _fill_mask(colour, ink, half_line)
            ys, xs = np.nonzero(fill_cover > 0)
            width = float(np.clip(min(np.ptp(xs), np.ptp(ys)) / 5, 24, 90))
            scribble = _scribble(fill_cover, width)
            scribble_width = reveal_width(fill_cover > 0, [scribble], w, h)
        else:
            raise SystemExit(
                f"art {id!r}: fill_role {fill_role!r} asked for, but {png} has no colour. "
                f"Drop the fill_role, or regenerate with a flat colour fill."
            )

    pen_width = reveal_width(ink_cover > 0, strokes, w, h)

    if flip:
        ink_cover, fill_cover = ink_cover[:, ::-1], fill_cover[:, ::-1]
        strokes = [s * (-1, 1) + (w, 0) for s in strokes]
        if len(scribble):
            scribble = scribble * (-1, 1) + (w, 0)

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    write_mask(out_dir / f"{id}.ink.png", ink_cover)
    write_mask(out_dir / f"{id}.fill.png", fill_cover)
    return {
        "id": id,
        "w": w,
        "h": h,
        "strokes": as_lists(strokes),
        "fill_role": fill_role,
        "scribble": as_lists([scribble])[0] if len(scribble) else [],
        "pen_width": pen_width,
        "scribble_width": scribble_width,
    }
