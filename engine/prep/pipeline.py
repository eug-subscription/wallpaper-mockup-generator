"""Preparation pipeline: room photo -> template, confidence, issues and proposed state (RENDER_ENGINE §3).

describe (vision model) -> plate (clean plate or 4K upscale, verified) -> segment (SAM 3) -> geometry and scale ->
soft mask, wall colour, light map -> confidence. Any step that needs a network service is passed in, so the golden
test can run offline with stored masks.
"""

import logging
from dataclasses import dataclass, field

import cv2
import numpy as np

from engine.ai.base import AIError, AIProvider
from engine.prep import describe
from engine.prep.geometry import wall_geometry
from engine.prep.light import light_map
from engine.prep.mask import soft_alpha
from engine.prep.plate import UPSCALE_PROMPT, clean_prompt, plate_size, restore_colours, verify
from engine.prep.segment import Mask
from engine.template import Template

log = logging.getLogger(__name__)

PROTECT = ["mirror", "window", "door", "picture frame", "curtain"]
PROMPTS = ["wall", "floor", "ceiling", *PROTECT]
WALL_MIN_SCORE = 0.4
PROTECT_MIN_SCORE = 0.4
SURFACE_MIN_SCORE = 0.5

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

    seg = segmenter.segment_many(work, PROMPTS)
    shape = next((m.mask.shape for ms in seg.values() for m in ms), None)
    if shape is None:
        c, s = score(["no_wall"])
        return Prepared(None, work, s, c, ["no_wall"], descriptor, metrics)
    sh, sw = shape
    protect = _union([m for p in PROTECT for m in seg[p]], PROTECT_MIN_SCORE, shape)
    r = max(3, round(0.004 * max(sh, sw)))
    protect = cv2.dilate(protect.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1,) * 2))
    protect = protect.astype(bool)
    walls = [m for m in seg["wall"] if m.score >= WALL_MIN_SCORE]
    if not walls:
        c, s = score(["no_wall"])
        return Prepared(None, work, s, c, ["no_wall"], descriptor, metrics)
    target_m = max(walls, key=lambda m: (m.mask & ~protect).sum())
    target = target_m.mask & ~protect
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

    # geometry on the masks, then everything scaled to the plate
    g = wall_geometry(
        target,
        all_walls,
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

    ph, pw = plate.shape[:2]
    k = pw / sw
    core = _to(target, (pw, ph))
    protect_p = _to(protect, (pw, ph))
    alpha, inner, B = soft_alpha(plate, core, protect_p, max(pw, ph) / 2048)
    corners = (g.corners * k).astype(np.float32)

    # wallpaper area on the wall plane (inches), from the target mask
    src = np.float32([[0, 0], [g.wall_w_in, 0], [g.wall_w_in, g.wall_h_in], [0, g.wall_h_in]])
    P = cv2.getPerspectiveTransform(src, corners)
    ys, xs = np.nonzero(core[::4, ::4])
    pts = cv2.perspectiveTransform(np.float32(np.c_[xs * 4, ys * 4])[None], np.linalg.inv(P))[0]
    x0, y0 = np.percentile(pts, 0.5, axis=0)
    x1, y1 = np.percentile(pts, 99.5, axis=0)
    area = (
        float(np.clip(x0, 0, g.wall_w_in)),
        float(np.clip(y0, 0, g.wall_h_in)),
        float(np.clip(x1, 0, g.wall_w_in)),
        float(np.clip(y1, 0, g.wall_h_in)),
    )
    metrics["area_in"] = [round(a, 1) for a in area]

    confidence, state = score(issues)
    issues = sorted(set(issues))
    tpl = Template(
        alpha=alpha,
        B=B,
        S=light_map(B, inner),
        protect=protect_p,
        corners_px=corners,
        wall_w_in=round(g.wall_w_in, 2),
        wall_h_in=round(g.wall_h_in, 2),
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
