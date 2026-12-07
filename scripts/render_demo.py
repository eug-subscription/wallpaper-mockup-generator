"""Render the reference demo as a mural and as a 28 in pattern into scripts/out/.

    uv run python -m scripts.render_demo
"""

import time
from pathlib import Path

import cv2

from engine import prepare, render

ROOT = Path(__file__).resolve().parents[1]
REF = ROOT / "reference"
OUT = ROOT / "scripts" / "out"


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    plate = cv2.imread(str(REF / "demo_mockup.png"))
    design = cv2.imread(str(REF / "demo_design.jpg"))

    t0 = time.perf_counter()
    tpl = prepare(plate)
    t1 = time.perf_counter()
    print(f"prepare: {t1 - t0:.1f} s, {tpl.px_per_in:.2f} px/in, wall {tpl.wall_w_in:.0f} × {tpl.wall_h_in:.0f} in")

    for kind in ("mural", "pattern"):
        t0 = time.perf_counter()
        out, placement = render(plate, tpl, design, kind)
        dt = time.perf_counter() - t0
        path = OUT / f"demo_{kind}.jpg"
        cv2.imwrite(str(path), out, [cv2.IMWRITE_JPEG_QUALITY, 95])
        print(f"{kind}: {dt:.1f} s, {placement} -> {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
