"""Preparation pipeline: room photo -> template, confidence, issues and proposed state (RENDER_ENGINE §3).

describe (vision model) -> plate (clean plate or 4K upscale, verified) -> segment (SAM 3) -> geometry and scale ->
wall matte (straight edges, band matting, foliage), wall colour, light map -> confidence. Any step that needs a
network service is passed in, so the golden test can run offline with stored masks.
"""

import logging
from dataclasses import dataclass, field

import cv2
import numpy as np

from engine.ai.base import AIError, AIProvider
from engine.prep import describe
from engine.prep.geometry import wall_geometry
from engine.prep.light import light_map
from engine.prep.mask import foliage_zone, snap_edges, snap_objects, upsample, wall_alpha
from engine.prep.plate import UPSCALE_PROMPT, clean_prompt, plate_size, restore_colours, verify
from engine.prep.segment import Mask
from engine.template import Template

log = logging.getLogger(__name__)

OBJECTS = ["mirror", "window", "door", "picture frame"]  # a "window" lying on SAM's wall is a patch of light
RIGID = [*OBJECTS, "baseboard"]  # straight-sided: their sides are straightened; curtains' are not
PROTECT = [*RIGID, "curtain"]
FOLIAGE = "plant"  # SAM masks a plant as one blob; the wall between its leaves is recovered by colour
WAINSCOT = "wainscoting"  # asked only when the vision model sees wallpaper above wainscoting
PROMPTS = ["wall", "floor", "ceiling", *PROTECT, FOLIAGE]
WALL_MIN_SCORE = 0.4
PROTECT_MIN_SCORE = 0.4
ON_WALL = 0.25  # a "window" or "mirror" with this share inside SAM's wall mask is light or shadow on the wall
SURFACE_MIN_SCORE = 0.5
PLANE_SLACK = 0.01  # the wall plane grows to hold the wallpaper area when it reaches further than this

# Confidence: start at 1 and subtract per issue (start values, calibrated on the test set). RENDER_ENGINE §3.7.
PENALTY = {
    "not_a_room": 1.0,
    "no_wall": 1.0,
    "geometry_implausible": 0.6,
    "plate_changed_room": 0.35,
    "two_walls": 0.35,
    "scale_unknown": 0.3,
    "small_wall": 0.2,
    "weak_wall_mask": 0.15,
    "scale_uncertain": 0.15,
    "ceiling_not_visible": 0.1,
    "floor_not_visible": 0.1,
    "low_line_support": 0.1,
    "framed_area": 0.1,
    "plate_failed": 0.1,
    "ceiling_estimated": 0.05,
}
BLOCKING = {"not_a_room", "no_wall", "geometry_implausible", "plate_changed_room", "scale_unknown"}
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


def _to(mask: np.ndarray, size: tuple[int, int]) -> np.ndarray:
    return cv2.resize(mask.astype(np.uint8) * 255, size, interpolation=cv2.INTER_LINEAR) > 127


def prepare_mockup(
    original: np.ndarray,
    segmenter: Segmenter,
    ai: AIProvider | None = None,
    upscale: bool = True,
) -> Prepared:
    """Prepare a BGR uint8 room photo. Without `ai` there's no description and no plate edit (golden test)."""
    issues: list[str] = []
    metrics: dict = {}
    H0, W0 = original.shape[:2]

    descriptor: dict = {}
    if ai is not None:
        descriptor = ai.describe(original, describe.PROMPT, describe.SCHEMA)
        if not descriptor.get("is_room_photo", True):
            c, s = score(["not_a_room"])
            return Prepared(None, original, s, c, ["not_a_room"], descriptor)
        if descriptor.get("geometry") in ("corner", "multiple_walls"):
            issues.append("two_walls")
        if descriptor.get("framed_area", "none") != "none":
            issues.append("framed_area")

    # plate: one image call does the clean plate (if needed) and the 4K upscale together
    needs_clean = bool(set(descriptor.get("wall_has", [])) & describe.NEEDS_CLEAN)
    edited = None
    instruction = clean_prompt(descriptor.get("target_wall", "the main wall")) if needs_clean else UPSCALE_PROMPT
    if ai is not None and (needs_clean or upscale):
        try:
            edited = cv2.resize(
                ai.edit_image(original, instruction, "4K"), plate_size(H0, W0), interpolation=cv2.INTER_AREA
            )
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
    metrics["wall_share"] = round(float(target.mean()), 3)
    if target_m.score < 0.5:
        issues.append("weak_wall_mask")
    if target.mean() < 0.12:
        issues.append("small_wall")

    # verify the edited plate, retrying once, then keep the original's colours outside the target wall
    plate = original
    plate_kind = "original"
    if edited is not None:
        if needs_clean:
            g = max(3, round(0.03 * max(sh, sw)))
            changed = cv2.dilate(
                all_walls.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * g + 1,) * 2)
            )
            keep = ~_to(changed.astype(bool), (W0, H0))
        else:
            keep = np.ones((H0, W0), bool)
        v = verify(original, edited, keep)
        if not v.ok and ai is not None:
            try:
                retry = cv2.resize(
                    ai.edit_image(original, instruction, "4K", variant=1),
                    plate_size(H0, W0),
                    interpolation=cv2.INTER_AREA,
                )
                v2 = verify(original, retry, keep)
                if v2.ok or v2.ssim > v.ssim:
                    edited, v = retry, v2
            except AIError as e:
                log.warning("plate retry failed: %s", e)
        metrics["plate_ssim"], metrics["plate_worst_tile"], metrics["plate_shift"] = v.ssim, v.worst_tile, v.shift_px
        if not v.ok:
            issues.append("plate_changed_room")
        pw, ph = edited.shape[1], edited.shape[0]
        weight = cv2.GaussianBlur(cv2.resize(keep.astype(np.float32), (pw, ph)), (0, 0), 0.01 * max(pw, ph))
        plate = restore_colours(edited, original, weight)
        plate_kind = "clean" if needs_clean else "upscaled"

    # geometry on the masks, then everything scaled to the plate; the floor line is where the floor meets the wall
    # or its skirting, however tall
    g = wall_geometry(
        target,
        all_walls | _union(seg["baseboard"], PROTECT_MIN_SCORE, shape),
        _union(seg["ceiling"], SURFACE_MIN_SCORE, shape),
        _union(seg["floor"], SURFACE_MIN_SCORE, shape) & ~protect,
        descriptor.get("ceiling_height_in"),
        descriptor.get("visible_wall_width_in"),
    )
    issues += g.issues
    metrics.update(g.metrics, scale_source=g.scale_source)
    for line in (g.top, g.bottom):
        if line is not None and 0 < line.support < 0.3:
            issues.append("low_line_support")

    # protected objects and the wall mask at plate size, with their straight sides and edges snapped
    ph, pw = plate.shape[:2]
    k = pw / sw
    gray = cv2.cvtColor(plate, cv2.COLOR_BGR2GRAY).astype(np.float32)
    objects = [upsample(m.mask, (pw, ph)) for p in RIGID for m in seg[p] if m.score >= PROTECT_MIN_SCORE]
    curtains = upsample(_union(seg["curtain"], PROTECT_MIN_SCORE, shape), (pw, ph))
    rigid, edge = snap_objects(objects, gray, np.logical_or.reduce([curtains, *objects]))
    protect_p = curtains | rigid
    del objects
    core = upsample(target, (pw, ph)) & ~protect_p
    core, override, snapped = snap_edges(core, gray, protect_p)
    metrics["snapped_edges"] = snapped
    corners = (g.corners * k).astype(np.float32)
    wall_w_in, wall_h_in = g.wall_w_in, g.wall_h_in

    # wallpaper area on the wall plane (inches), from the wall mask; the plane grows to hold it (for example when
    # the ceiling is out of frame and the wall reaches higher than the ceiling height assumed)
    src = np.float32([[0, 0], [wall_w_in, 0], [wall_w_in, wall_h_in], [0, wall_h_in]])
    P = cv2.getPerspectiveTransform(src, corners)
    ys, xs = np.nonzero(core[::4, ::4])
    pts = cv2.perspectiveTransform(np.float32(np.c_[xs * 4, ys * 4])[None], np.linalg.inv(P))[0]
    x0, y0 = np.percentile(pts, 0.1, axis=0)
    x1, y1 = np.percentile(pts, 99.9, axis=0)
    sx, sy = PLANE_SLACK * wall_w_in, PLANE_SLACK * wall_h_in
    nx0 = min(0.0, x0) if x0 < -sx else 0.0
    ny0 = min(0.0, y0) if y0 < -sy else 0.0
    nx1 = max(wall_w_in, x1) if x1 > wall_w_in + sx else wall_w_in
    ny1 = max(wall_h_in, y1) if y1 > wall_h_in + sy else wall_h_in
    if (nx0, ny0, nx1, ny1) != (0.0, 0.0, wall_w_in, wall_h_in):
        rect = np.float32([[nx0, ny0], [nx1, ny0], [nx1, ny1], [nx0, ny1]])
        corners = cv2.perspectiveTransform(rect[None], P)[0].astype(np.float32)
        wall_w_in, wall_h_in = float(nx1 - nx0), float(ny1 - ny0)
        x0, x1, y0, y1 = x0 - nx0, x1 - nx0, y0 - ny0, y1 - ny0
        metrics["plane_grown_in"] = [round(float(v), 1) for v in (-nx0, -ny0, nx1 - g.wall_w_in, ny1 - g.wall_h_in)]
    area = (
        float(np.clip(x0, 0, wall_w_in)),
        float(np.clip(y0, 0, wall_h_in)),
        float(np.clip(x1, 0, wall_w_in)),
        float(np.clip(y1, 0, wall_h_in)),
    )
    metrics["area_in"] = [round(a, 1) for a in area]

    # the matte; plants are searched for wall among their leaves only within the wallpaper area
    foliage = None
    if any(m.score >= PROTECT_MIN_SCORE for m in seg.get(FOLIAGE, [])):
        src = np.float32([[0, 0], [wall_w_in, 0], [wall_w_in, wall_h_in], [0, wall_h_in]])
        P = cv2.getPerspectiveTransform(src, corners)
        quad = cv2.perspectiveTransform(
            np.float32([[area[0], area[1]], [area[2], area[1]], [area[2], area[3]], [area[0], area[3]]])[None], P
        )[0]
        inside = np.zeros((ph, pw), np.uint8)
        cv2.fillConvexPoly(inside, np.round(quad).astype(np.int32), 1)
        plants = upsample(_union(seg[FOLIAGE], PROTECT_MIN_SCORE, shape), (pw, ph))
        foliage = foliage_zone(plants, core, inside.astype(bool) & ~protect_p)
    alpha, inner, B = wall_alpha(plate, core, override, foliage, edge, curtains)

    confidence, state = score(issues)
    issues = sorted(set(issues))
    tpl = Template(
        alpha=alpha,
        B=B,
        S=light_map(B, inner),
        protect=protect_p,
        corners_px=corners,
        wall_w_in=round(wall_w_in, 2),
        wall_h_in=round(wall_h_in, 2),
        px_per_in=g.px_per_in * k,
        px_per_in_max=g.px_per_in_max * k,
        area_in=area,
        size=(pw, ph),
        plate_kind=plate_kind,
        state=state,
        confidence=confidence,
        issues=issues,
        descriptor=descriptor,
        metrics=metrics,
    )
    return Prepared(tpl, plate, state, confidence, issues, descriptor, metrics)
