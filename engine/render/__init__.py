"""Render: design + template -> finished mockup (per design and mockup). RENDER_ENGINE §4."""

from typing import Literal

import numpy as np

from engine.render.composite import composite
from engine.render.mural import place_mural
from engine.render.pattern import DEFAULT_REPEAT_IN, tile_pattern
from engine.template import Template


def render(
    plate: np.ndarray,
    tpl: Template,
    design: np.ndarray,
    kind: Literal["mural", "pattern"] = "mural",
    size_in: tuple[float, float] | None = None,
) -> tuple[np.ndarray, dict]:
    """Place a BGR uint8 design on the template's wall. Returns (BGR uint8 image, placement).

    Mural: size_in is the mural's (width, height); default floor to ceiling, width from the artwork.
    Pattern: size_in[0] is the repeat width; default 28 in.
    """
    P = tpl.homography()
    if kind == "mural":
        D, placement = place_mural(design, tpl, P, size_in)
    elif kind == "pattern":
        D, placement = tile_pattern(design, tpl, P, size_in[0] if size_in else DEFAULT_REPEAT_IN)
    else:
        raise ValueError(f"unknown kind: {kind!r}")
    return composite(plate, D, tpl.alpha, tpl.B, tpl.S), placement
