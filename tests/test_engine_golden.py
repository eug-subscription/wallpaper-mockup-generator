"""Golden test: the demo mockup prepares and renders with SAM 3 masks (stored as a fixture, so it runs offline).

With SAM 3 the mask differs from the Nov 2026 demo, so this compares structure, not pixels (CLAUDE.md): ceiling and
floor lines within ±5 px of the demo (y = 175 and y = 1918), about 18.2 px/in with the 8 ft ceiling, and the
design fidelity check passes.
"""

from pathlib import Path

import cv2
import pytest

from engine import qa
from engine.prep.pipeline import prepare_mockup
from engine.prep.segment import StoredSegmenter
from engine.render import checker_preview, render
from engine.template import Template

ROOT = Path(__file__).resolve().parents[1]
REF = ROOT / "reference"


@pytest.fixture(scope="module")
def demo(tmp_path_factory):
    plate = cv2.imread(str(REF / "demo_mockup.png"))
    prepared = prepare_mockup(plate, StoredSegmenter(ROOT / "tests/fixtures/demo_sam"), ai=None, upscale=False)
    d = tmp_path_factory.mktemp("template")
    prepared.template.save(d)  # round-trip through disk, as production will
    return plate, prepared, Template.load(d)


def test_lines_match_demo(demo):
    _, _, tpl = demo
    tl, tr, br, bl = tpl.corners_px
    assert abs((tl[1] + tr[1]) / 2 - 175) <= 5
    assert abs((bl[1] + br[1]) / 2 - 1918) <= 5


def test_scale_with_8ft_ceiling(demo):
    _, _, tpl = demo
    assert tpl.wall_h_in == 96
    assert tpl.px_per_in == pytest.approx(18.2, abs=0.2)


def test_proposed_ready(demo):
    _, prepared, _ = demo
    assert prepared.state == "ready"
    assert prepared.confidence >= 0.8


def test_mirror_is_protected(demo):
    _, _, tpl = demo
    # the leaning mirror spans roughly x 1390-1730, y 690-1880 in the demo photo
    assert tpl.protect[1200, 1560]
    assert tpl.alpha[1200, 1560] == 0
    assert tpl.alpha[600, 400] == 1  # open wall


@pytest.mark.parametrize("kind", ["mural", "pattern"])
def test_render_passes_qa(demo, kind):
    plate, _, tpl = demo
    design = cv2.imread(str(REF / "demo_design.jpg"))
    r = render(plate, tpl, design, kind)
    result = qa.check(plate, tpl, r, kind)
    assert result["ok"], result
    if kind == "mural":
        assert r.placement["mural_h_in"] == pytest.approx(tpl.area_in[3] - tpl.area_in[1], abs=0.1)
    else:
        assert result["scale_ratio"] == pytest.approx(1.0, abs=0.02)


def test_checker_preview(demo):
    plate, _, tpl = demo
    assert checker_preview(plate, tpl).shape == plate.shape
