import cv2
import numpy as np
import pytest

from engine import Template, render
from engine.color import to_lin, to_srgb
from engine.prep.light import light_map
from engine.render.composite import composite


def flat_template(w=400, h=300, px_per_in=10.0):
    """A frontal wall filling the whole image, lit evenly."""
    return Template(
        alpha=np.ones((h, w), np.float32),
        core=np.ones((h, w), np.uint8),
        B=np.full((h, w, 3), 128, np.float32),
        S=np.ones((h, w, 3), np.float32),
        corners_px=np.float32([[0, 0], [w, 0], [w, h], [0, h]]),
        wall_w_in=w / px_per_in,
        wall_h_in=h / px_per_in,
        px_per_in=px_per_in,
        ceiling_ft=h / px_per_in / 12,
        size=(w, h),
    )


def test_homography_round_trip_under_1px():
    tpl = flat_template()
    tpl.corners_px = np.float32([[12, 30], [390, 8], [380, 290], [20, 260]])  # angled wall
    P = tpl.homography()
    pts_in = np.random.default_rng(0).uniform([0, 0], [tpl.wall_w_in, tpl.wall_h_in], (50, 2))
    px = cv2.perspectiveTransform(pts_in[None].astype(np.float64), P)
    back = cv2.perspectiveTransform(px, np.linalg.inv(P))[0]
    err_px = np.abs(cv2.perspectiveTransform(back[None], P) - px).max()
    assert err_px < 1.0
    corners = cv2.perspectiveTransform(
        np.float64([[[0, 0], [tpl.wall_w_in, 0], [tpl.wall_w_in, tpl.wall_h_in], [0, tpl.wall_h_in]]]), P
    )[0]
    assert np.abs(corners - tpl.corners_px).max() < 1e-3


def test_pattern_repeat_in_px_equals_inches_times_px_per_in():
    tpl = flat_template(px_per_in=10.0)
    tile = np.full((50, 50, 3), 255, np.uint8)
    tile[:, :5] = 0  # dark stripe at the left edge of each repeat
    plate = np.full((300, 400, 3), 128, np.uint8)
    out, placement = render(plate, tpl, tile, "pattern", size_in=(10.0, 10.0))
    assert placement["repeat_w_in"] == 10.0
    row = out[150, :, 1].astype(int)
    starts = np.where((row[1:] < 100) & (row[:-1] >= 100))[0]
    assert len(starts) >= 3
    assert np.allclose(np.diff(starts), 10.0 * 10.0, atol=1)


def test_light_map_brightest_2_percent_is_one():
    rng = np.random.default_rng(1)
    B = rng.uniform(60, 220, (64, 64, 3)).astype(np.float32)
    core = np.zeros((64, 64), np.uint8)
    core[8:56, 8:56] = 1
    S = light_map(B, core)
    Y = 0.0722 * S[..., 0] + 0.7152 * S[..., 1] + 0.2126 * S[..., 2]
    assert np.percentile(Y[core.astype(bool)], 98) == pytest.approx(1.0, abs=1e-4)


def test_composite_keeps_room_where_alpha_is_zero():
    rng = np.random.default_rng(2)
    plate = rng.integers(0, 256, (32, 32, 3), np.uint8)
    D = rng.integers(0, 256, (32, 32, 3), np.uint8)
    out = composite(plate, D, np.zeros((32, 32), np.float32), plate.astype(np.float32), np.ones((32, 32, 3)))
    assert np.array_equal(out, plate)


def test_composite_shows_design_on_bare_evenly_lit_wall():
    rng = np.random.default_rng(3)
    plate = np.full((32, 32, 3), 140, np.uint8)
    D = rng.integers(0, 256, (32, 32, 3), np.uint8)
    out = composite(plate, D, np.ones((32, 32), np.float32), plate.astype(np.float32), np.ones((32, 32, 3)))
    assert np.abs(out.astype(int) - D.astype(int)).max() <= 1


def test_srgb_linear_round_trip():
    x = np.arange(256, dtype=np.uint8)
    assert np.abs(to_srgb(to_lin(x)) - x).max() < 0.01


def test_template_save_load_round_trip(tmp_path):
    tpl = flat_template()
    tpl.lines = {"k": 0.0, "b_top": 1.0, "floor": 299.0, "skirting": 280.0}
    tpl.save(tmp_path)
    back = Template.load(tmp_path)
    assert back.size == tpl.size
    assert back.px_per_in == tpl.px_per_in
    assert back.lines == tpl.lines
    assert np.allclose(back.alpha, tpl.alpha)
    assert np.allclose(back.B, tpl.B, atol=0.125)
    assert np.allclose(back.corners_px, tpl.corners_px)
