"""Preparation: room photo -> template (once per mockup). RENDER_ENGINE §3."""

import numpy as np

from engine.prep.geometry import detect_lines, scale_px_per_in, wall_corners
from engine.prep.light import light_map
from engine.prep.mask import wall_mask
from engine.template import Template

DEFAULT_CEILING_FT = 8.0


def prepare(plate: np.ndarray, ceiling_ft: float = DEFAULT_CEILING_FT) -> Template:
    """Build a template from a BGR uint8 room photo with one frontal wall."""
    H, W = plate.shape[:2]
    lines = detect_lines(plate)
    alpha, core, B = wall_mask(plate, lines)
    ceiling_in = ceiling_ft * 12.0
    px_per_in = scale_px_per_in(lines, W, ceiling_in)
    return Template(
        alpha=alpha,
        core=core,
        B=B.astype(np.float32),
        S=light_map(B, core),
        corners_px=wall_corners(lines, W),
        wall_w_in=W / px_per_in,
        wall_h_in=ceiling_in,
        px_per_in=px_per_in,
        ceiling_ft=ceiling_ft,
        size=(W, H),
        lines=lines,
    )
