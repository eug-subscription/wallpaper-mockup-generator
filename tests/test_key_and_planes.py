"""Key-colour matte and multi-wall planes (RENDER_ENGINE §3.6, §4)."""

import cv2
import numpy as np
import pytest

from engine.prep import key
from engine.prep.mask import edge_unmix, wall_colour
from engine.prep.pipeline import split_planes
from engine.prep.segment import Mask
from engine.render import render
from engine.template import Plane, Template


def room(h=240, w=320):
    """A beige wall with a dark 'lamp' disc and a thin 'cord' in front of it."""
    img = np.full((h, w, 3), (190, 205, 215), np.uint8)
    yy, xx = np.mgrid[:h, :w]
    lamp = (yy - 150) ** 2 + (xx - 120) ** 2 < 30**2
    cord = (np.abs(xx - 120) <= 1) & (yy < 150)
    img[lamp | cord] = (40, 50, 60)
    return img, lamp | cord


def keyed_version(img, objects, colour="green"):
    out = img.copy()
    out[~objects] = (0, 255, 0) if colour == "green" else (255, 0, 255)
    return out


def test_key_alpha_recovers_the_wall_round_thin_objects():
    img, objects = room()
    a = key.key_alpha(keyed_version(img, objects), "green", np.ones(objects.shape, bool))
    assert (a[objects] < 0.05).all()  # lamp and the 3 px cord stay unpapered
    assert (a[~objects] > 0.95).mean() > 0.999


def test_key_alpha_drops_specks_and_keeps_off_other_surfaces():
    img, objects = room()
    walls = np.zeros(objects.shape, bool)
    walls[40:, :290] = True
    keyed = img.copy()
    keyed[walls & ~objects] = (255, 0, 255)
    keyed[5:8, 300:303] = (255, 0, 255)  # a stray dot far from SAM's walls
    keyed[:40, 100:200] = (255, 0, 255)  # paint spilling from the wall onto the ceiling
    ceiling = np.zeros(objects.shape, bool)
    ceiling[:38] = True
    a = key.key_alpha(keyed, "magenta", walls, others=ceiling)
    assert a[6, 301] == 0
    assert (a[:25, 100:200] == 0).all()  # cut on the ceiling beyond the reach (10 px here)
    assert (a[35:40, 110:190] > 0.95).all()  # but not within it: SAM's outlines are coarse


def test_key_alpha_trusts_the_key_between_leaves_and_on_a_panel_sam_missed():
    h, w = 240, 320
    img = np.full((h, w, 3), (190, 205, 215), np.uint8)
    keyed = img.copy()
    keyed[20:200, 20:200] = (255, 0, 255)  # the wall SAM found
    walls = np.zeros((h, w), bool)
    walls[20:200, 20:200] = True
    keyed[60:140, 205:300] = (255, 0, 255)  # a panel beside it, past a moulding, that SAM missed
    plants = np.zeros((h, w), bool)
    plants[100:200, 60:180] = True  # a plant blob SAM cut out of its wall ...
    walls &= ~plants
    gaps = np.zeros((h, w), bool)
    gaps[120:200:8, 70:170:8] = True  # ... with the wall in small gaps between its leaves
    keyed[(plants & ~gaps)] = (40, 90, 40)
    a = key.key_alpha(keyed, "magenta", walls, plants)
    assert (a[gaps] > 0.95).all()  # deep inside the blob and tiny: kept
    assert (a[60:140, 205:300] > 0.95).all()  # kept whole, far beyond the reach (10 px here)
    assert (key.key_alpha(keyed, "magenta", walls)[gaps] == 0).all()  # without the plant masks: specks, dropped
    ceiling = np.zeros((h, w), bool)
    ceiling[:, 260:] = True
    a = key.key_alpha(keyed, "magenta", walls, plants, ceiling)
    assert (a[60:140, 265:300] == 0).all() and (a[60:140, 205:255] > 0.95).all()  # never on the ceiling beyond reach


def test_overpaint_keeps_only_wall_coloured_key_inside_a_lamp():
    img, objects = room()
    lamp = np.zeros(objects.shape, bool)
    lamp[110:190, 80:160] = True  # SAM's lamp mask, larger than the lamp
    a = (~objects | lamp).astype(np.float32)  # the model painted over the lamp (the cord above it is right)
    out, removed = key.overpaint(img, a, lamp)
    assert (out[objects & lamp] < 0.05).all()  # the dark lamp unpapered again
    assert (out[lamp & ~objects] > 0.95).all()  # the wall round it inside the mask stays papered
    assert (out[~lamp] == a[~lamp]).all() and removed > 0


def test_refine_snaps_onto_a_visible_edge_and_with_sharp_keeps_the_keys_edge_on_a_flat_one():
    h, w = 240, 320
    yy, xx = np.mgrid[:h, :w]
    disc = (yy - 120) ** 2 + (xx - 160) ** 2 < 40**2
    key_disc = (yy - 120) ** 2 + (xx - 160) ** 2 < 42**2  # the model's edge, 2 px out
    a = (~key_disc).astype(np.float32)
    dark = np.full((h, w, 3), 230, np.uint8)
    dark[disc] = 60
    ring = key_disc & ~disc
    assert key.refine(dark, a, sharp=False)[ring].mean() > 0.25  # 0 in the key: moved towards the plate's own edge
    white = np.full((h, w, 3), 230, np.uint8)
    white[disc] = 226  # white on white: no edge to follow
    soft = lambda out: ((out > 0.05) & (out < 0.95)).sum()  # noqa: E731
    assert soft(key.refine(white, a, sharp=False)) > 0.2 * key_disc.sum()  # the filter alone blurs it
    assert soft(key.refine(white, a, sharp=True)) < 0.05 * key_disc.sum()  # the key's edge, not a blur


def test_crisp_edges_round_firm_things_only():
    h, w = 600, 4096  # the filter's radius goes by the long side: 6 px
    shade, twigs, sheer = (np.zeros((h, w), np.float32) for _ in range(3))
    cv2.rectangle(shade, (300, 200), (900, 599), 1.0, -1)
    for x in range(1500, 2300, 40):
        cv2.line(twigs, (x, 599), (x + 30, 150), 1.0, 5)
    sheer[100:, 3000:3600] = 1
    keyed = 1 - cv2.GaussianBlur(shade + twigs + 0.4 * sheer, (0, 0), 1)
    blurred = 1 - cv2.GaussianBlur(shade + twigs + 0.4 * sheer, (0, 0), 4)  # as refine leaves a pale lampshade
    plate, wall = np.full((h, w, 3), 190, np.uint8), np.full((h, w, 3), 220.0, np.float32)
    plate[shade + twigs + sheer == 0] = 220
    out = key.crisp(blurred, keyed, plate, wall)
    side = np.s_[400, 880:920]
    half = lambda a: ((a[side] > 0.1) & (a[side] < 0.9)).sum()  # noqa: E731
    assert half(blurred) >= 9 and half(out) <= 3
    assert abs(int((out[side] < 0.5).sum()) - int((blurred[side] < 0.5).sum())) <= 1  # in the same place
    rim = plate.copy()
    rim[200:600, 898:901] = 60  # a dark rim, where the line runs: paper takes no more light from it than it has
    dark = key.crisp(blurred, keyed, rim, wall)[400, 895:904]
    left = rim[400, 895:904, 0] - dark * 220
    assert left[dark < 0.95].min() > 0
    assert np.abs(out - blurred)[190:560, 1540:2260].max() < 0.02  # twigs as they were
    assert out[300:500, 3100:3500] == pytest.approx(0.6, abs=0.02)  # a sheer curtain still lets the paper through


def test_the_admins_strokes_are_the_last_word():
    """Mockup 383: a white skirting's end, brushed out beside a pale wall and a brown dog, came back tinted."""
    h, w = 900, 4096
    rng = np.random.default_rng(0)
    room = np.full((h, w, 3), (187, 225, 195), np.float32)
    room[450:] = (60, 95, 140)
    end = np.s_[425:470, 1500:1620]
    room[end] = (232, 236, 238)
    plate = np.clip(cv2.GaussianBlur(room, (0, 0), 1) + rng.normal(0, 1.5, (h, w, 1)), 0, 255).astype(np.uint8)
    keyed = np.zeros((h, w), np.float32)
    keyed[:450] = 1
    keyed[end] = 1  # the model had papered it
    brush = np.zeros((h, w), np.int8)
    brush[422:474, 1496:1624] = -1
    keyed[brush < 0] = 0
    snapped = key.refine(plate, keyed)
    _, B = wall_colour(plate, snapped)
    by_colour, _ = edge_unmix(plate, snapped, B)
    inside = np.s_[430:466, 1506:1614]
    assert by_colour[inside].max() > 0.5  # what went wrong
    out = key.crisp(key.obey(by_colour, snapped, brush), keyed, plate, B)
    assert out[inside].max() < 0.02
    assert (out[:400] > 0.98).all()  # the wall itself keeps its paper
    back = key.obey(1 - by_colour, 1 - snapped, -brush)  # and painted in, it stays in
    assert back[inside].min() > 0.98


def test_surface_runs_counts_panels_side_by_side():
    from engine.prep.pipeline import surface_runs

    paper = np.zeros((200, 600), bool)
    for x0 in (20, 220, 420):
        paper[30:170, x0 : x0 + 160] = True
    assert surface_runs(paper) == 3
    paper[30:170, 180:220] = True  # two walls meeting: one run (planes tell them apart)
    assert surface_runs(paper) == 2


def test_corner_shot_without_wallpaper_papers_both_walls():
    from engine.prep.pipeline import _surfaces

    class AI:
        def describe(self, image, prompt, schema):
            return {"paper_on": "the left wall", "surfaces": 1, "walls": 1}

    corner = {"geometry": "corner", "wall_has": ["art"], "target_wall": "the corner walls behind the shelf"}
    s = _surfaces(AI(), None, corner)
    assert s == {"paper_on": "the corner walls behind the shelf", "paper_surfaces": 2, "paper_walls": 2}
    assert _surfaces(AI(), None, {**corner, "wall_has": ["wallpaper"]})["paper_walls"] == 1  # only where paper is
    assert _surfaces(AI(), None, {**corner, "geometry": "frontal"})["paper_walls"] == 1


def test_key_check_rejects_a_changed_room_and_paint_off_the_walls():
    img, objects = room()
    walls = ~objects
    keyed = keyed_version(img, objects)
    a = key.key_alpha(keyed, "green", walls)
    assert key.check(img, keyed, a, walls).ok
    moved = keyed.copy()
    moved[objects] = (230, 230, 230)  # the model repainted the lamp
    moved[np.roll(objects, 40, axis=1) & ~objects] = (40, 50, 60)  # and drew it somewhere else
    assert not key.check(img, moved, key.key_alpha(moved, "green", walls), walls).ok
    floor = np.zeros(objects.shape, bool)
    floor[200:] = True
    assert not key.check(img, keyed, a, ~floor & ~objects).ok  # most of the keyed area isn't on SAM's walls


def test_pick_key_avoids_the_rooms_own_colours():
    green_room = np.full((100, 100, 3), (60, 160, 60), np.uint8)
    assert key.pick_key(green_room) == "magenta"
    pink_room = np.full((100, 100, 3), (200, 80, 200), np.uint8)
    assert key.pick_key(pink_room) == "green"


def test_split_planes_two_walls_side_by_side():
    paper = np.zeros((100, 200), bool)
    paper[10:90, 5:195] = True
    left = np.zeros_like(paper)
    left[:, :80] = True
    right = np.zeros_like(paper)
    right[:, 80:] = True
    groups = split_planes(paper, [Mask(0.9, left), Mask(0.8, right)])
    assert len(groups) == 2 and groups[0].sum() > groups[1].sum()  # largest first
    assert (groups[0] | groups[1]).sum() == paper.sum()


def test_split_planes_merges_walls_that_overlap_across_the_image():
    paper = np.zeros((100, 200), bool)
    paper[10:90, 20:180] = True
    upper = np.zeros_like(paper)
    upper[:50] = True
    lower = np.zeros_like(paper)
    lower[50:] = True
    assert len(split_planes(paper, [Mask(0.9, upper), Mask(0.8, lower)])) == 1


def flat(w, h, ppi, x0_px=0, origin=(0.0, 0.0)):
    return Plane(
        np.float32([[x0_px, 0], [x0_px + w, 0], [x0_px + w, h], [x0_px, h]]),
        w / ppi,
        h / ppi,
        ppi,
        ppi,
        (0.0, 0.0, w / ppi, h / ppi),
        origin,
    )


def test_pattern_carries_on_round_a_corner():
    """Two planes side by side, the second's origin where the first ends: the same as one wall across both."""
    w, h, ppi = 400, 240, 10.0
    one = Template(
        alpha=np.ones((h, w), np.float32),
        B=np.full((h, w, 3), 128, np.float32),
        S=np.ones((h, w, 3), np.float32),
        protect=np.zeros((h, w), bool),
        corners_px=np.float32([[0, 0], [w, 0], [w, h], [0, h]]),
        wall_w_in=w / ppi,
        wall_h_in=h / ppi,
        px_per_in=ppi,
        px_per_in_max=ppi,
        area_in=(0.0, 0.0, w / ppi, h / ppi),
        size=(w, h),
    )
    a, b = flat(150, h, ppi), flat(250, h, ppi, x0_px=150, origin=(15.0, 0.0))
    plane_map = np.zeros((h, w), np.uint8)
    plane_map[:, 150:] = 1
    two = Template(
        **{
            **one.__dict__,
            "corners_px": a.corners_px,
            "wall_w_in": a.wall_w_in,
            "area_in": a.area_in,
            "extra_planes": [b],
            "plane_map": plane_map,
        }
    )
    rng = np.random.default_rng(4)
    design = rng.integers(0, 256, (70, 70, 3), np.uint8)
    for kind in ("pattern", "mural"):
        r1, r2 = (
            render(np.zeros((h, w, 3), np.uint8), one, design, kind),
            render(np.zeros((h, w, 3), np.uint8), two, design, kind),
        )
        diff = np.abs(r1.design_layer.astype(int) - r2.design_layer.astype(int))
        assert diff[:, 2:-2].max() <= 2, kind


def test_edge_leak_counts_old_wall_next_to_the_paper_only():
    from engine.prep.mask import edge_leak

    h, w = 400, 600
    plate = np.full((h, w, 3), (180, 190, 200), np.uint8)  # the old wall ...
    obj = np.zeros((h, w), bool)
    obj[100:300, 380:440] = True
    plate[obj] = (40, 60, 90)  # ... with a dark object in front
    B = np.full((h, w, 3), (180, 190, 200), np.float32)
    sure = ~obj
    clean = (~obj).astype(np.float32)  # papered right up to the object
    assert edge_leak(plate, clean, B, sure) == 0
    strip = clean.copy()
    strip[100:300, 360:380] = 0  # a strip of old wall left beside the object
    assert edge_leak(plate, strip, B, sure) > 0.01
    plain = clean.copy()
    plain[:, 300:] = 0  # the right half left plain on purpose: a whole wall, not a leak
    plain[obj] = 0
    assert edge_leak(plate, plain, B, sure) == 0


def test_ask_plate_skips_a_reply_in_another_shape():
    from engine.prep.pipeline import PLATE_ASKS, ask_plate

    photo = np.zeros((300, 200, 3), np.uint8)  # portrait 2:3

    class AI:
        def __init__(self, shapes):
            self.shapes, self.asked = shapes, []

        def edit_image(self, image, instruction, size="4K", variant=0):
            self.asked.append(variant)
            h, w = self.shapes[variant]
            return np.full((h, w, 3), variant, np.uint8)

    ai = AI({0: (720, 1280), 1: (600, 400)})  # first a reframed 16:9 photo, then the photo's own shape
    plate, nxt = ask_plate(ai, photo, "clean", 0)
    assert ai.asked == [0, 1] and nxt == 2
    assert plate is not None and plate[0, 0, 0] == 1
    assert plate.shape[:2] == (4096, 2731)  # plate size: the photo's shape at 4K

    ai = AI(dict.fromkeys(range(PLATE_ASKS), (720, 1280)))
    assert ask_plate(ai, photo, "clean", 0) == (None, PLATE_ASKS) and len(ai.asked) == PLATE_ASKS


def test_edge_unmix_fixes_a_halo_on_high_contrast_edges_only():
    h = w = 1200  # the band scales with the image: 6 px either side of the paper's edge here
    yy, xx = np.mgrid[:h, :w]
    dist = np.hypot(yy - 600, xx - 600)
    true_wall = np.clip((dist - 300) / 4, 0, 1).astype(np.float32)  # a soft-edged disc, 4 px of fur
    wall, brown = np.float32([200, 225, 235]), np.float32([30, 50, 90])  # BGR: cream wall, brown object
    img = (true_wall[..., None] * wall + (1 - true_wall[..., None]) * brown).astype(np.uint8)
    alpha = np.clip((dist - 306) / 4, 0, 1).astype(np.float32)  # the key's edge too far out: a halo of old wall
    _, B = wall_colour(img, alpha)
    out, changed = edge_unmix(img, alpha, B)
    ring = (dist > 304) & (dist < 308)
    before, after = np.abs(alpha[ring] - true_wall[ring]).mean(), np.abs(out[ring] - true_wall[ring]).mean()
    assert changed > 0 and after < 0.5 * before
    silver = np.float32([185, 205, 215])  # near the wall's colour: the alpha stands
    img2 = (true_wall[..., None] * wall + (1 - true_wall[..., None]) * silver).astype(np.uint8)
    _, B2 = wall_colour(img2, alpha)
    out2, _ = edge_unmix(img2, alpha, B2)
    assert np.abs(out2 - alpha).max() < 0.05
