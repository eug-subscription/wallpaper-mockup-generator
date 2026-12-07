"""Export crop sizes (HANDOVER §8), checked against the numbers worked out for the demo mockup."""

import pytest

from engine.exports import EXPORTS, enlargement, largest_crop

ETSY, SHOPIFY = EXPORTS


def test_specs():
    assert (ETSY.width, ETSY.height) == (3000, 2250)
    assert (SHOPIFY.width, SHOPIFY.height) == (2048, 2048)


def test_portrait_demo_mockup():
    # 1856 × 2464: Etsy 4:3 keeps 1856 × 1392 (56% of the height) and needs 1.6×; Shopify keeps 75%, 1.1×
    assert largest_crop(1856, 2464, ETSY) == (1856, 1392)
    assert 1392 / 2464 == pytest.approx(0.56, abs=0.01)
    assert enlargement(1856, 2464, ETSY) == pytest.approx(1.6, abs=0.02)
    assert largest_crop(1856, 2464, SHOPIFY) == (1856, 1856)
    assert enlargement(1856, 2464, SHOPIFY) == pytest.approx(1.1, abs=0.01)


def test_wide_image_crops_width():
    assert largest_crop(4000, 2250, ETSY) == (3000, 2250)
    assert enlargement(4000, 2250, ETSY) == 1.0
    assert largest_crop(3000, 2000, SHOPIFY) == (2000, 2000)
