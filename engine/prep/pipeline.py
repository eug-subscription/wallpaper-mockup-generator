"""Preparation pipeline: room photo -> template, confidence, issues and proposed state (RENDER_ENGINE §3).

describe and surfaces (vision model) -> plate (clean plate or 4K upscale, verified) -> segment (SAM 3) -> key-colour
matte (image model, verified) -> wall planes, geometry and scale -> wall colour, light map -> confidence. Without a
verified key, the colour matte (straight edges, band matting, foliage) is used instead and the mockup needs a fix.
Any step that needs a network service is passed in, so the golden test can run offline with stored masks.
The admin's fix (engine/prep/fix.py), if any, is applied at the stage it affects: brush strokes to the wall mask
before it's refined, corners to the main wall's geometry, the ceiling height to the scale (RENDER_ENGINE §3.8).
"""

import logging
from dataclasses import dataclass, field

import cv2
import numpy as np

from engine.ai.base import AIError, AIProvider, AIUnavailable
from engine.prep import describe, key
from engine.prep.fix import Fix
from engine.prep.geometry import TALL_MAX, WallGeometry, from_corners, wall_geometry
from engine.prep.light import light_map
from engine.prep.mask import (
    colour_brush,
    edge_leak,
    edge_sliver,
    edge_unmix,
    fill_haze,
    foliage_zone,
    snap_edges,
    snap_objects,
    upsample,
    wall_alpha,
    wall_colour,
    wall_gaps,
)
from engine.prep.plate import (
    ALIGN_FULL,
    PLATE_ASKS,
    UPSCALE_PROMPT,
    Verification,
    align,
    clean_prompt,
    find_stretch,
    plate_size,
    restore_colours,
    same_shape,
    straighten,
    unstretch,
    verify,
)
from engine.prep.segment import Mask
from engine.template import Plane, Template

log = logging.getLogger(__name__)

OBJECTS = ["mirror", "window", "door", "picture frame"]  # a "window" lying on SAM's wall is a patch of light
RIGID = [*OBJECTS, "baseboard"]  # straight-sided: their sides are straightened; curtains' are not
PROTECT = [*RIGID, "curtain"]
FOLIAGE = "plant"  # SAM masks a plant as one blob; the key between its leaves is trusted (colour matte: by colour)
LAMP = "lamp"  # the key model sometimes paints over a lamp's arm or bracket: only wall-coloured key is kept there
WAINSCOT = "wainscoting"  # asked only when the vision model sees wallpaper above wainscoting
PROMPTS = ["wall", "floor", "ceiling", *PROTECT, FOLIAGE, LAMP]
WALL_MIN_SCORE = 0.4
PROTECT_MIN_SCORE = 0.4
ON_WALL = 0.25  # a "window" or "mirror" with this share inside SAM's wall mask is light or shadow on the wall
SURFACE_MIN_SCORE = 0.5
PLANE_SLACK = 0.01  # the wall plane grows to hold the wallpaper area when it reaches further than this
PLANE_MIN = 0.1  # a second wall is a plane of its own when it holds this share of the wallpaper area ...
PLANE_MIN_IMAGE = 0.02  # ... and this share of the image
PLANE_OVERLAP = 0.5  # walls overlapping this much across the image are one plane (side by side only, in v1)
SAM_ERROR = 0.005  # SAM's outline is this far off at most (share of the long side): its wall, shrunk by it, is sure
LEAK_MAX = 0.0005  # old wall showing at the paper's edge over this share of the image: edge_leak (needs a fix)
DIVIDER_IN = 8.0  # in a framed area, plain strips narrower than this between the paper are mouldings and stiles
SLIVER_MAX = 0.15  # edge_sliver over this needs a fix (round 4: the one bad room 0.21, every good room 0.094 or less)
RUN_MIN_COL = 0.02  # surface_runs: a column has paper when this share of its height is papered ...
RUN_MIN_W = 0.01  # ... and a run of such columns is a surface when it's this share of the width

# Confidence: start at 1 and subtract per issue (start values, calibrated on the test set). RENDER_ENGINE §3.7.
PENALTY = {
    "not_a_room": 1.0,
    "no_wall": 1.0,
    "geometry_implausible": 0.6,
    "plate_changed_room": 0.35,
    "key_failed": 0.35,
    "edge_leak": 0.3,
    "edge_sliver": 0.3,
    "two_walls": 0.35,
    "scale_unknown": 0.3,
    "small_wall": 0.2,
    "weak_wall_mask": 0.15,
    "scale_uncertain": 0.15,
    "wall_too_tall": 0.15,
    "ceiling_not_visible": 0.1,
    "floor_not_visible": 0.1,
    "low_line_support": 0.1,
    "framed_area": 0.0,  # recorded only: the key matte handles frames (round 3: all 3 framed rooms flagged were good)
    "surfaces_missing": 0.35,
    "plate_failed": 0.1,
    "ceiling_estimated": 0.05,
}
BLOCKING = {
    "not_a_room",
    "no_wall",
    "geometry_implausible",
    "plate_changed_room",
    "scale_unknown",
    "key_failed",
    "edge_leak",
    "edge_sliver",
    "surfaces_missing",
}
EXCLUDING = {"not_a_room", "no_wall"}
READY_AT, EXCLUDE_BELOW = 0.8, 0.5


@dataclass
class Prepared:
    template: Template | None
    plate: np.ndarray
    state: str
    confidence: float
    issues: list[str]
    descriptor: dict = field(default_factory=dict)
    metrics: dict = field(default_factory=dict)


class Segmenter:  # the part of FalSam3 the pipeline uses
    def segment_many(self, image: np.ndarray, prompts: list[str]) -> dict[str, list[Mask]]: ...


def score(issues: list[str]) -> tuple[float, str]:
    confidence = max(0.0, 1.0 - sum(PENALTY.get(i, 0.1) for i in set(issues)))
    if set(issues) & EXCLUDING or confidence < EXCLUDE_BELOW:
        return round(confidence, 2), "excluded"
    if confidence < READY_AT or set(issues) & BLOCKING:
        return round(confidence, 2), "needs_fix"
    return round(confidence, 2), "ready"


def _union(masks: list[Mask], min_score: float, shape) -> np.ndarray:
    out = np.zeros(shape, bool)
    for m in masks:
        if m.score >= min_score:
            out |= m.mask
    return out


def _percent(stretch: np.ndarray | None) -> list[float]:
    """A stretch (plate.find_stretch) for the metrics: % wider and % taller than the picture it's a copy of."""
    return [0.0, 0.0] if stretch is None else [round(100 * (float(s) - 1), 2) for s in (stretch[0, 0], stretch[1, 1])]


def _to(mask: np.ndarray, size: tuple[int, int]) -> np.ndarray:
    return cv2.resize(mask.astype(np.uint8) * 255, size, interpolation=cv2.INTER_LINEAR) > 127


def _grown(walls: np.ndarray) -> np.ndarray:
    """The walls and 3% of the long side around them: where a clean plate may differ from the photo."""
    g = max(3, round(0.03 * max(walls.shape)))
    return cv2.dilate(walls.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * g + 1,) * 2)) > 0


def _surfaces(ai: AIProvider, original: np.ndarray, descriptor: dict) -> dict:
    """Where the wallpaper goes: every wallpapered surface, else the target wall (describe.SURFACES_PROMPT)."""
    try:
        s = ai.describe(original, describe.SURFACES_PROMPT, describe.SURFACES_SCHEMA)
    except AIUnavailable:  # tried again later (worker.jobs.prepare), rather than paying for a plate on a guess
        raise
    except AIError as e:
        log.warning("surfaces call failed: %s", e)
        s = {}
    out = {
        "paper_on": s.get("paper_on") or descriptor.get("target_wall", "the main wall"),
        "paper_surfaces": int(s.get("surfaces") or 1),
        "paper_walls": int(s.get("walls") or 1),
    }
    # a corner shot (two walls of similar size meeting in the middle) with no wallpaper yet: the target is both walls,
    # in the main description's own words (owner, 8 Dec 2026)
    papered = set(descriptor.get("wall_has", [])) & {"wallpaper", "mural"}
    if descriptor.get("geometry") == "corner" and out["paper_walls"] < 2 and not papered:
        out.update(paper_on=descriptor.get("target_wall") or out["paper_on"], paper_surfaces=2, paper_walls=2)
    return out


def _key(
    ai: AIProvider,
    plate: np.ndarray,
    surfaces: str,
    walls: np.ndarray,
    plants: np.ndarray,
    others: np.ndarray,
    lamps: np.ndarray,
    metrics: dict,
    variant: int = 0,
) -> np.ndarray | None:
    """Key-colour alpha (plate size, unrefined) if it verifies, after one retry; else None. All masks at plate size:
    SAM's walls, plants, ceiling and floor (`others`) and lamps. Another `variant` is asked afresh, not replayed."""
    colour = key.pick_key(plate)
    metrics["key_colour"] = colour
    for retry in (False, True):
        try:
            keyed = ai.edit_image(plate, key.prompt(surfaces, colour, retry), "4K", variant=variant)
        except AIError as e:
            log.warning("key edit failed: %s", e)
            continue
        if not same_shape(keyed, plate):  # reframed (see plate.same_shape): ask again
            log.warning("key reply came back %dx%d, another shape", *keyed.shape[1::-1])
            continue
        keyed = cv2.resize(keyed, (plate.shape[1], plate.shape[0]), interpolation=cv2.INTER_AREA)
        # the reply can be stretched as the plate can: the paper's edge would be off by more than refine can follow
        stretch = find_stretch(plate, keyed, key.unpainted(keyed, colour))
        if stretch is not None:
            keyed = unstretch(keyed, stretch)
        metrics["key_stretch"] = _percent(stretch)
        a = key.key_alpha(keyed, colour, walls, plants, others)
        c = key.check(plate, keyed, a, walls | plants)
        metrics.update(
            key_ssim=c.room.ssim,
            key_worst_tile=c.room.worst_tile,
            key_shift=c.room.shift_px,
            key_on_walls=c.on_walls,
            key_area=c.area,
            key_retry=retry,
        )
        if c.ok:
            a, removed = key.overpaint(plate, a, lamps)
            metrics["key_overpaint"] = round(removed, 5)
            return a
    return None


def ask_plate(
    ai: AIProvider, original: np.ndarray, instruction: str, variant: int, first: int = 0
) -> tuple[np.ndarray | None, int]:
    """The image model's plate at plate size, asked from attempt `variant` on, and the next attempt's number.
    A reply in another shape is thrown away and asked again, up to PLATE_ASKS attempts in all (numbered from `first`);
    None if none fits."""
    while variant < first + PLATE_ASKS:
        out = ai.edit_image(original, instruction, "4K", variant=variant)
        variant += 1
        if same_shape(out, original):
            H0, W0 = original.shape[:2]
            return cv2.resize(out, plate_size(H0, W0), interpolation=cv2.INTER_AREA), variant
        log.warning("plate reply %d came back %dx%d, another shape: asking again", variant - 1, *out.shape[1::-1])
    return None, variant


def check_gaps(
    original: np.ndarray, edited: np.ndarray, keep: np.ndarray, walls: np.ndarray, plants: np.ndarray
) -> tuple[Verification, np.ndarray] | None:
    """The plate check once more for a clean plate that failed it, with the wall seen round plants as cleaned.

    SAM cuts a plant out of the wall as one blob, so the old wallpaper between its leaves counts as room: cleaned, as
    asked, it fails plate.verify, and its colours would come back as a dark smudge. Here those gaps (mask.wall_gaps)
    are the plate's; the leaves and the rest of the room must still match. If they do: the check, and the photo with
    the gaps cleaned, whose colours the plate takes back outside the walls. Else None. All at the original's size."""
    small = cv2.resize(edited, (original.shape[1], original.shape[0]), interpolation=cv2.INTER_AREA)
    gaps = wall_gaps(small, walls, plants)  # also next to `keep`: the colours taken back are blended over its edge
    photo = np.where(gaps[..., None], small, original)
    v = verify(photo, edited, keep & ~gaps)
    return (v, photo) if v.ok else None


def split_planes(paper: np.ndarray, walls: list[Mask]) -> list[np.ndarray]:
    """The wallpaper area split into wall planes by SAM's wall instances; the largest first.

    Each pixel goes to the instance it lies on (the best-scoring one if several), or else the nearest. Instances
    holding too little of the area join their nearest neighbour, as do walls that overlap across the image rather
    than sit side by side (v1 handles walls side by side, meeting at vertical corners).
    """
    if not walls or not paper.any():
        return [paper]
    H, W = paper.shape
    label = np.full((H, W), -1, np.int32)
    for i, m in enumerate(walls):
        label[(label < 0) & m.mask] = i
    if (label < 0).any() and (label >= 0).any():
        _, idx = cv2.distanceTransformWithLabels(
            (label < 0).astype(np.uint8), cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL
        )
        src = np.zeros(idx.max() + 1, np.int32)
        ys, xs = np.nonzero(label >= 0)
        src[idx[ys, xs]] = label[ys, xs]
        label = np.where(label >= 0, label, src[idx])
    groups = [paper & (label == i) for i in range(len(walls))]
    total = paper.sum()
    groups = sorted((g for g in groups if g.any()), key=lambda g: -g.sum())
    keep = [g for g in groups if g.sum() >= max(PLANE_MIN * total, PLANE_MIN_IMAGE * H * W)] or groups[:1]

    def span(g):
        xs = np.nonzero(g)[1]
        return np.percentile(xs, 1), np.percentile(xs, 99)

    merged: list[np.ndarray] = []
    for g in keep:  # largest first
        a0, a1 = span(g)
        for j, m in enumerate(merged):
            b0, b1 = span(m)
            if min(a1, b1) - max(a0, b0) > PLANE_OVERLAP * min(a1 - a0, b1 - b0):
                merged[j] = m | g
                break
        else:
            merged.append(g)
    rest = paper & ~np.logical_or.reduce(merged)  # small pieces: to the nearest plane
    if rest.any() and len(merged) > 1:
        dist = [cv2.distanceTransform((~m).astype(np.uint8), cv2.DIST_L2, 3) for m in merged]
        near = np.argmin(np.stack(dist), axis=0)
        merged = [m | (rest & (near == i)) for i, m in enumerate(merged)]
    elif rest.any():
        merged[0] = merged[0] | rest
    return merged


def surface_runs(paper: np.ndarray) -> int:
    """Papered surfaces side by side: runs of image columns with paper in them (panels, or walls with a gap between),
    at least RUN_MIN_W of the width; a column counts when RUN_MIN_COL of its height is paper."""
    s = 1024 / max(paper.shape)
    size = (max(1, round(paper.shape[1] * s)), max(1, round(paper.shape[0] * s)))
    has = cv2.resize(paper.astype(np.float32), size, interpolation=cv2.INTER_AREA).mean(0) >= RUN_MIN_COL
    edges = np.flatnonzero(np.diff(np.r_[0, has.astype(np.int8), 0]))
    return int(((edges[1::2] - edges[::2]) >= RUN_MIN_W * size[0]).sum())


def _span(mask: np.ndarray) -> tuple[float, float]:
    xs = np.nonzero(mask)[1]
    return float(np.percentile(xs, 1)), float(np.percentile(xs, 99))


def _fit_plane(mask: np.ndarray, g: WallGeometry, k: float, metrics: dict | None = None) -> tuple[Plane, float]:
    """The plane of geometry g (mask pixels, scaled by k to the plate), grown to hold the wallpaper area in `mask`
    (plate size). Returns (plane, ny0): ny0 is how far the plane grew above its top line (inches, ≤ 0)."""
    corners = (g.corners * k).astype(np.float32)
    w_in, h_in = g.wall_w_in, g.wall_h_in
    src = np.float32([[0, 0], [w_in, 0], [w_in, h_in], [0, h_in]])
    P = cv2.getPerspectiveTransform(src, corners)
    ys, xs = np.nonzero(mask[::4, ::4])
    pts = cv2.perspectiveTransform(np.float32(np.c_[xs * 4, ys * 4])[None], np.linalg.inv(P))[0]
    x0, y0 = np.percentile(pts, 0.1, axis=0)
    x1, y1 = np.percentile(pts, 99.9, axis=0)
    sx, sy = PLANE_SLACK * w_in, PLANE_SLACK * h_in
    nx0 = min(0.0, x0) if x0 < -sx else 0.0
    ny0 = min(0.0, y0) if y0 < -sy else 0.0
    nx1 = max(w_in, x1) if x1 > w_in + sx else w_in
    ny1 = max(h_in, y1) if y1 > h_in + sy else h_in
    if (nx0, ny0, nx1, ny1) != (0.0, 0.0, w_in, h_in):
        rect = np.float32([[nx0, ny0], [nx1, ny0], [nx1, ny1], [nx0, ny1]])
        corners = cv2.perspectiveTransform(rect[None], P)[0].astype(np.float32)
        w_in, h_in = float(nx1 - nx0), float(ny1 - ny0)
        x0, x1, y0, y1 = x0 - nx0, x1 - nx0, y0 - ny0, y1 - ny0
        if metrics is not None:
            metrics["plane_grown_in"] = [round(float(v), 1) for v in (-nx0, -ny0, nx1 - g.wall_w_in, ny1 - g.wall_h_in)]
    area = tuple(float(np.clip(v, 0, lim)) for v, lim in ((x0, w_in), (y0, h_in), (x1, w_in), (y1, h_in)))
    plane = Plane(corners, round(w_in, 2), round(h_in, 2), g.px_per_in * k, g.px_per_in_max * k, area)
    return plane, float(ny0)


def prepare_mockup(
    original: np.ndarray,
    segmenter: Segmenter,
    ai: AIProvider | None = None,
    upscale: bool = True,
    fix: Fix | None = None,
    first_plate: int = 0,
) -> Prepared:
    """Prepare a BGR uint8 room photo. Without `ai` there's no description, no plate edit and no key (golden test).
    `fix`: the admin's corners, ceiling height and brush strokes (RENDER_ENGINE §3.8). `first_plate`: the number of
    the first plate to ask for, past those the admin has thrown away (record.Record.new_plate)."""
    issues: list[str] = []
    fix_issues: list[str] = []  # raised by the fix itself (implausible corners); never cleared by it
    metrics: dict = {}
    H0, W0 = original.shape[:2]

    descriptor: dict = {}
    if ai is not None:
        descriptor = ai.describe(original, describe.PROMPT, describe.SCHEMA)
        if not descriptor.get("is_room_photo", True):
            c, s = score(["not_a_room"])
            return Prepared(None, original, s, c, ["not_a_room"], descriptor)
        descriptor = {**descriptor, **_surfaces(ai, original, descriptor)}
        if fix and fix.surfaces:  # the owner's words for where the paper goes
            s = fix.surfaces
            descriptor |= {"paper_on": s["paper_on"], "paper_surfaces": s["surfaces"], "paper_walls": s["walls"]}
        if descriptor.get("framed_area", "none") != "none":
            issues.append("framed_area")
    target_wall = descriptor.get("target_wall", "the main wall")
    paper_on = descriptor.get("paper_on", target_wall)

    # plate: one image call does the clean plate (if needed) and the 4K upscale together; with several surfaces to
    # paper, all of them are cleaned (one surface keeps the target-wall wording, and its cached plate)
    needs_clean = bool(set(descriptor.get("wall_has", [])) & describe.NEEDS_CLEAN)
    many = descriptor.get("paper_surfaces", 1) > 1
    edited = None
    variant = first_plate
    instruction = clean_prompt(paper_on if many else target_wall) if needs_clean else UPSCALE_PROMPT
    if ai is not None and (needs_clean or upscale):
        try:
            edited, variant = ask_plate(ai, original, instruction, variant, first_plate)
            if edited is None:  # every reply reframed the room
                issues.append("plate_changed_room")
        except AIError as e:
            log.warning("plate edit failed: %s", e)
            issues.append("plate_failed")
    work = edited if edited is not None else original

    wainscot = descriptor.get("framed_area") == "wainscot_above"
    seg = segmenter.segment_many(work, PROMPTS + [WAINSCOT] * wainscot)
    shape = next((m.mask.shape for ms in seg.values() for m in ms), None)
    if shape is None:
        c, s = score(["no_wall"])
        return Prepared(None, work, s, c, ["no_wall"], descriptor, metrics)
    sh, sw = shape
    outside = np.ones((H0, W0), bool)  # the room outside the walls cleaned, before the masks are sorted out
    if needs_clean:
        outside = ~_to(_grown(_union(seg["wall"], WALL_MIN_SCORE, shape)), (W0, H0))
    stretch = find_stretch(original, edited, outside) if edited is not None else None
    if stretch is not None:  # back to the original's shape, and the masks made on the stretched plate with it
        edited = work = straighten(edited, original, outside, stretch)
        for p, found in seg.items():
            seg[p] = [Mask(m.score, unstretch(m.mask.astype(np.uint8), stretch, cv2.INTER_NEAREST) > 0) for m in found]
    protect = _union([m for p in PROTECT for m in seg[p]], PROTECT_MIN_SCORE, shape)
    walls = [m for m in seg["wall"] if m.score >= WALL_MIN_SCORE]
    if not walls:
        c, s = score(["no_wall"])
        return Prepared(None, work, s, c, ["no_wall"], descriptor, metrics)
    target_m = max(walls, key=lambda m: (m.mask & ~protect).sum())
    # SAM's wall mask leaves real windows, mirrors and frames out; one lying largely on it is a patch of sunlight
    # or shadow, so it's wall
    on_wall = [
        m
        for p in OBJECTS
        for m in seg[p]
        if m.score >= PROTECT_MIN_SCORE and (m.mask & target_m.mask).sum() >= ON_WALL * m.mask.sum()
    ]
    if on_wall:
        for p in OBJECTS:
            seg[p] = [m for m in seg[p] if not any(m is f for f in on_wall)]
        protect = _union([m for p in PROTECT for m in seg[p]], PROTECT_MIN_SCORE, shape)
        metrics["light_patches"] = len(on_wall)
    target = (target_m.mask | _union(on_wall, 0.0, shape)) & ~protect
    if wainscot:  # wallpaper goes above the wainscoting only
        target &= ~_union(seg.get(WAINSCOT, []), PROTECT_MIN_SCORE, shape)
    all_walls = _union(walls, WALL_MIN_SCORE, shape) & ~protect
    metrics["wall_score"] = round(target_m.score, 2)
    if target_m.score < 0.5:
        issues.append("weak_wall_mask")

    # verify the edited plate, retrying once, then keep the original's colours outside the walls cleaned
    plate = original
    plate_kind = "original"
    regapped = False  # the plate's wall between leaves was cleaned too (check_gaps)
    drifted = False  # the plate had things in another place, so the original was lined up with it (align)
    if edited is not None:
        if needs_clean:
            keep = ~_to(_grown(all_walls), (W0, H0))
        else:
            keep = np.ones((H0, W0), bool)
        v, photo = verify(original, edited, keep), original
        if not v.ok and ai is not None:
            asked = [(edited, stretch)]
            try:
                retry, variant = ask_plate(ai, original, instruction, variant, first_plate)
                if retry is not None:
                    again = find_stretch(original, retry, keep)
                    if again is not None:
                        retry = straighten(retry, original, keep, again)
                    asked.append((retry, again))
                    v2 = verify(original, retry, keep)
                    if v2.ok or v2.ssim > v.ssim:
                        edited, v, stretch = retry, v2, again
            except AIError as e:
                log.warning("plate retry failed: %s", e)
            # only once both have failed, so a mockup whose plate passes keeps that plate, whatever its plants
            plants_o = _to(_union(seg[FOLIAGE], PROTECT_MIN_SCORE, shape), (W0, H0))
            if not v.ok and needs_clean and plants_o.any():
                walls_o = _to(all_walls, (W0, H0))
                for e, its_stretch in asked:
                    if passed := check_gaps(original, e, keep, walls_o, plants_o):
                        edited, stretch, (v, photo) = e, its_stretch, passed
                        break
        metrics["plate_stretch"] = _percent(stretch)
        metrics["plate_ssim"], metrics["plate_worst_tile"], metrics["plate_shift"] = v.ssim, v.worst_tile, v.shift_px
        if not v.ok:
            issues.append("plate_changed_room")
        pw, ph = edited.shape[1], edited.shape[0]
        weight = cv2.GaussianBlur(cv2.resize(keep.astype(np.float32), (pw, ph)), (0, 0), 0.01 * max(pw, ph))
        photo_at, metrics["plate_drift"] = align(photo, edited, keep)
        drifted = metrics["plate_drift"] >= ALIGN_FULL
        plate = restore_colours(edited, photo_at, weight)
        regapped = photo is not original
        metrics["plate_gaps"] = regapped
        plate_kind = "clean" if needs_clean else "upscaled"
    ph, pw = plate.shape[:2]
    k = pw / sw

    # the key-colour matte: the image model paints the surfaces to paper; verified, else the colour matte below
    keyed = None
    if ai is not None:
        walls_p = upsample(_union(walls, WALL_MIN_SCORE, shape) | target, (pw, ph))
        plants_p = upsample(_union(seg[FOLIAGE], PROTECT_MIN_SCORE, shape), (pw, ph))
        others_p = upsample(_union(seg["ceiling"] + seg["floor"], SURFACE_MIN_SCORE, shape), (pw, ph))
        lamps_p = upsample(_union(seg[LAMP], PROTECT_MIN_SCORE, shape), (pw, ph))
        # a key recorded on the plate with the old wall between the leaves would leave those gaps bare, and one on a
        # plate with doubled outlines, or a stretched one, has the paper's edge in another place: ask again. Should
        # that new key fail, the one there was is still better than none
        moved = 4 if stretch is not None else 2 if drifted else 0
        variants = [int(regapped) + moved, int(regapped)] if moved else [int(regapped)]
        for v_key in variants:
            keyed = _key(ai, plate, paper_on, walls_p, plants_p, others_p, lamps_p, metrics, variant=v_key)
            if keyed is not None:
                break
        metrics["key_variant"] = v_key
        del walls_p, plants_p, others_p, lamps_p
        if keyed is None:
            issues.append("key_failed")
    brush = fix.brush((pw, ph)) if fix else None
    if keyed is not None and brush is not None:  # the admin's strokes, before the planes and the refine
        keyed = np.where(brush > 0, 1.0, np.where(brush < 0, 0.0, keyed)).astype(np.float32)
    if keyed is None and descriptor.get("paper_walls", 1) > 1:
        issues.append("two_walls")  # the colour matte papers one wall only
    metrics["matte"] = "key" if keyed is not None else "colour"

    # wall planes: the keyed area split by SAM's wall instances (one plane without a key); geometry for each, with a
    # second wall's missing ceiling or floor line drawn from the corner it shares with the main wall
    several = descriptor.get("paper_walls", 1) > 1  # SAM may split one wall in two: only split when there are more
    if keyed is None:
        groups = [target]
    else:
        paper_s = _to(keyed > 0.5, (sw, sh))
        groups = split_planes(paper_s, walls) if several else [paper_s]
    if not groups[0].any():
        groups = [target]
    edges_ = all_walls | _union(seg["baseboard"], PROTECT_MIN_SCORE, shape)
    ceiling_m = _union(seg["ceiling"], SURFACE_MIN_SCORE, shape)
    floor_m = _union(seg["floor"], SURFACE_MIN_SCORE, shape) & ~protect
    ceiling_est = descriptor.get("ceiling_height_in")
    ceiling_fix = fix.ceiling_in if fix else None
    g = wall_geometry(
        groups[0], edges_, ceiling_m, floor_m, ceiling_est, descriptor.get("visible_wall_width_in"), None, ceiling_fix
    )
    issues += g.issues
    metrics.update(g.metrics, scale_source=g.scale_source)
    for line in (g.top, g.bottom):
        if line is not None and 0 < line.support < 0.3:
            issues.append("low_line_support")
    if fix and fix.corners:  # the admin's corners replace the detected lines
        g = from_corners(fix.corners_px((sw, sh)), g.metrics["ceiling_in"], (sh, sw))
        fix_issues += g.issues
        metrics.update(g.metrics, scale_source=g.scale_source)
    geoms = [g]
    metrics["wall_corners"] = np.round(g.corners * k, 1).tolist()  # main wall, ceiling to floor, plate px (fixer)
    m0, m1 = _span(groups[0])
    for extra in groups[1:]:
        e0, e1 = _span(extra)
        xc = (m1 + e0) / 2 if (e0 + e1) > (m0 + m1) else (e1 + m0) / 2
        ge = wall_geometry(
            extra, edges_, ceiling_m, floor_m, ceiling_est, None, (xc, g.top.y(xc), g.bottom.y(xc)), ceiling_fix
        )
        issues += [i for i in ge.issues if i in ("geometry_implausible", "scale_unknown")]
        geoms.append(ge)
    metrics["planes"] = len(groups)
    wall_share = float(np.logical_or.reduce(groups).mean())
    metrics["wall_share"] = round(wall_share, 3)
    if wall_share < 0.12:
        issues.append("small_wall")

    # which plane each pixel belongs to: walls side by side, split at vertical lines between them
    order = sorted(range(len(groups)), key=lambda i: sum(_span(groups[i])))
    plane_map = None
    if len(groups) > 1:
        plane_map = np.zeros((ph, pw), np.uint8)
        cols = np.arange(pw)
        for a, b in zip(order, order[1:], strict=False):
            seam = (_span(groups[a])[1] + _span(groups[b])[0]) / 2 * k
            plane_map[:, cols >= seam] = b

    # wall for certain: SAM's walls being papered, shrunk by its own error, away from other surfaces and objects
    paper_s = np.logical_or.reduce(groups)
    papered = _union([m for m in walls if (m.mask & paper_s).sum() >= 0.2 * m.mask.sum()], 0.0, shape)
    r = max(1, round(SAM_ERROR * max(sh, sw)))
    disk = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1,) * 2)
    others = protect | ceiling_m | floor_m
    others |= _union(seg.get(FOLIAGE, []) + seg.get(WAINSCOT, []), PROTECT_MIN_SCORE, shape)
    sure_wall = cv2.erode(papered.astype(np.uint8), disk) & ~cv2.dilate(others.astype(np.uint8), disk).astype(bool)
    sure_p = upsample(sure_wall.astype(bool), (pw, ph))

    # protected objects at plate size; the matte
    gray = cv2.cvtColor(plate, cv2.COLOR_BGR2GRAY).astype(np.float32)
    curtains = upsample(_union(seg["curtain"], PROTECT_MIN_SCORE, shape), (pw, ph))
    wall_zone = fix.wall_zone((pw, ph)) if fix else None  # the admin's "wall colour only" strokes
    if keyed is not None:
        sharp = not (fix and fix.soft_edges)
        metrics["sharp_edges"] = sharp
        alpha = snapped = key.refine(plate, keyed, sharp=sharp)
        alpha, hazed = fill_haze(plate, alpha, sure_p)
        metrics["haze_filled"] = round(hazed, 5)
        _, B = wall_colour(plate, alpha)
        alpha, unmixed = edge_unmix(plate, alpha, B)
        metrics["edge_unmixed"] = round(unmixed, 5)
        if brush is not None:  # what the admin painted stands, whatever the steps since made of it
            alpha = key.obey(alpha, snapped, brush)
        if sharp:
            alpha = key.crisp(alpha, keyed, plate, B)
        del keyed, snapped
        if wall_zone is not None:
            alpha = colour_brush(plate, alpha, wall_zone)
        inner, B = wall_colour(plate, alpha)
        protect_p = upsample(protect, (pw, ph))
        paper_p = alpha > 0.5
    else:
        objects = [upsample(m.mask, (pw, ph)) for p in RIGID for m in seg[p] if m.score >= PROTECT_MIN_SCORE]
        rigid, edge = snap_objects(objects, gray, np.logical_or.reduce([curtains, *objects]))
        protect_p = curtains | rigid
        del objects
        core = upsample(target, (pw, ph)) & ~protect_p
        core, override, snapped = snap_edges(core, gray, protect_p)
        metrics["snapped_edges"] = snapped
        if brush is not None:  # the admin's strokes, before band matting
            core = (core | (brush > 0)) & ~(brush < 0)
        paper_p = core

    # each plane, grown to hold its wallpaper area; origins on the unfolded wall, left to right, ceilings level
    planes: list[Plane] = []
    tops: list[float] = []
    for i, ge in enumerate(geoms):
        mask = paper_p if plane_map is None else paper_p & (plane_map == i)
        if not mask.any():
            mask = upsample(groups[i], (pw, ph))
        plane, ny0 = _fit_plane(mask, ge, k, metrics if i == 0 else None)
        planes.append(plane)
        tops.append(ny0)
    x = 0.0
    for i in order:
        planes[i].origin_in = (x, tops[i])
        x += planes[i].wall_w_in
    metrics["area_in"] = [round(a, 1) for a in planes[0].area_in]
    # still taller than its ceiling, where geometry couldn't put the scale right: designs would show too small
    if g.scale_source == "estimate" and "scale_unknown" not in issues:
        area_h = planes[0].area_in[3] - planes[0].area_in[1]
        if area_h > TALL_MAX * g.metrics["ceiling_in"]:
            issues.append("wall_too_tall")
    if len(planes) > 1:
        metrics["planes_in"] = [[round(p.wall_w_in), round(p.wall_h_in)] for p in planes]

    if metrics["matte"] == "colour":
        # the colour matte; plants are searched for wall among their leaves only within the wallpaper area
        foliage = None
        main = planes[0]
        if any(m.score >= PROTECT_MIN_SCORE for m in seg.get(FOLIAGE, [])):
            a = main.area_in
            quad = cv2.perspectiveTransform(
                np.float32([[a[0], a[1]], [a[2], a[1]], [a[2], a[3]], [a[0], a[3]]])[None], main.homography()
            )[0]
            inside = np.zeros((ph, pw), np.uint8)
            cv2.fillConvexPoly(inside, np.round(quad).astype(np.int32), 1)
            plants = upsample(_union(seg[FOLIAGE], PROTECT_MIN_SCORE, shape), (pw, ph))
            foliage = foliage_zone(plants, core, inside.astype(bool) & ~protect_p)
        alpha, inner, B = wall_alpha(plate, core, override, foliage, edge, curtains)
        if brush is not None:
            alpha = key.obey(alpha, alpha, brush)
            inner, B = wall_colour(plate, alpha)
        if wall_zone is not None:
            alpha = colour_brush(plate, alpha, wall_zone)
            inner, B = wall_colour(plate, alpha)

    # QA on the matte: old wall left unpapered where SAM is sure there's wall, within the wallpaper area of each
    # plane (outside it, wall left plain is on purpose: a frame's moulding, the next wall)
    area = np.zeros((ph, pw), np.uint8)
    for pl_ in planes:
        a = pl_.area_in
        quad = cv2.perspectiveTransform(
            np.float32([[a[0], a[1]], [a[2], a[1]], [a[2], a[3]], [a[0], a[3]]])[None], pl_.homography()
        )[0]
        cv2.fillConvexPoly(area, np.round(quad).astype(np.int32), 1)
    rp = max(1, round(SAM_ERROR * max(ph, pw)))
    area = cv2.erode(area, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * rp + 1,) * 2)).astype(bool)
    panels = descriptor.get("framed_area", "none") not in ("none", "wainscot_above")  # strips between frames
    divider = DIVIDER_IN * planes[0].px_per_in if panels else 0.0
    leak = edge_leak(plate, alpha, B, sure_p & area, divider)
    metrics["edge_sliver"] = round(edge_sliver(plate, alpha, B, area), 4)
    metrics["edge_leak"] = round(leak, 5)
    if leak > LEAK_MAX:
        issues.append("edge_leak")
    if metrics["edge_sliver"] > SLIVER_MAX:
        issues.append("edge_sliver")
    # QA: every surface the surfaces call listed has paper (panels side by side, or walls, each a plane)
    papered = max(surface_runs(alpha > 0.5), len(planes))
    metrics["surfaces_papered"] = papered
    if papered < descriptor.get("paper_surfaces", 1) or len(planes) < descriptor.get("paper_walls", 1):
        issues.append("surfaces_missing")

    if fix:  # the admin has set those parts by hand and checked them on the preview
        metrics["fix"] = fix.kinds()
        metrics["issues_cleared"] = sorted(set(issues) & fix.cleared())
        issues = [i for i in issues if i not in fix.cleared()] + fix_issues
    confidence, state = score(issues)
    issues = sorted(set(issues))
    main = planes[0]
    tpl = Template(
        alpha=alpha,
        B=B,
        S=light_map(B, inner),
        protect=protect_p,
        corners_px=main.corners_px,
        wall_w_in=main.wall_w_in,
        wall_h_in=main.wall_h_in,
        px_per_in=main.px_per_in,
        px_per_in_max=main.px_per_in_max,
        area_in=main.area_in,
        size=(pw, ph),
        plate_kind=plate_kind,
        state=state,
        confidence=confidence,
        issues=issues,
        descriptor=descriptor,
        metrics=metrics,
        origin_in=main.origin_in,
        extra_planes=planes[1:],
        plane_map=plane_map,
    )
    return Prepared(tpl, plate, state, confidence, issues, descriptor, metrics)
