"""Golden test: the demo mockup and design must prepare and render as in the Nov 2026 demo.

Baseline (reference/wall_mockup_demo.py, 2.5 m ceiling): ceiling y = 175.2, floor y = 1918,
mural 3.75 × 2.5 m at offset -0.70 m. With the 8 ft default the same wall gives about 18.2 px/in.
"""

from pathlib import Path

import cv2
import numpy as np
import pytest

from engine import Template, prepare, render

REF = Path(__file__).resolve().parents[1] / "reference"
M_TO_DEMO_IN = 96 / 2.5  # demo metres -> inches, for a 2.5 m wall that is now 96 in


@pytest.fixture(scope="module")
def demo(tmp_path_factory):
    plate = cv2.imread(str(REF / "demo_mockup.png"))
    design = cv2.imread(str(REF / "demo_design.jpg"))
    tpl_dir = tmp_path_factory.mktemp("template")
    prepare(plate).save(tpl_dir)  # round-trip through disk, as production will
    tpl = Template.load(tpl_dir)
    out, placement = render(plate, tpl, design, "mural")
    return tpl, out, placement


def test_lines_match_demo(demo):
    tpl, _, _ = demo
    assert abs(tpl.lines["b_top"] - 175) <= 5
    assert abs(tpl.lines["floor"] - 1918) <= 5
    assert abs((tpl.lines["floor"] - tpl.lines["b_top"]) - 1743) <= 5


def test_scale_with_8ft_ceiling(demo):
    tpl, _, _ = demo
    assert tpl.wall_h_in == 96
    assert tpl.px_per_in == pytest.approx(18.16, abs=0.1)


def test_mural_placement_matches_demo(demo):
    _, _, placement = demo
    assert placement["mural_h_in"] == 96
    assert placement["mural_w_in"] == pytest.approx(3.75 * M_TO_DEMO_IN, abs=0.5)
    assert placement["offset_x_in"] == pytest.approx(-0.70 * M_TO_DEMO_IN, abs=0.5)


def test_render_matches_demo_result(demo):
    _, out, _ = demo
    expected = cv2.imread(str(REF / "demo_result.jpg"))
    assert out.shape == expected.shape
    # the demo saved JPEG quality 95; encode the same way so only real differences remain
    ok, buf = cv2.imencode(".jpg", out, [cv2.IMWRITE_JPEG_QUALITY, 95])
    out_jpg = cv2.imdecode(buf, cv2.IMREAD_COLOR)
    diff = np.abs(out_jpg.astype(np.float32) - expected.astype(np.float32))
    assert diff.mean() < 0.5  # measured 0.27 (the original demo script itself gives 0.25)
    assert np.percentile(diff, 99) <= 4
