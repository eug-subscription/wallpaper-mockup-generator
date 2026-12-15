"""Wall matte: SAM 3's coarse wall mask turned into a clean, soft alpha (RENDER_ENGINE §3.6).

SAM's masks come from low-resolution logits, so at 4K their outline is off by up to about 16 px and wavy. Three
steps fix that:
1. Straight edges. Where the wall's top, bottom or side follows a straight line (ceiling, cornice, skirting, corner),
   SAM's outline is replaced by that line, moved onto the image edge nearby and anti-aliased (snap_edges). Rigid
   objects on the wall (windows, doors, frames, mirrors) get the same treatment for their own straight sides
   (snap_objects).
2. Band matting. Within BAND of the rest of the outline, each pixel is compared with the local wall colour and the
   local colour of whatever is on the other side, and the nearer one wins, softly. Where the two are too alike to
   tell apart (white trim on a cream wall), the straightened outline decides, or else SAM's, smoothed. Next to a
   curtain SAM's outline always decides: SAM's curtain mask is tight, and a curtain's shaded folds match the wall.
3. Foliage. SAM masks a plant as one blob, so wall seen between the leaves, and in the gap between SAM's wall and
   plant outlines, is recovered by colour (foliage_zone), within the wallpaper area.
"""

import cv2
import numpy as np

from engine.color import lab_of, wall_dist
from engine.prep.geometry import fit_line

BAND = 0.004  # half-width of the uncertain band round SAM's outline, share of the long side (16 px at 4K)
SNAP_REACH = 0.01  # SAM's outline within this distance of a fitted straight edge moves onto it (share of long side)
OBJECT_REACH = 0.04  # the same for a rigid object's side, which is straight all along
EDGE_TOL = 2.0  # px: image-edge points within this of a line support it
BORDER_GAP = 0.003  # a wall that runs out of frame is filled out to the border across gaps this narrow (long side)
SNAP_SUPPORT = 0.25  # share of an edge's columns that must lie on one line before it's treated as straight
CONTRAST = (4.0, 12.0)  # Lab distance, wall vs object colour: below the first, SAM decides; above the second, colour
FOLIAGE_DIST = (6.0, 12.0)  # wall-colour distance inside a plant: wall below the first value, leaf above the second
FOLIAGE_SHADOW = 0.7  # leaves are much darker than the wall behind them, so darkness counts more inside a plant
FOLIAGE_RING = 4  # the gap between SAM's wall and plant outlines is searched up to this many bands wide
BRUSH_SHADOW = (
    0.35  # the "wall colour only" brush: a fine object's own shadow on the wall is wall, so darkness counts less
)

GAP_REACH = 0.03  # share of the long side: bare wall round a plant is looked for this far from SAM's plant masks
GAP_RIM = 0.001  # ... and grown by this: a leaf's edge pixels mix leaf and wall


def _disk(r: int) -> np.ndarray:
    return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))


def upsample(mask: np.ndarray, size: tuple[int, int]) -> np.ndarray:
    """Bool mask resized to (w, h), with a smooth outline instead of the resize's staircase."""
    f = cv2.resize(mask.astype(np.float32), size, interpolation=cv2.INTER_LINEAR)
    k = size[0] / mask.shape[1]
    if k > 1:
        f = cv2.GaussianBlur(f, (0, 0), 0.5 * k)
    return f > 0.5


def blur(img: np.ndarray, mask: np.ndarray, sigma: float) -> tuple[np.ndarray, np.ndarray]:
    """Normalised blur: (mean of img over mask near each pixel, weight 0-1). Runs at reduced size for wide sigmas."""
    H, W = mask.shape
    f = max(1, int(sigma // 4))
    m = mask.astype(np.float32)
    if f > 1:
        small = (max(1, W // f), max(1, H // f))
        img = cv2.resize(img, small, interpolation=cv2.INTER_AREA)
        m = cv2.resize(m, small, interpolation=cv2.INTER_AREA)
    num = cv2.GaussianBlur(img * m[..., None], (0, 0), sigma / f)
    den = cv2.GaussianBlur(m, (0, 0), sigma / f)
    mean = num / np.maximum(den, 1e-6)[..., None]
    if f > 1:
        mean = cv2.resize(mean, (W, H), interpolation=cv2.INTER_LINEAR)
        den = cv2.resize(den, (W, H), interpolation=cv2.INTER_LINEAR)
    return mean, den


def fill(img: np.ndarray, mask: np.ndarray, sigmas: list[float]) -> np.ndarray:
    """Masked blur at the smallest sigma, filled in from ever wider ones where the mask is too far away."""
    out = None
    for s in sorted(sigmas, reverse=True):
        mean, w = blur(img, mask, s)
        if out is None:
            out = mean
        else:
            t = np.clip(w / 0.2, 0, 1)[..., None]
            out = mean * t + out * (1 - t)
    return out


def _edge_rows(g, e, xs, reach: int):
    """Per column in xs, the row boundary of the strongest image edge within reach of SAM's outline e.

    The gradient is averaged over 5 neighbouring columns, so texture cancels out and a straight edge doesn't, and
    weighted towards SAM's outline. Boundaries lie between rows: an edge between rows y and y+1 lies at y + 0.5.
    """
    h, w = g.shape
    offs = np.arange(-reach, reach + 1)
    yy = np.clip(e[xs][None, :] + offs[:, None], 0, h - 2)
    grad = np.zeros(yy.shape, np.float32)
    for dx in (-2, -1, 0, 1, 2):
        xx = np.clip(xs + dx, 0, w - 1)
        grad += g[yy + 1, xx] - g[yy, xx]
    grad = np.abs(grad) / 5 * np.exp(-0.5 * (offs / (reach / 2)) ** 2)[:, None].astype(np.float32)
    return (e[xs] + offs[grad.argmax(0)] + 0.5).astype(float), grad.max(0)


def _fill_border(c, p, first: bool, gap: float) -> None:
    """Where a side of the wall mostly runs out of frame, fill SAM's narrow gaps along the image border. In place."""
    h = c.shape[0]
    has = c.any(0)
    e = c.argmax(0) if first else h - 1 - c[::-1].argmax(0)
    d = e if first else h - 1 - e  # gap to the border
    if (has & (d == 0)).sum() < 0.5 * has.sum():
        return
    cols = np.flatnonzero(has & (d > 0) & (d <= gap))
    if len(cols):
        rows = np.arange(h)[:, None]
        fill = rows < e[cols] if first else rows > e[cols]
        c[:, cols] |= fill & ~p[:, cols]


def _snap_side(
    c, o, p, g, first: bool, max_slope: float, reach: float, band: int, apply_reach: float, outline: bool = True
) -> bool:
    """Snap one side of a mask (top if first, else bottom; transposed views give left and right). In place.

    The line is fitted to the image edges near SAM's outline, or failing that (if `outline`) to the outline itself.
    It replaces the outline in every column where the outline is within apply_reach of it.
    """
    h = c.shape[0]
    has = c.any(0)
    if first:
        e = c.argmax(0)
        ok = has & (e > 0)  # an outline on the image border is the frame, not an edge
    else:
        e = h - 1 - c[::-1].argmax(0)
        ok = has & (e < h - 1)
    xs = np.flatnonzero(ok)
    span = int(has.sum())
    if len(xs) < max(30, SNAP_SUPPORT * span):
        return False
    ye, strength = _edge_rows(g, e, xs, int(reach))
    strong = strength > 0.5
    fit = fit_line(xs[strong].astype(float), ye[strong], EDGE_TOL, max_slope=max_slope)
    if fit is not None and fit[2].sum() >= SNAP_SUPPORT * span:
        k, b, inl = fit  # already a boundary between rows
        supported = xs[strong][inl]
    elif outline:
        fit = fit_line(xs.astype(float), e[xs].astype(float), max(2.0, band / 2), max_slope=max_slope)
        if fit is None or fit[2].sum() < SNAP_SUPPORT * span:
            return False
        k, b, inl = fit
        supported = xs[inl]
        b += -0.5 if first else 0.5  # SAM's outline lies half a pixel outside its first or last row
    else:
        return False
    # only between the line's first and last supporting columns: past them the side curves away (an arch's top)
    near = np.abs(e[xs] - (k * xs + b)) <= apply_reach
    cols = xs[near & (xs >= supported.min()) & (xs <= supported.max())]
    if len(cols) < 10:
        return False
    yl = k * cols + b

    rows = np.arange(h, dtype=np.float32)[:, None]
    sub, prot = c[:, cols], p[:, cols]
    if first:
        outside, between = rows < yl, (rows >= yl) & (rows < e[cols])
        aa = np.clip(rows + 0.5 - yl, 0, 1)
    else:
        outside, between = rows > yl, (rows <= yl) & (rows > e[cols])
        aa = np.clip(yl - rows + 0.5, 0, 1)
    c[:, cols] = np.where(outside, False, sub | (between & ~prot))
    zone = (np.abs(rows - yl) <= band) & ~prot
    o[:, cols] = np.where(zone, np.fmin(o[:, cols], aa), o[:, cols])
    return True


def snap_edges(core: np.ndarray, gray: np.ndarray, protect: np.ndarray) -> tuple[np.ndarray, np.ndarray, list[str]]:
    """Straighten the wall's outline where it follows a straight line. Changes `core` in place.

    Returns (core, override, sides): override is NaN except near a snapped edge, where it holds the anti-aliased
    alpha of the line; sides lists the edges snapped.
    """
    H, W = core.shape
    band = max(2, round(BAND * max(H, W)))
    reach = SNAP_REACH * max(H, W)
    override = np.full((H, W), np.nan, np.float32)
    sides = []
    for side in ("top", "bottom", "left", "right"):
        if side in ("left", "right"):  # verticals stay vertical (RENDER_ENGINE §3.4)
            args = (core.T, override.T, protect.T, gray.T, side == "left", 0.05)
        else:
            args = (core, override, protect, gray, side == "top", 1.0)
        _fill_border(args[0], args[2], args[4], BORDER_GAP * max(H, W))
        if _snap_side(*args, reach, band, reach):
            sides.append(side)
    return core, override, sides


def snap_objects(objects: list[np.ndarray], gray: np.ndarray, protect: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Straighten the sides of rigid objects (windows, doors, frames, mirrors) where they follow straight lines.

    `protect` is every protected pixel; other objects (a curtain over a window) are left alone. Returns (snapped,
    edge): the objects' union with straightened sides, and the wall's anti-aliased alpha within the band of each
    straightened side (0 on the object side), NaN elsewhere.
    """
    H, W = gray.shape
    band = max(2, round(BAND * max(H, W)))
    reach = SNAP_REACH * max(H, W)
    apply_reach = OBJECT_REACH * max(H, W)
    snapped = np.zeros((H, W), bool)
    edge = np.full((H, W), np.nan, np.float32)
    m = int(apply_reach + 2 * band)
    for obj in objects:
        ys, xs = np.nonzero(obj)
        if not len(ys):
            continue
        y0, y1 = max(0, ys.min() - m), min(H, ys.max() + m + 1)
        x0, x1 = max(0, xs.min() - m), min(W, xs.max() + m + 1)
        c = obj[y0:y1, x0:x1].copy()
        o = np.full(c.shape, np.nan, np.float32)
        p = (protect & ~obj)[y0:y1, x0:x1]
        g = gray[y0:y1, x0:x1]
        for side in ("top", "bottom", "left", "right"):  # on image edges only: SAM's outline of an arch looks flat
            if side in ("left", "right"):
                _snap_side(c.T, o.T, p.T, g.T, side == "left", 0.05, reach, band, apply_reach, outline=False)
            else:
                _snap_side(c, o, p, g, side == "top", 1.0, reach, band, apply_reach, outline=False)
        snapped[y0:y1, x0:x1] |= c
        e = edge[y0:y1, x0:x1]
        edge[y0:y1, x0:x1] = np.where(np.isnan(o), e, np.fmin(e, 1 - o))
    return snapped, edge


def foliage_zone(plants: np.ndarray, core: np.ndarray, allowed: np.ndarray) -> np.ndarray:
    """Where to look for wall among plants: SAM's plant masks plus the gap between them and SAM's wall outline."""
    r = FOLIAGE_RING * max(2, round(BAND * max(core.shape)))
    near = lambda m: cv2.dilate(m.astype(np.uint8), _disk(r)).astype(bool)  # noqa: E731
    return (plants | (near(plants) & near(core))) & ~core & allowed


def wall_gaps(plate: np.ndarray, walls: np.ndarray, plants: np.ndarray) -> np.ndarray:
    """Bare wall on a clean plate that SAM's wall masks leave out: between a plant's leaves, and in pockets round it
    (SAM masks a plant as one blob). Judged by colour against the wall around, its shade forgiven. `walls`, `plants`:
    SAM's masks at the plate's size. Returns a bool mask, with the leaves' edge pixels."""
    long = max(walls.shape)
    reach = _disk(max(1, round(GAP_REACH * long)))
    zone = cv2.dilate(plants.astype(np.uint8), reach).astype(bool) & ~walls
    sure = cv2.erode(walls.astype(np.uint8), _disk(max(1, round(BAND * long)))).astype(bool)
    if not zone.any() or not sure.any():
        return np.zeros(walls.shape, bool)
    lab = lab_of(plate.astype(np.float32))
    wall = fill(lab, sure, [long / 512, long / 128, long / 32, long / 8])
    gaps = np.zeros(walls.shape, np.uint8)
    gaps[zone] = wall_dist(lab[zone], wall[zone], BRUSH_SHADOW) < FOLIAGE_DIST[1]
    return cv2.dilate(gaps, _disk(max(1, round(GAP_RIM * long)))).astype(bool) & zone


def wall_alpha(
    plate: np.ndarray,
    core: np.ndarray,
    override: np.ndarray | None = None,
    foliage: np.ndarray | None = None,
    edge: np.ndarray | None = None,
    curtains: np.ndarray | None = None,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Soft wall matte from SAM's (snapped) wall mask.

    `core`: the wall mask at plate size, objects and protected areas already removed. `override`: line alpha from
    snap_edges. `foliage`: from foliage_zone. `edge`: alpha along straightened object sides, from snap_objects.
    `curtains`: SAM's curtain masks, whose outline decides next to them.
    Returns (alpha H×W float32, sure H×W bool, B H×W×3 float32): alpha 1 on wall; sure, the pixels that are wall
    for certain; B, the local wall colour (BGR 0-255) wherever alpha > 0.
    """
    H, W = core.shape
    long = max(H, W)
    r = max(2, round(BAND * long))
    lab = lab_of(plate.astype(np.float32))
    straight = np.zeros((H, W), bool)
    if edge is not None:  # an object's straightened side counts only where it borders this wall
        near = cv2.dilate(core.astype(np.uint8), _disk(2 * r)).astype(bool)
        straight = ~np.isnan(edge) & near
        core = core | ((edge > 0.5) & near)  # wall reaches the side across a gap in SAM's outline
    core8 = core.astype(np.uint8)
    sure_w = cv2.erode(core8, _disk(r)).astype(bool) & ~straight
    sure_o = ~cv2.dilate(core8, _disk(r)).astype(bool) & ~straight
    band = ~sure_w & ~sure_o
    alpha = sure_w.astype(np.float32)

    # band: nearer to the local wall colour or to the local colour across the edge?
    Bw, wB = blur(lab, sure_w, r)
    Fo, wF = blur(lab, sure_o, r)
    px, b_, f_ = lab[band], Bw[band], Fo[band]
    dW = wall_dist(px, b_)
    dF = np.linalg.norm(px - f_, axis=-1)
    a_col = dF**2 / (dW**2 + dF**2 + 1e-6)
    lo, hi = CONTRAST
    w = np.clip((np.linalg.norm(b_ - f_, axis=-1) - lo) / (hi - lo), 0, 1)
    w *= np.clip(wF[band] / 0.05, 0, 1) * np.clip(wB[band] / 0.05, 0, 1)
    if curtains is not None:
        w[cv2.dilate(curtains.astype(np.uint8), _disk(2 * r)).astype(bool)[band]] = 0
    # where colour can't tell, a straightened side decides, crisply; else SAM's outline, smoothed
    fallback = cv2.GaussianBlur(core.astype(np.float32), (0, 0), max(1.0, r / 8))[band]
    if edge is not None:
        e = edge[band]
        fallback = np.where(np.isnan(e), fallback, e)
    alpha[band] = w * a_col + (1 - w) * fallback
    del Bw, Fo, wB, wF

    # foliage: wall seen between the leaves, by colour against the wall's colour carried in from around the plant
    if foliage is not None and foliage.any():
        zone = foliage & ~sure_w
        Bwide = fill(lab, sure_w, [r, 4 * r, 16 * r, long / 4])[zone]
        lo, hi = FOLIAGE_DIST
        a = np.clip((hi - wall_dist(lab[zone], Bwide, FOLIAGE_SHADOW)) / (hi - lo), 0, 1)
        alpha[zone] = np.maximum(alpha[zone], a)

    if override is not None:
        alpha = np.where(np.isnan(override), alpha, override).astype(np.float32)
    sure, B = wall_colour(plate, alpha)
    return alpha, sure, B


def colour_brush(plate: np.ndarray, alpha: np.ndarray, zone: np.ndarray) -> np.ndarray:
    """The admin's "wall colour only" brush (RENDER_ENGINE §3.8): inside `zone`, alpha is decided by colour alone, as
    for wall between leaves (step 3): pixels that look like the wall, judged against the wall colour carried in from
    the paper around, get paper; the rest (a sconce's branches, a chair's legs) get none. Replaces the edge band the
    guided filter leaves round fine objects, so no old wall shows round them. Returns a new alpha."""
    if not zone.any():
        return alpha
    H, W = alpha.shape
    long = max(H, W)
    m = round(long / 16)  # work in the zone's bounding box, with room for the wall colour around it
    ys, xs = np.nonzero(zone)
    y0, y1, x0, x1 = max(0, ys.min() - m), min(H, ys.max() + m + 1), max(0, xs.min() - m), min(W, xs.max() + m + 1)
    box = (slice(y0, y1), slice(x0, x1))
    inside = zone[box]
    lab = lab_of(plate[box].astype(np.float32))
    wall = fill(lab, (alpha[box] > 0.98) & ~inside, [long / 512, long / 128, long / 32, long / 8])
    lo, hi = FOLIAGE_DIST
    out = alpha.copy()
    out[box][inside] = np.clip((hi - wall_dist(lab[inside], wall[inside], BRUSH_SHADOW)) / (hi - lo), 0, 1)
    return out


HAZE_EDGE = 2.0  # levels per px (after a light blur): steeper than this, the photo has an edge here
HAZE_NEAR = 0.003  # share of the long side: plain wall has no edge this close (12 px at 4K)
HAZE_HOLE = 0.1  # a patch of plain wall with paper below this somewhere in it has a hole: not haze
HAZE_BARE = 0.01  # share of the long side: the paper's own edge (bare wall this close) keeps its soft alpha


def fill_haze(plate: np.ndarray, alpha: np.ndarray, sure: np.ndarray) -> tuple[np.ndarray, float]:
    """Half paper on plain wall made whole. The key model sometimes paints the key as a thin haze (round a sun patch,
    where removed frames were: mockups 71, 253), and half paper lets the old wall show through like smoke. Inside
    `sure` (plate size: wall for certain, away from SAM's objects), half-papered pixels with no edge in the photo
    nearby become paper; an object's edge is never smooth, so it keeps its soft alpha. A patch with a hole in it (no
    key at all: mockup 253's sunlit wall) is left as it is, for edge_leak to flag, and so is the paper's own edge
    (round a low-contrast corner, b-EM321), where edge_sliver judges it. Returns (alpha, share filled)."""
    if not (sure & (alpha > 0.02) & (alpha < 0.98)).any():
        return alpha, 0.0
    g = cv2.GaussianBlur(cv2.cvtColor(plate, cv2.COLOR_BGR2GRAY).astype(np.float32), (0, 0), 2)
    steep = cv2.magnitude(cv2.Sobel(g, cv2.CV_32F, 1, 0), cv2.Sobel(g, cv2.CV_32F, 0, 1)) > 8 * HAZE_EDGE
    edge = cv2.dilate(steep.astype(np.uint8), _disk(max(1, round(HAZE_NEAR * max(alpha.shape))))).astype(bool)
    plain = sure & ~edge & (alpha < 0.98)
    _, labels = cv2.connectedComponents(plain.astype(np.uint8), connectivity=8)
    holed = np.unique(labels[plain & (alpha < HAZE_HOLE)])
    near_bare = cv2.dilate((alpha < HAZE_HOLE).astype(np.uint8), _disk(round(HAZE_BARE * max(alpha.shape))))
    fill_ = plain & (alpha > 0.02) & ~np.isin(labels, holed) & ~near_bare.astype(bool)
    out = alpha.copy()
    out[fill_] = 1.0
    return out, float(fill_.mean())


UNMIX_BAND = 0.005  # share of the long side either side of the paper's edge (20 px at 4K)
UNMIX_CONTRAST = (12.0, 24.0)  # wall vs object colour (Lab, lightness weighted): below, the alpha stands; above, colour
UNMIX_LIGHT = 0.35  # lightness counts this much, so a shadow on the wall reads as wall and a dark object by its hue


def edge_unmix(plate: np.ndarray, alpha: np.ndarray, B: np.ndarray) -> tuple[np.ndarray, float]:
    """The paper's edge round objects that differ clearly from the wall, by colour: each pixel's share of wall is
    where its colour lies between the object's (carried in from the object's own pixels) and the wall's (B). The
    guided filter blurs a fuzzy edge, so fur, hair and fringes kept a halo of old wall (mockup 71's bear); where wall
    and object are alike (silver on beige, white on cream) the alpha stands. Returns (alpha, share changed)."""
    r = max(2, round(UNMIX_BAND * max(alpha.shape)))
    paper = alpha > 0.5
    d = _disk(r)
    near = cv2.dilate(paper.astype(np.uint8), d).astype(bool) & cv2.dilate((~paper).astype(np.uint8), d).astype(bool)
    if not near.any():
        return alpha, 0.0
    lab = lab_of(plate.astype(np.float32))
    F = fill(lab, (alpha < 0.02) & ~near, [r, 4 * r, 16 * r])
    k = np.float32([UNMIX_LIGHT, 1, 1])
    i_, w_, f_ = lab[near] * k, lab_of(B[near][None])[0] * k, F[near] * k
    v = w_ - f_
    n2 = (v * v).sum(1)
    au = np.clip(((i_ - f_) * v).sum(1) / np.maximum(n2, 1e-6), 0, 1)
    lo, hi = UNMIX_CONTRAST
    c = np.clip((np.sqrt(n2) - lo) / (hi - lo), 0, 1)
    out = alpha.copy()
    out[near] = alpha[near] + c * (au - alpha[near])
    return out, float((np.abs(out - alpha) > 0.1).mean())


def wall_colour(plate: np.ndarray, alpha: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(sure, B): the pixels that are wall for certain, and the local wall colour (BGR 0-255) everywhere."""
    long = max(alpha.shape)
    r = max(2, round(BAND * long))
    sure = cv2.erode((alpha > 0.98).astype(np.uint8), _disk(1)).astype(bool)
    B = fill(plate.astype(np.float32), sure, [3 * long / 2048, r, 4 * r, 16 * r, long / 4])
    return sure, B.astype(np.float32)


LEAK_DIST = 6.0  # Lab distance: unpapered pixels this close to the local wall colour look like old wall
LEAK_MIN = 0.0001  # an unpapered wall-coloured patch counts from this share of the image (about 40 × 40 px at 4K) ...
LEAK_WHOLE = 0.03  # ... up to this share: bigger is a whole wall left plain on purpose, not a leak
LEAK_NEAR = 0.01  # and only next to the paper (share of the long side)


def edge_leak(
    plate: np.ndarray, alpha: np.ndarray, B: np.ndarray, sure_wall: np.ndarray, divider_px: float = 0.0
) -> float:
    """Share of the image where old wall would still show: unpapered (alpha < 0.1), inside what SAM is sure is wall
    (`sure_wall`, plate size: its wall masks shrunk by its own error, away from other surfaces and objects), with the
    wall's own colour, in patches next to the paper, big enough to see but smaller than a whole wall. A check on the
    matte, whatever made it (QA, RENDER_ENGINE §5). Patches narrower than `divider_px` (plate px; set for framed
    areas) are the mouldings and stiles between panels, left plain on purpose (mockups 35, 175)."""
    s = 1024 / max(alpha.shape)  # judged at 1024 px: patches, not single pixels
    size = (max(1, round(alpha.shape[1] * s)), max(1, round(alpha.shape[0] * s)))
    small = lambda x: cv2.resize(x, size, interpolation=cv2.INTER_AREA)  # noqa: E731
    lab, ref = lab_of(small(plate).astype(np.float32)), lab_of(small(B))
    cand = (small(alpha) < 0.1) & (small(sure_wall.astype(np.uint8)) > 0)
    cand &= np.linalg.norm(lab - ref, axis=-1) < LEAK_DIST
    n, labels, stats, _ = cv2.connectedComponentsWithStats(cand.astype(np.uint8), connectivity=8)
    total = size[0] * size[1]
    r = max(1, round(LEAK_NEAR * max(size)))
    near = cv2.dilate((small(alpha) > 0.5).astype(np.uint8), _disk(r)).astype(bool)
    touching = np.zeros(n, bool)
    touching[np.unique(labels[near & cand])] = True
    areas = stats[:, cv2.CC_STAT_AREA]
    leak = touching & (areas >= LEAK_MIN * total) & (areas <= LEAK_WHOLE * total)
    leak[0] = False
    if divider_px > 0:
        for c in np.flatnonzero(leak):
            x, y, w, h = stats[c, :4]
            comp = (labels[y : y + h, x : x + w] == c).astype(np.uint8)
            width = 2 * float(cv2.distanceTransform(np.pad(comp, 1), cv2.DIST_L2, 3).max())
            leak[c] = width >= divider_px * s
    return float(areas[leak].sum() / total)


SLIVER = (0.001, 0.0025)  # share of the long side: the ring just outside the paper (4 px at 4K) and beyond it (10 px)


def edge_sliver(plate: np.ndarray, alpha: np.ndarray, B: np.ndarray, inside: np.ndarray) -> float:
    """Share of the paper's edge with a thin line of old wall along it: just outside the edge, pixels with the
    wall's colour, and just beyond them something that isn't wall (a lamp, a pillow). Where the paper meets another
    wall-coloured surface (a moulding, the next wall), nothing is counted. `inside`: the wallpaper area (plate size)."""
    s = min(1.0, 2048 / max(alpha.shape))
    size = (max(1, round(alpha.shape[1] * s)), max(1, round(alpha.shape[0] * s)))
    small = lambda x: cv2.resize(x, size, interpolation=cv2.INTER_AREA)  # noqa: E731
    paper = small(alpha) > 0.5
    long = max(size)
    r1, r2 = max(1, round(SLIVER[0] * long * 2)), max(2, round(SLIVER[1] * long * 2))  # at 2K: 4 and 10 px
    d = cv2.distanceTransform((~paper).astype(np.uint8), cv2.DIST_L2, 3)
    ins = small(inside.astype(np.uint8)) > 0
    near_wall = np.linalg.norm(lab_of(small(plate).astype(np.float32)) - lab_of(small(B)), axis=-1) < LEAK_DIST
    ring = (d > 0.5) & (d <= r1) & ins
    outer = (d > r1) & (d <= r2)
    k = (2 * r2 + 1,) * 2
    other = cv2.blur((outer & ~near_wall).astype(np.float32), k) / np.maximum(
        cv2.blur(outer.astype(np.float32), k), 1e-6
    )
    sliver = ring & near_wall & (other > 0.6)
    edge = ins & paper & (cv2.dilate((~paper).astype(np.uint8), np.ones((3, 3), np.uint8)) > 0)
    edge[:2], edge[-2:], edge[:, :2], edge[:, -2:] = False, False, False, False  # the image border isn't an edge
    sliver[:r2], sliver[-r2:], sliver[:, :r2], sliver[:, -r2:] = False, False, False, False
    return float(sliver.sum() / max(1, edge.sum()) / r1)
