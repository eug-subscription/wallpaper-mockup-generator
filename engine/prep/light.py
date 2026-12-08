"""Light map S (RENDER_ENGINE §3.6).

Owner's choice (8 Dec 2026): the light changes only brightness, not colour, so the design keeps its own colours, and a
bright sun patch doesn't darken the rest of the wall.
"""

import numpy as np

from engine.color import to_lin

TYPICAL = 0.7  # the wall's median brightness is at least this (rooms with a strong sun patch are lifted)
KNEE, TOP = 1.0, 1.2  # brightness above KNEE (a lifted sun patch) rolls off smoothly towards TOP


def light_map(B, core):
    """Linear light map, neutral (grey), with the paint removed: the brightest 2% of the wall = 1.0, unless that
    leaves the wall's median below TYPICAL; then the median is TYPICAL and brighter patches roll off."""
    B_lin = to_lin(np.clip(B, 0, 255).astype(np.uint8))
    m = core.astype(bool)
    S = B_lin / B_lin[m].mean(0)
    Y = 0.0722 * S[..., 0] + 0.7152 * S[..., 1] + 0.2126 * S[..., 2]  # BGR order
    Y = Y * max(1 / np.percentile(Y[m], 98), TYPICAL / np.percentile(Y[m], 50))
    over = Y > KNEE
    Y[over] = KNEE + (TOP - KNEE) * (1 - np.exp(-(Y[over] - KNEE) / (TOP - KNEE)))
    return np.repeat(Y[..., None], 3, axis=2).astype(np.float32)
