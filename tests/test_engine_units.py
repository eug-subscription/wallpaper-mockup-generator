import cv2
import numpy as np
import pytest

from engine import qa
from engine.color import to_lin, to_srgb
from engine.prep.geometry import fit_line, wall_geometry
from engine.prep.light import light_map
from engine.prep.pipeline import score
from engine.prep.plate import restore_colours, verify
from engine.render import render
from engine.render.composite import composite
from engine.template import Template


def flat_template(w=400, h=300, px_per_in=10.0):
    """A frontal wall filling the whole image, lit evenly."""
    return Template(
        alpha=np.ones((h, w), np.float32),
        B=np.full((h, w, 3), 128, np.float32),
        S=np.ones((h, w, 3), np.float32),
        protect=np.zeros((h, w), bool),
        corners_px=np.float32([[0, 0], [w, 0], [w, h], [0, h]]),
        wall_w_in=w / px_per_in,
        wall_h_in=h / px_per_in,
        px_per_in=px_per_in,
        px_per_in_max=px_per_in,
        area_in=(0.0, 0.0, w / px_per_in, h / px_per_in),
        size=(w, h),
    )


def test_homography_round_trip_under_1px():
    tpl = flat_template()
    tpl.corners_px = np.float32([[12, 30], [390, 8], [380, 290], [20, 260]])  # angled wall
    P = tpl.homography()
    pts_in = np.random.default_rng(0).uniform([0, 0], [tpl.wall_w_in, tpl.wall_h_in], (50, 2))
    px = cv2.perspectiveTransform(pts_in[None].astype(np.float64), P)
    back = cv2.perspectiveTransform(px, np.linalg.inv(P))[0]
    assert np.abs(cv2.perspectiveTransform(back[None], P) - px).max() < 1.0


def test_pattern_repeat_in_px_equals_inches_times_px_per_in():
    tpl = flat_template(px_per_in=10.0)
    tile = np.full((100, 100, 3), 255, np.uint8)
    tile[:, :10] = 0  # dark stripe at the left edge of each repeat
    plate = np.full((300, 400, 3), 128, np.uint8)
    r = render(plate, tpl, tile, "pattern", size_in=(10.0, 10.0))
    row = r.image[150, :, 1].astype(int)
    starts = np.where((row[1:] < 100) & (row[:-1] >= 100))[0]
    assert len(starts) >= 3
    assert np.allclose(np.diff(starts), 10.0 * 10.0, atol=1)


def test_pattern_tiles_start_at_area_top_left():
    tpl = flat_template(px_per_in=10.0)
    tpl.area_in = (7.0, 3.0, 40.0, 30.0)
    tile = np.full((100, 100, 3), 255, np.uint8)
    tile[:10, :10] = 0  # dark corner marks each tile's origin
    r = render(np.full((300, 400, 3), 128, np.uint8), tpl, tile, "pattern", size_in=(10.0, 10.0))
    assert r.design_layer[35, 75].max() < 60  # 3 in down, 7 in across = (30, 70) px, plus half the mark
    assert r.design_layer[35, 55].min() > 200


def test_pattern_repeat_measured_by_qa():
    tpl = flat_template(w=400, h=600, px_per_in=10.0)
    rng = np.random.default_rng(5)
    tile = cv2.GaussianBlur(rng.integers(0, 256, (120, 100, 3), np.uint8), (0, 0), 3)  # 10 × 12 in repeat
    plate = np.full((600, 400, 3), 128, np.uint8)
    r = render(plate, tpl, tile, "pattern", size_in=(10.0, 12.0))
    assert qa.measured_repeat_ratio(r.design_layer, tpl, r.placement["repeat_h_in"]) == pytest.approx(1.0, abs=0.02)


def test_mural_fills_area_height_and_never_upscales_design():
    tpl = flat_template(px_per_in=10.0)
    tpl.area_in = (0.0, 5.0, 40.0, 25.0)
    design = np.full((50, 100, 3), 90, np.uint8)  # 2:1 artwork, smaller than the wall needs
    r = render(np.full((300, 400, 3), 128, np.uint8), tpl, design, "mural")
    assert r.placement["mural_h_in"] == 20.0 and r.placement["mural_w_in"] == 40.0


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
    tpl.issues, tpl.metrics = ["ceiling_not_visible"], {"wall_score": 0.9}
    tpl.save(tmp_path)
    back = Template.load(tmp_path)
    assert back.size == tpl.size and back.px_per_in == tpl.px_per_in and back.area_in == tpl.area_in
    assert back.issues == tpl.issues and back.metrics == tpl.metrics
    assert np.allclose(back.alpha, tpl.alpha, atol=1 / 255)
    assert np.allclose(back.B, tpl.B, atol=0.125)
    assert np.allclose(back.corners_px, tpl.corners_px)


def test_ransac_ignores_outliers():
    xs = np.arange(0, 200, 2.0)
    ys = 0.05 * xs + 30
    ys[::7] += 40  # a ceiling lamp, a mirror arch
    k, b, inl = fit_line(xs, ys, tol=1.0)
    assert k == pytest.approx(0.05, abs=1e-3) and b == pytest.approx(30, abs=0.5)
    assert inl.sum() == len(xs) - len(xs[::7])


def test_angled_wall_is_wider_than_its_frontal_projection():
    # a wall receding to the right: 600 px tall on the left, 300 px on the right
    H, W = 1000, 1000
    target = np.zeros((H, W), bool)
    ceiling, floor = np.zeros((H, W), bool), np.zeros((H, W), bool)
    for x in range(W):
        top, bottom = int(200 + 150 * x / W), int(800 - 150 * x / W)
        target[top:bottom, x] = True
        ceiling[:top, x] = True
        floor[bottom:, x] = True
    g = wall_geometry(target, target, ceiling, floor)
    assert g.scale_source == "ceiling" and g.wall_h_in == 96
    frontal_width = 96 * W / 600  # what the near edge's scale alone would suggest
    assert g.wall_w_in > frontal_width
    assert g.px_per_in_max == pytest.approx(600 / 96, rel=0.02)


def test_scale_falls_back_to_estimate_without_ceiling_or_floor():
    target = np.zeros((500, 800), bool)
    target[0:400, :] = True
    g = wall_geometry(target, target, None, None, visible_width_estimate_in=100)
    assert g.scale_source == "estimate"
    assert {"ceiling_not_visible", "floor_not_visible"} <= set(g.issues)
    assert g.px_per_in == pytest.approx(800 / 100, rel=0.01)


def test_states_from_issues():
    assert score([]) == (1.0, "ready")
    assert score(["ceiling_not_visible", "floor_not_visible"])[1] == "ready"
    assert score(["two_walls"])[1] == "needs_fix"
    assert score(["plate_changed_room"])[1] == "needs_fix"  # blocking even though 0.65 ≥ 0.5
    assert score(["not_a_room"])[1] == "excluded"


def test_plate_verification_and_colour_restore():
    rng = np.random.default_rng(4)
    room = cv2.GaussianBlur(rng.integers(0, 256, (300, 400, 3), np.uint8), (0, 0), 4)
    keep = np.ones((300, 400), bool)
    upscaled = cv2.resize(room, (800, 600), interpolation=cv2.INTER_CUBIC)
    assert verify(room, upscaled, keep).ok
    moved = upscaled.copy()
    moved[200:400, 300:500] = 30  # a dark object appears
    assert not verify(room, moved, keep).ok
    tinted = np.clip(upscaled.astype(int) + 12, 0, 255).astype(np.uint8)
    fixed = restore_colours(tinted, room, np.ones((600, 800), np.float32))
    assert np.abs(fixed.astype(int) - upscaled.astype(int)).mean() < 3
