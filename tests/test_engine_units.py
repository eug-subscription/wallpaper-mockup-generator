import cv2
import numpy as np
import pytest

from engine import qa
from engine.color import to_lin, to_srgb
from engine.prep.geometry import fit_line, wall_geometry
from engine.prep.light import light_map
from engine.prep.pipeline import score
from engine.prep.plate import align, find_stretch, restore_colours, straighten, verify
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


def test_light_map_evenly_lit_wall_brightest_2_percent_is_one():
    rng = np.random.default_rng(1)
    B = rng.uniform(170, 220, (64, 64, 3)).astype(np.float32)
    core = np.zeros((64, 64), np.uint8)
    core[8:56, 8:56] = 1
    S = light_map(B, core)
    assert np.percentile(S[..., 1][core.astype(bool)], 98) == pytest.approx(1.0, abs=1e-4)


def test_light_map_is_neutral_and_a_sun_patch_does_not_darken_the_wall():
    B = np.zeros((64, 64, 3), np.float32)
    B[:] = (70, 60, 40)  # dark, warm-tinted wall in shade ...
    B[20:40, 20:40] = (200, 225, 250)  # ... with a bright sun patch
    S = light_map(B, np.ones((64, 64), bool))
    assert np.allclose(S[..., 0], S[..., 1]) and np.allclose(S[..., 1], S[..., 2])  # brightness only, no colour
    assert np.median(S[..., 1]) == pytest.approx(0.7, abs=1e-3)  # the shaded wall isn't left dark
    assert 1.0 < S[30, 30, 1] <= 1.2  # the patch is brighter but rolls off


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


def _wall_seen(angle: float, height_px: int = 1000, width_px: int = 900):
    """A 96 in wall turned by `angle` from a level camera 0.8 × the photo's height in focal length: (wall mask, ceiling
    mask, true pixels per inch by column). The photo cuts the floor off; the wall runs to its bottom edge."""
    f, cx, cy = 0.8 * height_px, width_px / 2, height_px / 2
    yy, xx = np.mgrid[:height_px, :width_px]
    s = (xx[0] - cx) / f  # the ray of each column meets the wall z = 100 + x·tan(angle)
    ppi = f * (1 - s * np.tan(np.radians(angle))) / 100
    top, bottom = cy - 45 * ppi, cy + 51 * ppi  # the ceiling 45 in above the camera, the floor 51 in below
    return (yy > top) & (yy < bottom), yy <= top, ppi


@pytest.mark.parametrize("angle", [-35, 0, 35])
def test_a_hidden_floor_is_found_from_the_paper_when_the_estimate_is_far_too_wide(angle):
    wall, ceiling, ppi = _wall_seen(angle)
    g = wall_geometry(wall, wall, ceiling, None, visible_width_estimate_in=900 / (0.6 * ppi.mean()))  # 60% of the scale
    assert g.metrics["scale_raised"] > 1.25
    for x in (50, 450, 850):  # at both ends too: the lines converge as the real ones do
        assert (g.bottom.y(x) - g.top.y(x)) / 96 == pytest.approx(ppi[x], rel=0.03)
    upside_down = wall_geometry(wall[::-1], wall[::-1], None, ceiling[::-1], visible_width_estimate_in=900 / 3)
    assert upside_down.px_per_in == pytest.approx(g.px_per_in, rel=0.02)  # a hidden ceiling, the same way


def test_a_believable_estimate_is_left_alone():
    wall, ceiling, ppi = _wall_seen(0)
    g = wall_geometry(wall, wall, ceiling, None, visible_width_estimate_in=900 / (0.85 * ppi.mean()))
    assert "scale_raised" not in g.metrics and g.px_per_in == pytest.approx(0.85 * ppi.mean(), rel=0.01)


def test_neither_line_visible_still_fits_under_the_ceiling():
    wall = np.ones((1000, 900), bool)
    g = wall_geometry(wall, wall, None, None, visible_width_estimate_in=200)
    assert g.wall_h_in == 96 and g.px_per_in == pytest.approx(1000 / 96, rel=0.02)
    assert "wall_too_tall" not in g.issues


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


def furnished(dx: int = 0, dy: int = 0) -> np.ndarray:
    """A plain room, 3200 × 2400 like a plate, with a sideboard and a jug on the right, moved by dx, dy."""
    img = np.full((2400, 3200, 3), (215, 222, 228), np.uint8)
    img[1800:] = (110, 150, 180)
    img[400:1200, 160:800] = (60, 50, 45)  # a window on the left, which never moves
    cv2.rectangle(img, (1800 + dx, 1320 + dy), (2800 + dx, 1920 + dy), (70, 110, 160), -1)
    cv2.circle(img, (2400 + dx, 1200 + dy), 120, (235, 240, 245), -1)
    return cv2.GaussianBlur(img, (0, 0), 4)


def photo_of(plate: np.ndarray) -> np.ndarray:
    return cv2.resize(plate, (800, 600), interpolation=cv2.INTER_AREA)


def stretched(img: np.ndarray, by: float = 4800 / 3584 / (4 / 3)) -> np.ndarray:
    """The image model's copy of a 4:3 picture, in its own 4800 × 3584 (Kitchen in California): 0.45% wider."""
    M = np.float64([[by, 0, (by - 1) / 2], [0, 1, 0]])
    return cv2.warpAffine(img, M, img.shape[1::-1], flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)


def test_the_models_stretch_is_taken_out():
    plate, keep = furnished(), np.ones((600, 800), bool)
    photo, copy = photo_of(plate), stretched(plate)
    stretch = find_stretch(photo, copy, keep)
    assert stretch[0, 0] == pytest.approx(1.00446, abs=3e-4) and stretch[1, 1] == pytest.approx(1, abs=3e-4)
    off = lambda p: np.percentile(np.abs(p.astype(int) - plate).max(-1), 99.9)  # noqa: E731
    back = straighten(copy, photo, keep, stretch)
    assert off(copy) > 40 and off(back) < 8
    assert np.abs(back[:, -14:].astype(int) - plate[:, -14:]).max() < 12  # the strip the copy had cut off
    assert align(photo, back, keep)[1] < 1


def test_what_moved_by_itself_is_no_stretch():
    photo, keep = photo_of(furnished()), np.ones((600, 800), bool)
    assert find_stretch(photo, furnished(), keep) is None
    assert find_stretch(photo, furnished(0, 9), keep) is None  # the sideboard; the window and the floor stayed


def test_colours_go_back_where_the_plate_has_each_thing():
    # 365 and 369: the model moved the furniture a few pixels, the check let it through, and the original's colours
    # in their old place gave it a second outline
    photo, plate, keep = photo_of(furnished()), furnished(6, 3), np.ones((600, 800), bool)
    assert verify(photo, plate, keep).ok
    moved, drift = align(photo, plate, keep)
    assert drift == pytest.approx(np.hypot(6, 3), abs=1)
    everywhere = np.ones((2400, 3200), np.float32)
    off = lambda p: np.percentile(np.abs(p.astype(int) - plate).max(-1)[1000:2000, 1700:2900], 99)  # noqa: E731
    assert off(restore_colours(plate, photo, everywhere)) > 20  # the second outline
    assert off(restore_colours(plate, moved, everywhere)) < 5
    assert (moved[:, :300] == photo[:, :300]).all()  # the window didn't move, so nothing there does


def test_a_plate_in_place_is_left_alone():
    photo = photo_of(furnished())
    moved, drift = align(photo, furnished(), np.ones((600, 800), bool))
    assert (moved == photo).all() and drift < 1


def test_a_repainted_wall_moves_nothing():
    photo, keep = photo_of(furnished()), np.ones((600, 800), bool)
    photo[60:440:20, 250:] = 20  # old striped wallpaper, gone from the plate
    keep[40:460, 230:] = False
    moved, _ = align(photo, furnished(), keep)
    assert (moved[:, :200] == photo[:, :200]).all() and (moved[480:] == photo[480:]).all()


def test_mural_narrower_than_wall_is_scaled_to_cover_it():
    tpl = flat_template(px_per_in=10.0)  # 40 × 30 in
    design = np.random.default_rng(6).integers(0, 256, (100, 100, 3), np.uint8)  # square artwork
    r = render(np.full((300, 400, 3), 128, np.uint8), tpl, design, "mural")
    assert r.placement["mural_w_in"] == pytest.approx(40.0) and r.placement["mural_h_in"] == pytest.approx(40.0)
    assert -10.0 <= r.placement["offset_y_in"] <= 0.0  # cropped top or bottom, never short of the wall
    rows = r.design_layer.reshape(-1, 400 * 3)
    assert not (rows[:5] == rows[0]).all()  # the top isn't one row smeared downwards


def test_pattern_covers_wall_beyond_the_plane():
    tpl = flat_template(px_per_in=10.0)
    tpl.corners_px = np.float32([[0, 100], [400, 100], [400, 300], [0, 300]])  # plane covers the lower 2/3 only
    tpl.wall_h_in = 20.0
    tile = np.random.default_rng(7).integers(0, 256, (50, 50, 3), np.uint8)
    r = render(np.full((300, 400, 3), 128, np.uint8), tpl, tile, "pattern", size_in=(5.0, 5.0))
    D = r.design_layer.astype(int)
    assert np.abs(D[10:40, 60:100] - D[110:140, 60:100]).max() <= 1  # one repeat (50 px) after another, above too


def _wall_photo(h=400, w=600, top=100, wall=200, ceiling=235):
    img = np.full((h, w, 3), ceiling, np.uint8)
    img[top:] = wall
    return img


def test_wavy_sam_edge_snaps_to_the_straight_image_edge():
    from engine.prep.mask import snap_edges, wall_alpha

    img = _wall_photo()  # ceiling above row 100, wall below, low contrast
    core = np.zeros((400, 600), bool)
    for x in range(600):
        core[100 + int(6 * np.sin(x / 9)) :, x] = True  # SAM's outline wobbles ±6 px round the edge
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(np.float32)
    core, override, sides = snap_edges(core, gray, np.zeros_like(core))
    assert "top" in sides
    alpha, _, _ = wall_alpha(img, core, override)
    assert (alpha[:99] < 0.01).all() and (alpha[101:200] > 0.99).all()


def test_wall_between_leaves_is_recovered():
    from engine.prep.mask import wall_alpha

    img = _wall_photo(top=0)
    leaves = np.zeros((400, 600), bool)
    for x in range(200, 400, 20):
        leaves[150:250, x : x + 8] = True  # dark leaves with wall between them
    img[leaves] = (40, 70, 40)
    plant = np.zeros_like(leaves)
    plant[140:260, 190:410] = True  # SAM masks the whole plant as one blob
    alpha, _, _ = wall_alpha(img, ~plant, foliage=plant)
    assert (alpha[leaves] < 0.05).all()
    assert (alpha[plant & ~cv2.dilate(leaves.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool)] > 0.9).all()


def test_ragged_window_top_is_straightened():
    from engine.prep.mask import snap_objects

    img = _wall_photo(top=0)
    img[150:350, 200:400] = 250  # a white window frame on the wall
    window = np.zeros((400, 600), bool)
    window[150:350, 200:400] = True
    window[150:165, 200:400:7] = False  # SAM's outline bites into the top edge
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(np.float32)
    snapped, edge = snap_objects([window], gray, window)
    assert snapped[150:350, 200:400].all() and not snapped[:149].any()
    assert edge[148, 300] == pytest.approx(1.0) and edge[151, 300] == pytest.approx(0.0)


def test_wall_plane_grows_to_hold_a_wall_taller_than_assumed():
    from engine.prep.pipeline import prepare_mockup
    from engine.prep.segment import Mask

    class Seg:  # a tall wall to the top of the frame, floor below it
        def segment_many(self, image, prompts):
            wall, floor = np.zeros((900, 400), bool), np.zeros((900, 400), bool)
            wall[:800], floor[800:] = True, True
            return {p: [] for p in prompts} | {"wall": [Mask(0.9, wall)], "floor": [Mask(0.9, floor)]}

    p = prepare_mockup(_wall_photo(h=900, w=400, top=0), Seg(), ai=None, upscale=False)
    tpl = p.template
    # without a width estimate, scale is a placeholder 400 px / 120 in; 96 in above the floor ends at y = 480
    assert tpl.corners_px[0][1] == pytest.approx(0, abs=4)
    assert tpl.area_in[1] == pytest.approx(0, abs=1) and tpl.wall_h_in == pytest.approx(240, abs=2)
