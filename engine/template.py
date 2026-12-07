"""Per-mockup template: stored as template.npz + meta.json (docs/RENDER_ENGINE.md §2).

At 4K, B and S are stored at half resolution (they're smooth) and alpha as 8 bits, which keeps a template to a few
megabytes on disk. They're restored to full size on load.
"""

import json
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

# Bump when preparation changes, so old templates can be re-prepared.
TEMPLATE_VERSION = 2


@dataclass
class Template:
    alpha: np.ndarray  # H×W float32, soft wall mask 0-1
    B: np.ndarray  # H×W×3 float32, local wall colour, BGR 0-255
    S: np.ndarray  # H×W×3 float32, linear light map (brightest 2% of wall = 1.0)
    protect: np.ndarray  # H×W bool: mirrors, windows, doors, frames, curtains
    corners_px: np.ndarray  # 4×2 float32: TL, TR, BR, BL of the wall plane
    wall_w_in: float
    wall_h_in: float
    px_per_in: float  # at the wall's centre
    px_per_in_max: float  # at its nearest point
    area_in: tuple[float, float, float, float]  # wallpaper area on the wall plane: x0, y0, x1, y1 (inches)
    size: tuple[int, int]  # plate width, height
    plate_kind: str = "original"
    state: str = "new"
    confidence: float = 0.0
    issues: list[str] = field(default_factory=list)
    descriptor: dict = field(default_factory=dict)
    metrics: dict = field(default_factory=dict)
    template_version: int = TEMPLATE_VERSION

    def homography(self) -> np.ndarray:
        """P: wall-plane inches -> image pixels."""
        w, h = self.wall_w_in, self.wall_h_in
        src = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
        return cv2.getPerspectiveTransform(src, self.corners_px)

    def save(self, directory: Path) -> None:
        directory = Path(directory)
        directory.mkdir(parents=True, exist_ok=True)
        half = (max(1, self.size[0] // 2), max(1, self.size[1] // 2))
        np.savez_compressed(
            directory / "template.npz",
            alpha=np.round(self.alpha * 255).astype(np.uint8),
            protect=self.protect.astype(np.uint8),
            B=cv2.resize(self.B, half, interpolation=cv2.INTER_AREA).astype(np.float16),
            S=cv2.resize(self.S, half, interpolation=cv2.INTER_AREA).astype(np.float16),
        )
        meta = {
            "template_version": self.template_version,
            "size": list(self.size),
            "corners_px": np.asarray(self.corners_px).tolist(),
            "wall_w_in": self.wall_w_in,
            "wall_h_in": self.wall_h_in,
            "px_per_in": self.px_per_in,
            "px_per_in_max": self.px_per_in_max,
            "area_in": list(self.area_in),
            "plate_kind": self.plate_kind,
            "state": self.state,
            "confidence": self.confidence,
            "issues": self.issues,
            "descriptor": self.descriptor,
            "metrics": self.metrics,
        }
        (directory / "meta.json").write_text(json.dumps(meta, indent=2))

    @classmethod
    def load(cls, directory: Path) -> Template:
        directory = Path(directory)
        meta = json.loads((directory / "meta.json").read_text())
        size = tuple(meta["size"])
        with np.load(directory / "template.npz") as t:
            return cls(
                alpha=t["alpha"].astype(np.float32) / 255.0,
                B=cv2.resize(t["B"].astype(np.float32), size, interpolation=cv2.INTER_LINEAR),
                S=cv2.resize(t["S"].astype(np.float32), size, interpolation=cv2.INTER_LINEAR),
                protect=t["protect"].astype(bool),
                corners_px=np.float32(meta["corners_px"]),
                wall_w_in=meta["wall_w_in"],
                wall_h_in=meta["wall_h_in"],
                px_per_in=meta["px_per_in"],
                px_per_in_max=meta["px_per_in_max"],
                area_in=tuple(meta["area_in"]),
                size=size,
                plate_kind=meta["plate_kind"],
                state=meta["state"],
                confidence=meta["confidence"],
                issues=meta["issues"],
                descriptor=meta["descriptor"],
                metrics=meta["metrics"],
                template_version=meta["template_version"],
            )
