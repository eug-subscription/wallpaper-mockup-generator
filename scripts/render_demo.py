"""Prepare the reference demo (stored SAM 3 masks, no AI calls) and render it as a mural, a 28 in pattern and the
checkerboard preview into scripts/out/.

    make demo
"""

import time
from pathlib import Path

import cv2

from engine import qa
from engine.prep.pipeline import prepare_mockup
from engine.prep.segment import StoredSegmenter
from engine.render import checker_preview, render

ROOT = Path(__file__).resolve().parents[1]
REF = ROOT / "reference"
OUT = ROOT / "scripts" / "out"


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    plate = cv2.imread(str(REF / "demo_mockup.png"))
    design = cv2.imread(str(REF / "demo_design.jpg"))

    t0 = time.perf_counter()
    p = prepare_mockup(plate, StoredSegmenter(ROOT / "tests/fixtures/demo_sam"), ai=None, upscale=False)
    tpl = p.template
    print(
        f"prepare: {time.perf_counter() - t0:.1f} s, {p.state} ({p.confidence}), {tpl.px_per_in:.2f} px/in, "
        f"wall {tpl.wall_w_in:.0f} × {tpl.wall_h_in:.0f} in"
    )
    cv2.imwrite(str(OUT / "demo_checker.jpg"), checker_preview(plate, tpl), [cv2.IMWRITE_JPEG_QUALITY, 92])

    for kind in ("mural", "pattern"):
        t0 = time.perf_counter()
        r = render(plate, tpl, design, kind)
        dt = time.perf_counter() - t0
        path = OUT / f"demo_{kind}.jpg"
        cv2.imwrite(str(path), r.image, [cv2.IMWRITE_JPEG_QUALITY, 92])
        print(f"{kind}: {dt:.1f} s, {r.placement}, QA {qa.check(plate, tpl, r, kind)} -> {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
