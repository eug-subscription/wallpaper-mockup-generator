"""Light map S (RENDER_ENGINE §3.6)."""

import numpy as np

from engine.color import to_lin


def light_map(B, core):
    """Linear light map with the paint's tint removed; brightest 2% of the wall = 1.0."""
    B_lin = to_lin(np.clip(B, 0, 255).astype(np.uint8))
    m = core.astype(bool)
    mean_c = B_lin[m].mean(0)
    S = B_lin / mean_c
    Y = 0.0722 * S[..., 0] + 0.7152 * S[..., 1] + 0.2126 * S[..., 2]  # BGR order
    return (S / np.percentile(Y[m], 98)).astype(np.float32)
