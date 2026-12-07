"""Per-mockup template: stored as template.npz + meta.json (docs/RENDER_ENGINE.md §2)."""

import json
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

# Bump when preparation changes, so old templates can be re-prepared.
TEMPLATE_VERSION = 1


@dataclass
class Template:
    alpha: np.ndarray  # H×W float32, soft wall mask 0-1
    core: np.ndarray  # H×W uint8, hard wall mask
    B: np.ndarray  # H×W×3 float32, local wall colour, BGR 0-255
    S: np.ndarray  # H×W×3 float32, linear light map (brightest 2% of wall = 1.0)
    corners_px: np.ndarray  # 4×2 float32: TL, TR, BR, BL of the wall plane
    wall_w_in: float
    wall_h_in: float
    px_per_in: float
    ceiling_ft: float
    size: tuple[int, int]  # image width, height
    lines: dict = field(default_factory=dict)  # detected ceiling, floor and skirting lines
    plate_kind: str = "original"
    template_version: int = TEMPLATE_VERSION

    def homography(self) -> np.ndarray:
        """P: wall-plane inches -> image pixels."""
        w, h = self.wall_w_in, self.wall_h_in
        src = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
        return cv2.getPerspectiveTransform(src, self.corners_px)

    def save(self, directory: Path) -> None:
        directory = Path(directory)
        directory.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(
            directory / "template.npz",
            alpha=self.alpha.astype(np.float16),
            core=self.core.astype(np.uint8),
            B=self.B.astype(np.float16),
            S=self.S.astype(np.float16),
        )
        meta = {
            "template_version": self.template_version,
            "size": list(self.size),
            "corners_px": self.corners_px.tolist(),
            "wall_w_in": self.wall_w_in,
            "wall_h_in": self.wall_h_in,
            "px_per_in": self.px_per_in,
            "ceiling_ft": self.ceiling_ft,
            "plate_kind": self.plate_kind,
            "lines": self.lines,
        }
        (directory / "meta.json").write_text(json.dumps(meta, indent=2))

    @classmethod
    def load(cls, directory: Path) -> Template:
        directory = Path(directory)
        meta = json.loads((directory / "meta.json").read_text())
        with np.load(directory / "template.npz") as t:
            return cls(
                alpha=t["alpha"].astype(np.float32),
                core=t["core"],
                B=t["B"].astype(np.float32),
                S=t["S"].astype(np.float32),
                corners_px=np.float32(meta["corners_px"]),
                wall_w_in=meta["wall_w_in"],
                wall_h_in=meta["wall_h_in"],
                px_per_in=meta["px_per_in"],
                ceiling_ft=meta["ceiling_ft"],
                size=tuple(meta["size"]),
                lines=meta["lines"],
                plate_kind=meta["plate_kind"],
                template_version=meta["template_version"],
            )
