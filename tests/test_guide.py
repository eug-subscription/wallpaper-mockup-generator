"""The "How to measure your wall" image: the design fills every wall, at the right size, and nothing else."""

import numpy as np
import pytest

from engine.guide import FUNKYS, PLATFORMS, PX_PER_IN, WALLS, cover, measure_guide, template, tiled

GREEN, RED = (0, 200, 0), (0, 0, 200)


def flat(colour, w=600, h=400):
    return np.full((h, w, 3), colour, np.uint8)


@pytest.mark.parametrize("platform", PLATFORMS)
def test_the_design_fills_every_opening_and_changes_nothing_else(platform):
    a, b = (measure_guide(FUNKYS[platform], flat(c), "mural", None, 2500).astype(int) for c in (GREEN, RED))
    differs = np.abs(a - b).max(2) > 0
    boxes = np.zeros((2500, 2500), bool)
    for x0, y0, x1, y1 in WALLS:
        boxes[y0:y1, x0:x1] = True
    paper = template(FUNKYS[platform])[..., 3] == 0
    assert paper.any() and (a[paper] == GREEN).all()
    assert not (paper & ~boxes).any()  # no opening outside the walls' boxes, where no design is laid
    assert not (differs & ~boxes).any()


def test_a_mural_covers_the_wall_centred_and_unstretched():
    design = flat(GREEN, 1200, 400)  # three times as wide as high
    design[100:300, 500:700] = RED  # a centred 200 px square
    wall = cover(design, 875, 533)
    ys, xs = np.nonzero(wall[..., 2] > 100)
    w, h = xs.max() - xs.min() + 1, ys.max() - ys.min() + 1
    assert wall.shape == (533, 875, 3)
    assert abs(w - h) <= 1 and abs(w - 200 * 533 / 400) <= 2
    assert abs((xs.min() + xs.max()) / 2 - 437) <= 1


def test_a_pattern_repeats_at_its_true_size():
    tile = flat(GREEN, 280, 280)
    tile[:, :28] = RED  # a stripe at each repeat's left edge
    row = tiled(tile, 875, 533, 28.0)[200, :, 2] > 100
    starts = np.flatnonzero(row & ~np.r_[False, row[:-1]])
    assert np.allclose(np.diff(starts), 28 * PX_PER_IN, atol=1)
