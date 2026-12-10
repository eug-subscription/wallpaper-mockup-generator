"""Views of a template (engine/render/view.py) and the export helpers (engine/exports.py), on a synthetic room:
a view renders the same picture as the full render cropped and resized, a mural's offsets reproduce its placement
in any view, and default crops keep the export's shape with the wallpaper's centroid in the safe zone."""

import io

import cv2
import numpy as np
import pytest
from PIL import Image

from engine import choose as ch
from engine.exports import (
    ETSY_LANDSCAPE,
    ETSY_PORTRAIT,
    SAFE_ZONE,
    SHOPIFY,
    default_crop,
    encode_for,
    encode_jpeg,
    encode_webp,
    export_name,
    fit_box,
)
from engine.render import render
from engine.render.view import WHOLE, load_view, view_size
from engine.template import Template

W, H = 800, 600


@pytest.fixture(scope="module")
def room(tmp_path_factory):
    """A frontal wall from (100, 50) to (700, 550), 8 ft high, with a sofa in front of it."""
    d = tmp_path_factory.mktemp("room")
    plate = np.full((H, W, 3), 90, np.uint8)
    plate[50:550, 100:700] = 200
    alpha = np.zeros((H, W), np.float32)
    alpha[50:550, 100:700] = 1.0
    alpha[400:550, 250:550] = 0.0  # the sofa
    plate[400:550, 250:550] = (60, 80, 120)
    ppi = 500 / 96
    tpl = Template(
        alpha=alpha,
        B=np.full((H, W, 3), 200, np.float32),
        S=np.ones((H, W, 3), np.float32),
        protect=np.zeros((H, W), bool),
        corners_px=np.float32([[100, 50], [700, 50], [700, 550], [100, 550]]),
        wall_w_in=600 / ppi,
        wall_h_in=96.0,
        px_per_in=ppi,
        px_per_in_max=ppi,
        area_in=(0.0, 0.0, 600 / ppi, 96.0),
        size=(W, H),
    )
    tpl.save(d)
    cv2.imwrite(str(d / "plate.png"), plate)
    return d


def design(w: int, h: int) -> np.ndarray:
    """Artwork with a clear subject off centre, so the mural's placement matters."""
    rng = np.random.default_rng(1)
    img = (rng.random((h, w, 3)) * 40 + 150).astype(np.uint8)
    img = cv2.GaussianBlur(img, (0, 0), 3)
    cv2.circle(img, (int(w * 0.3), int(h * 0.4)), min(w, h) // 5, (30, 60, 200), -1)
    return img


def test_whole_view_matches_the_full_render_resized(room):
    plate, tpl = load_view(room)
    assert tpl.size == (W, H) and plate.shape == (H, W, 3)
    full = render(plate, tpl, design(400, 400), "pattern", size_in=(28.0, 28.0)).image
    vplate, vtpl = load_view(room, WHOLE, (W // 2, H // 2))
    half = render(vplate, vtpl, design(400, 400), "pattern", size_in=(28.0, 28.0)).image
    expected = cv2.resize(full, (W // 2, H // 2), interpolation=cv2.INTER_AREA)
    assert np.abs(half.astype(int) - expected.astype(int)).mean() < 3


def test_mural_offsets_reproduce_the_placement_in_any_view(room):
    art = design(300, 900)  # tall: spare artwork top to bottom, placed automatically on the full view
    plate, tpl = load_view(room)
    first = render(plate, tpl, art, "mural")
    off = first.placement["offset_x_in"], first.placement["offset_y_in"]
    box = (0.3, 0.1, 0.4, 0.4)
    size = view_size((W, H), box, 900)  # a close-up enlarged
    vplate, vtpl = load_view(room, box, size)
    again = render(vplate, vtpl, art, "mural", offset_in=off[0], offset_y_in=off[1])
    assert (again.placement["offset_x_in"], again.placement["offset_y_in"]) == off
    x, y = round(box[0] * W), round(box[1] * H)
    crop = first.image[y : y + round(box[3] * H), x : x + round(box[2] * W)]
    expected = cv2.resize(crop, size, interpolation=cv2.INTER_CUBIC)
    assert np.abs(again.image.astype(int) - expected.astype(int)).mean() < 6


@pytest.mark.parametrize("spec", [ETSY_LANDSCAPE, ETSY_PORTRAIT, SHOPIFY])
def test_default_crop_keeps_the_shape_and_the_wall_in_the_safe_zone(room, spec):
    _, tpl = load_view(room)
    x, y, w, h = default_crop(tpl.alpha, spec)
    assert 0 <= x and 0 <= y and x + w <= 1 + 1e-9 and y + h <= 1 + 1e-9
    assert (w * W) / (h * H) == pytest.approx(spec.width / spec.height, rel=0.01)
    assert max(w * W / W, h * H / H) == pytest.approx(1.0, abs=0.01)  # the largest crop of that shape
    ys, xs = np.nonzero(tpl.alpha > 0.5)
    mx, my = xs.mean() / W, ys.mean() / H
    margin = (1 - SAFE_ZONE) / 2
    assert x + margin * w - 0.01 <= mx <= x + w - margin * w + 0.01
    assert y + margin * h - 0.01 <= my <= y + h - margin * h + 0.01


def contains(crop, box) -> bool:
    return (
        crop[0] <= box[0]
        and crop[1] <= box[1]
        and crop[0] + crop[2] >= box[0] + box[2]
        and crop[1] + crop[3] >= box[1] + box[3]
    )


def test_default_crop_keeps_a_pet_whole():
    """Owner, 9 Dec 2026: on a portrait room the square Shopify crop went up to the wallpaper and cut the cat."""
    alpha = np.zeros((800, 600), np.float32)
    alpha[:500] = 1.0  # wallpaper on the top of a portrait photo; the cat asleep on the rug below it
    cat = (0.3, 0.85, 0.25, 0.1)
    assert not contains(default_crop(alpha, SHOPIFY), cat)  # as before: the most wallpaper
    crop = default_crop(alpha, SHOPIFY, keep=[cat])
    assert contains(crop, cat) and crop[2] == pytest.approx(1.0) and crop[3] == pytest.approx(0.75)
    assert crop[1] + crop[3] <= 1.0 + 1e-9 and crop[1] < 0.25  # and as much wallpaper as that allows
    assert default_crop(alpha, SHOPIFY, keep=[(0.1, 0.05, 0.5, 0.9)]) == default_crop(
        alpha, SHOPIFY
    )  # too tall to keep


def test_subject_boxes_from_sam_masks():
    from engine.prep.segment import Mask

    assert ch.subject_prompts(ch.normalise_room({"people": 2, "pets": ["cat", "cat", "dog"]})) == [
        "person",
        "cat",
        "dog",
    ]
    assert ch.subject_prompts(ch.normalise_room({})) == []
    cat = np.zeros((100, 200), bool)
    cat[80:90, 40:90] = True
    weak, speck = cat.copy(), np.zeros((100, 200), bool)
    speck[5, 5] = True
    boxes = ch.subject_boxes({"cat": [Mask(0.9, cat), Mask(0.95, speck)], "dog": [Mask(0.2, weak)]})
    assert boxes == [{"kind": "cat", "box": [0.2, 0.8, 0.25, 0.1]}]


def test_fit_box_stays_inside_a_close_up():
    within = (0.2, 0.1, 0.4, 0.4)
    x, y, w, h = fit_box((0.9, 0.9, 0.1, 0.1), SHOPIFY, W, H, within)  # dragged off the close-up's corner
    assert (w * W) == pytest.approx(h * H, abs=1)
    assert within[0] - 1e-9 <= x and x + w <= within[0] + within[2] + 1e-9
    assert within[1] - 1e-9 <= y and y + h <= within[1] + within[3] + 1e-9


def test_export_names_follow_listing_order():
    assert export_name(1, "living", "wide") == "01-living-room-wide.webp"
    assert export_name(3, "living", "detail", crop="detail") == "03-living-room-detail.webp"
    assert export_name(2, "bedroom", "wide_other", fmt="jpg") == "02-bedroom-wide.jpg"
    assert export_name(10, "kids", "themed") == "10-kids-room-themed.webp"


def test_jpeg_is_srgb_with_no_other_metadata():
    data = encode_jpeg(np.full((20, 30, 3), 128, np.uint8))
    img = Image.open(io.BytesIO(data))
    assert img.format == "JPEG" and img.size == (30, 20)
    assert b"sRGB" in img.info["icc_profile"] or len(img.info["icc_profile"]) > 300
    assert "exif" not in img.info


def test_etsy_files_step_down_to_fit_1_mb():
    rng = np.random.default_rng(0)
    noisy = cv2.GaussianBlur((rng.random((2250, 3000, 3)) * 255).astype(np.uint8), (0, 0), 0.8)
    assert len(encode_jpeg(noisy, 88)) > 2**20  # too big at the default quality
    etsy, shop = encode_for(ETSY_LANDSCAPE, noisy, "jpg"), encode_for(SHOPIFY, noisy[:2048, :2048], "jpg")
    assert len(etsy) < len(encode_jpeg(noisy, 88))  # stepped down (to 80 at most)
    assert len(etsy) >= len(encode_jpeg(noisy, 80)) - 16
    assert len(shop) == len(encode_jpeg(noisy[:2048, :2048], 88))  # Shopify keeps 88


def test_webp_is_srgb_smaller_and_steps_down_for_etsy_too():
    data = encode_webp(np.full((20, 30, 3), 128, np.uint8))
    img = Image.open(io.BytesIO(data))
    assert img.format == "WEBP" and img.size == (30, 20) and img.info.get("icc_profile")
    assert "exif" not in img.info
    rng = np.random.default_rng(0)
    noisy = cv2.GaussianBlur((rng.random((2250, 3000, 3)) * 255).astype(np.uint8), (0, 0), 0.8)
    etsy = encode_for(ETSY_LANDSCAPE, noisy)  # webp by default
    assert Image.open(io.BytesIO(etsy)).format == "WEBP"
    assert len(etsy) <= max(2**20, len(encode_webp(noisy, 60)))  # fits 1 MB, or the lowest step
    assert len(etsy) < len(encode_jpeg(noisy, 80))
