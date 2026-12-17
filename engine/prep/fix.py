"""Manual fix inputs from the admin's fixer (RENDER_ENGINE §3.8).

A fix is stored as JSON on the mockup and replayed every time it's prepared, so it survives re-preparation:
- `corners`: the main wall's four corners, ceiling to floor (TL, TR, BR, BL), as shares of the plate's width and
  height. They replace the detected geometry (§3.4).
- `ceiling_in`: the ceiling height, replacing the 8 ft default and the vision model's estimate (§3.5).
- `strokes`: brush strokes, painted in order: `{"mode": "add" | "remove" | "wall", "r": radius as a share of the
  plate's long side, "points": [[x, y], ...] as shares}`. `add` and `remove` change the wall mask before it's refined
  (§3.6), and again after the steps that go by colour, so what's painted is final (key.obey). `wall` ("wall colour
  only") decides the finished mask by colour inside the stroke, after it's refined, so the wall between a fine
  object's parts gets paper and the object doesn't (mask.colour_brush). Where strokes overlap, the later one counts.
- `surfaces`: where the paper goes, in the owner's words, replacing the vision model's answer (§3.1):
  `{"paper_on": "...", "surfaces": n, "walls": n}` (mockups 141, 194, 53). Only the key-colour call is asked again,
  and the clean plate too when it covers several surfaces.
- `accept`: issues the owner has judged fine on the renders, such as a plate check tripped by a reflection that
  rightly changed with the wallpaper (mockup 332). Only issues about how the result looks (ACCEPTABLE).
- `soft_edges`: the paper's edge as the guided filter leaves it, blurred where the photo hardly shows one, instead of
  crisp (key.refine, key.crisp). For a mockup where a crisp line looks wavy. Until 17 Dec 2026 soft was the default and
  `sharp_edges` the fix (mockup 141); a stored `sharp_edges` is now simply the default.

Coordinates are shares, not pixels, so a fix applies at any plate size.
A fix stands for the admin's judgement on what it changed, so it clears the issues of that kind (CLEARS).
"""

from dataclasses import dataclass, field

import cv2
import numpy as np

# The issues each kind of fix resolves: the admin has set that part by hand and checked it on the preview.
CLEARS = {
    "strokes": {"key_failed", "edge_leak", "edge_sliver", "surfaces_missing", "weak_wall_mask"},
    "corners": {
        "geometry_implausible",
        "low_line_support",
        "ceiling_not_visible",
        "floor_not_visible",
        "scale_unknown",
        "scale_uncertain",
    },
    "ceiling_in": {"ceiling_estimated", "scale_uncertain"},
}
# Notes that the wall's size is an estimate. Nobody knows a photo's ceiling height, but anyone can see whether the
# wallpaper looks the right size next to the furniture ("Size looks right", owner, 15 Dec 2026).
SIZE_NOTES = {"ceiling_estimated", "ceiling_not_visible", "floor_not_visible", "low_line_support", "scale_uncertain"}
ACCEPTABLE = {"plate_changed_room", "key_failed", "surfaces_missing", "edge_leak", "edge_sliver"} | SIZE_NOTES
VALUES = {"add": 1, "remove": -1}  # strokes that say paper or no paper
MIN_CEILING_IN, MAX_CEILING_IN = 60.0, 300.0  # 5 ft to 25 ft


@dataclass
class Fix:
    corners: list[list[float]] | None = None
    ceiling_in: float | None = None
    strokes: list[dict] = field(default_factory=list)
    accept: list[str] = field(default_factory=list)
    surfaces: dict | None = None
    soft_edges: bool = False

    @classmethod
    def from_json(cls, data: dict | None) -> Fix | None:
        if not data:
            return None
        fix = cls(
            data.get("corners"),
            data.get("ceiling_in"),
            list(data.get("strokes") or []),
            list(data.get("accept") or []),
            data.get("surfaces"),
            bool(data.get("soft_edges")),
        )
        return fix if fix.kinds() else None

    def to_json(self) -> dict:
        out: dict = {}
        if self.corners:
            out["corners"] = [[round(float(x), 5), round(float(y), 5)] for x, y in self.corners]
        if self.ceiling_in:
            out["ceiling_in"] = round(float(self.ceiling_in), 2)
        if self.strokes:
            out["strokes"] = self.strokes
        if self.accept:
            out["accept"] = sorted(set(self.accept))
        if self.surfaces:
            out["surfaces"] = self.surfaces
        if self.soft_edges:
            out["soft_edges"] = True
        return out

    def kinds(self) -> list[str]:
        kinds = ("corners", "ceiling_in", "strokes", "accept", "surfaces", "soft_edges")
        return [k for k in kinds if getattr(self, k)]

    def cleared(self) -> set[str]:
        return set(self.accept).union(*(CLEARS[k] for k in self.kinds() if k in CLEARS))

    def corners_px(self, size: tuple[int, int]) -> np.ndarray | None:
        """Corners in pixels of an image of size (w, h)."""
        if not self.corners:
            return None
        w, h = size
        return np.float32([[x * w, y * h] for x, y in self.corners])

    def brush(self, size: tuple[int, int]) -> np.ndarray | None:
        """Add and remove strokes rasterised at size (w, h): int8, 1 = add, -1 = remove, 0 = untouched; later strokes
        win, also "wall colour only" ones."""
        if not any(s["mode"] in VALUES for s in self.strokes):
            return None
        return self._raster(self.strokes, size, lambda s: VALUES.get(s["mode"], 0))

    def wall_zone(self, size: tuple[int, int]) -> np.ndarray | None:
        """Where the "wall colour only" strokes went and no later stroke did, at size (w, h): bool."""
        if not any(s["mode"] == "wall" for s in self.strokes):
            return None
        return self._raster(self.strokes, size, lambda s: int(s["mode"] == "wall")) > 0

    @staticmethod
    def _raster(strokes: list[dict], size: tuple[int, int], value_of) -> np.ndarray:
        w, h = size
        out = np.zeros((h, w), np.int8)
        for s in strokes:
            value = value_of(s)
            r = max(1, round(float(s["r"]) * max(w, h)))
            pts = np.round(np.float32(s["points"]) * [w, h]).astype(np.int32)
            if len(pts) == 1:
                cv2.circle(out, tuple(int(v) for v in pts[0]), r, value, -1, cv2.LINE_8)
            else:
                cv2.polylines(out, [pts], False, value, 2 * r, cv2.LINE_8)
                for p in (pts[0], pts[-1]):  # round caps
                    cv2.circle(out, tuple(int(v) for v in p), r, value, -1, cv2.LINE_8)
        return out


def validate(data: dict) -> dict:
    """Check a fix from the API; returns it normalised. Raises ValueError with a readable reason."""
    corners = data.get("corners")
    if corners is not None:
        if len(corners) != 4 or any(len(c) != 2 for c in corners):
            raise ValueError("corners: four [x, y] points (TL, TR, BR, BL)")
        if any(not -0.5 <= float(v) <= 1.5 for c in corners for v in c):
            raise ValueError("corners: shares of the image, within half an image of it")
    ceiling = data.get("ceiling_in")
    if ceiling is not None and not MIN_CEILING_IN <= float(ceiling) <= MAX_CEILING_IN:
        raise ValueError(f"ceiling_in: between {MIN_CEILING_IN:g} and {MAX_CEILING_IN:g} inches")
    for s in data.get("strokes") or []:
        if s.get("mode") not in ("add", "remove", "wall"):
            raise ValueError("strokes: mode is add, remove or wall")
        if not 0 < float(s.get("r", 0)) <= 0.2:
            raise ValueError("strokes: r is a share of the long side, up to 0.2")
        pts = s.get("points") or []
        if not pts or any(len(p) != 2 or not -0.1 <= float(p[0]) <= 1.1 or not -0.1 <= float(p[1]) <= 1.1 for p in pts):
            raise ValueError("strokes: points are [x, y] shares of the image")
    accept = list(data.get("accept") or [])
    if set(accept) - ACCEPTABLE:
        raise ValueError(f"accept: only {', '.join(sorted(ACCEPTABLE))}")
    surfaces = data.get("surfaces")
    if surfaces is not None:
        text = str(surfaces.get("paper_on") or "").strip()
        n, walls = int(surfaces.get("surfaces") or 1), int(surfaces.get("walls") or 1)
        if not 0 < len(text) <= 300 or not 1 <= n <= 8 or not 1 <= walls <= min(n, 3):
            raise ValueError("surfaces: paper_on in words (up to 300 characters), 1-8 surfaces on 1-3 walls")
        surfaces = {"paper_on": text, "surfaces": n, "walls": walls}
    soft = bool(data.get("soft_edges"))
    return Fix(corners, ceiling, list(data.get("strokes") or []), accept, surfaces, soft).to_json()
