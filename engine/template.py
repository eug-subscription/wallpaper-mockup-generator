"""Per-mockup template: stored as template.npz + meta.json (docs/RENDER_ENGINE.md §2).

At 4K, B and S are stored at half resolution (they're smooth) and alpha as 8 bits, which keeps a template to a few
megabytes on disk. They're restored to full size on load.

A template has one wall plane (the main wall, the top-level fields) and, when the wallpaper covers several walls,
extra planes. Each plane has its own homography and scale, and an origin on the "unfolded" wall: the walls laid side
by side as one strip, so a pattern carries on round a corner and a mural spans both walls (RENDER_ENGINE §4).
`plane_map` says which plane each pixel belongs to (0 = the main wall, i = extra_planes[i - 1]).
"""

import json
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

# Bump when preparation changes, so old templates can be re-prepared.
TEMPLATE_VERSION = 4


@dataclass
class Plane:
    corners_px: np.ndarray  # 4×2 float32: TL, TR, BR, BL of the wall plane
    wall_w_in: float
    wall_h_in: float
    px_per_in: float  # at the wall's centre
    px_per_in_max: float  # at its nearest point
    area_in: tuple[float, float, float, float]  # wallpaper area on the plane: x0, y0, x1, y1 (inches)
    origin_in: tuple[float, float] = (0.0, 0.0)  # where the plane's (0, 0) lies on the unfolded wall

    def homography(self) -> np.ndarray:
        """P: wall-plane inches -> image pixels."""
        w, h = self.wall_w_in, self.wall_h_in
        src = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
        return cv2.getPerspectiveTransform(src, np.float32(self.corners_px))

    def to_dict(self) -> dict:
        return {
            "corners_px": np.asarray(self.corners_px).tolist(),
            "wall_w_in": self.wall_w_in,
            "wall_h_in": self.wall_h_in,
            "px_per_in": self.px_per_in,
            "px_per_in_max": self.px_per_in_max,
            "area_in": list(self.area_in),
            "origin_in": list(self.origin_in),
        }

    @classmethod
    def from_dict(cls, d: dict) -> Plane:
        return cls(
            corners_px=np.float32(d["corners_px"]),
            wall_w_in=d["wall_w_in"],
            wall_h_in=d["wall_h_in"],
            px_per_in=d["px_per_in"],
            px_per_in_max=d["px_per_in_max"],
            area_in=tuple(d["area_in"]),
            origin_in=tuple(d.get("origin_in", (0.0, 0.0))),
        )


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
    origin_in: tuple[float, float] = (0.0, 0.0)  # the main wall's origin on the unfolded wall
    extra_planes: list[Plane] = field(default_factory=list)
    plane_map: np.ndarray | None = None  # H×W uint8; None with one plane

    def homography(self) -> np.ndarray:
        """P: wall-plane inches -> image pixels (main wall)."""
        return self.main_plane().homography()

    def main_plane(self) -> Plane:
        return Plane(
            self.corners_px,
            self.wall_w_in,
            self.wall_h_in,
            self.px_per_in,
            self.px_per_in_max,
            self.area_in,
            self.origin_in,
        )

    def planes(self) -> list[Plane]:
        return [self.main_plane(), *self.extra_planes]

    def plane_masks(self) -> list[np.ndarray | None]:
        """Per plane, the pixels it covers (None: all of them, with one plane)."""
        if not self.extra_planes or self.plane_map is None:
            return [None]
        return [self.plane_map == i for i in range(1 + len(self.extra_planes))]

    def strip_area(self) -> tuple[float, float, float, float]:
        """The wallpaper area on the unfolded wall: the union of every plane's area, moved to its origin."""
        boxes = [
            (a[0] + o[0], a[1] + o[1], a[2] + o[0], a[3] + o[1])
            for a, o in ((p.area_in, p.origin_in) for p in self.planes())
        ]
        return min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)

    def save(self, directory: Path) -> None:
        directory = Path(directory)
        directory.mkdir(parents=True, exist_ok=True)
        half = (max(1, self.size[0] // 2), max(1, self.size[1] // 2))
        arrays = dict(
            alpha=np.round(self.alpha * 255).astype(np.uint8),
            protect=self.protect.astype(np.uint8),
            B=cv2.resize(self.B, half, interpolation=cv2.INTER_AREA).astype(np.float16),
            S=cv2.resize(self.S, half, interpolation=cv2.INTER_AREA).astype(np.float16),
        )
        if self.plane_map is not None and self.extra_planes:
            arrays["plane_map"] = self.plane_map.astype(np.uint8)
        np.savez_compressed(directory / "template.npz", **arrays)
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
            "origin_in": list(self.origin_in),
            "extra_planes": [p.to_dict() for p in self.extra_planes],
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
                origin_in=tuple(meta.get("origin_in", (0.0, 0.0))),
                extra_planes=[Plane.from_dict(p) for p in meta.get("extra_planes", [])],
                plane_map=t["plane_map"] if "plane_map" in t.files else None,
            )
