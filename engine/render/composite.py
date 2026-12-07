"""Light the placed design and composite it into the room (RENDER_ENGINE §4.5, §4.6)."""

import numpy as np

from engine.color import to_lin, to_srgb


def composite(plate, D, alpha, B, S):
    """out = I + alpha * (DS - B), with DS = srgb(lin(D) * S). Returns BGR uint8."""
    # light the design with the wall's own light, in linear space
    DS = to_srgb(to_lin(D) * S)
    # swap the wall's contribution for the lit design; keeps photo grain, soft shadows and clean edges
    out = plate.astype(np.float32) + alpha[..., None] * (DS - B)
    return np.clip(out, 0, 255).astype(np.uint8)
