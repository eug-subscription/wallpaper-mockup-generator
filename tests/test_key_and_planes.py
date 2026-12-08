"""Key-colour matte and multi-wall planes (RENDER_ENGINE §3.6, §4)."""

import numpy as np

from engine.prep import key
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


def test_key_alpha_drops_specks_and_keeps_away_from_other_surfaces():
    img, objects = room()
    keyed = keyed_version(img, objects, "magenta")
    keyed[5:8, 300:303] = (255, 0, 255)  # a stray dot ...
    walls = np.zeros(objects.shape, bool)
    walls[20:, :290] = True  # ... far from SAM's walls, and the walls stop short of the top
    a = key.key_alpha(keyed, "magenta", walls)
    assert a[6, 301] == 0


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
