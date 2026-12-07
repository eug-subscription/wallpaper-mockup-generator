"""Export crop sizes and Etsy shape choice (HANDOVER §8)."""

import pytest

from engine.exports import (
    ETSY_LANDSCAPE,
    ETSY_PORTRAIT,
    ETSY_SQUARE,
    SHOPIFY,
    enlargement,
    etsy_spec,
    largest_crop,
    specs_for,
)


def test_specs():
    assert (ETSY_LANDSCAPE.width, ETSY_LANDSCAPE.height) == (3000, 2250)
    assert (ETSY_PORTRAIT.width, ETSY_PORTRAIT.height) == (2250, 3000)
    assert (ETSY_SQUARE.width, ETSY_SQUARE.height) == (2250, 2250)
    assert (SHOPIFY.width, SHOPIFY.height) == (2048, 2048)


@pytest.mark.parametrize(
    ("w", "h", "slot", "expected"),
    [
        (2048, 1536, None, ETSY_LANDSCAPE),
        (1536, 2048, None, ETSY_PORTRAIT),
        (2048, 2048, None, ETSY_SQUARE),
        (2048, 1900, None, ETSY_SQUARE),
        (1536, 2048, 1, ETSY_LANDSCAPE),  # the first photo is always landscape
    ],
)
def test_etsy_shape_follows_mockup(w, h, slot, expected):
    assert etsy_spec(w, h, slot) == expected
    assert specs_for(w, h, slot)[1] == SHOPIFY


def test_portrait_demo_mockup():
    # 1856 × 2464: a 3:4 crop keeps 1848 × 2464 (almost all of it); a square Shopify crop keeps 75%
    assert largest_crop(1856, 2464, ETSY_PORTRAIT) == (1848, 2464)
    assert enlargement(1856, 2464, ETSY_PORTRAIT) == pytest.approx(2250 / 1848, abs=0.01)
    assert largest_crop(1856, 2464, SHOPIFY) == (1856, 1856)
    assert enlargement(1856, 2464, SHOPIFY) == pytest.approx(1.1, abs=0.01)


def test_wide_image_crops_width():
    assert largest_crop(4000, 2250, ETSY_LANDSCAPE) == (3000, 2250)
    assert enlargement(4000, 2250, ETSY_LANDSCAPE) == 1.0
    assert largest_crop(3000, 2000, SHOPIFY) == (2000, 2000)
