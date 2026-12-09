"""Render: design + template -> finished mockup (per design and mockup). RENDER_ENGINE §4."""

from dataclasses import dataclass
from typing import Literal

import numpy as np

from engine.render.composite import composite
from engine.render.mural import place_mural
from engine.render.pattern import DEFAULT_REPEAT_IN, checker_tile, tile_pattern
from engine.template import Template


@dataclass
class Rendered:
    image: np.ndarray  # BGR uint8
    design_layer: np.ndarray  # the warped design before lighting (for QA)
    placement: dict
    M: np.ndarray  # design pixels -> image pixels


def render(
    plate: np.ndarray,
    tpl: Template,
    design: np.ndarray,
    kind: Literal["mural", "pattern"] = "mural",
    size_in: tuple[float, float] | None = None,
    offset_in: float | None = None,
    offset_y_in: float | None = None,
) -> Rendered:
    """Place a BGR uint8 design on the template's wall.

    Mural: size_in is the mural's (width, height); default the area's height, width from the artwork.
    Pattern: size_in[0] is the repeat width; default 28 in.
    offset_in, offset_y_in: the mural's offset from the area's top-left in inches (default: placed automatically).
    """
    if kind == "mural":
        D, placement, M = place_mural(design, tpl, size_in, offset_in, offset_y_in)
    elif kind == "pattern":
        D, placement, M = tile_pattern(design, tpl, size_in[0] if size_in else DEFAULT_REPEAT_IN)
    else:
        raise ValueError(f"unknown kind: {kind!r}")
    return Rendered(composite(plate, D, tpl.alpha, tpl.B, tpl.S), D, placement, M)


def checker_preview(plate: np.ndarray, tpl: Template) -> np.ndarray:
    """12 in checkerboard on the wall, for the admin's quality gate."""
    return render(plate, tpl, checker_tile(), "pattern", size_in=(24.0, 24.0)).image


__all__ = ["DEFAULT_REPEAT_IN", "Rendered", "checker_preview", "render"]
