"""Key-colour wall matte (RENDER_ENGINE §3.6; owner's choice, 8 Dec 2026).

The image model repaints the surfaces to be papered on the room plate in a flat chroma-key colour and changes
nothing else. The key colour is turned into an alpha, which is then moved onto the plate's own edges with a small
guided filter. Room photos only: the design never goes near this call (CLAUDE.md non-negotiable 1).

The result is used only if it passes two checks: the room outside the keyed area is unchanged (as for plates,
RENDER_ENGINE §3.2), and the keyed area lies on SAM's walls. Otherwise the pipeline retries once, then falls back to
the colour matte and flags the mockup. The model sometimes paints over part of a lamp (an arm, a bracket), so inside
SAM's lamp masks only keyed pixels that look like the wall are kept (overpaint).
"""

from dataclasses import dataclass

import cv2
import numpy as np

from engine.color import lab_of, wall_dist
from engine.imaging import gray
from engine.prep.mask import fill
from engine.prep.plate import Verification, verify

KEYS = {"green": "#00FF00", "magenta": "#FF00FF"}
HUES = {"green": 60, "magenta": 150}  # OpenCV hue (0-180)
SURE = (60, 0.6)  # key colour for certain: keyness (0-255) and keyness as a share of the brightest channel
RAMP = (0.2, 0.8)  # keyness as a share of the local key's: below the first not wall, above the second wall
REACH = 0.03  # a keyed area is kept when it comes this close to SAM's walls or plants (share of the long side)
SPECK = 0.0002  # keyed islands smaller than this share of the image are dropped
OVERPAINT = (6.0, 12.0)  # Lab distance from the wall colour inside a lamp mask: wall below the first, lamp above
OVERPAINT_DARK = 0.7  # darkness counts this much there (a lamp's metal is darker than the wall; shade much less so)
ON_WALLS = 0.97  # at least this share of the keyed area must lie on SAM's walls
MIN_AREA = 0.03  # and the keyed area must be at least this share of the image
GUIDE_R = 0.0015  # guided-filter radius, share of the long side (6 px at 4K)
GUIDE_EPS = 1e-3
FLAT = 0.016  # colour variance (0-1, summed over channels) in the filter's window below which the plate has no edge
CRISP = 0.9  # blur before the edge's half-way line is taken, px
EDGE = 2.6  # px: width of a crisp edge, as a photo's own edges are at 4K
RIM = 0.7  # how dark an object's rim may be under a pixel on the line, share of the darkest pixel beside it
FINE = (
    0.05,
    0.1,
)  # share of the filter's surroundings taken up by fine outline: from the first on, left as it is in part
SOFT_KEY = (6.0, 8.0)  # px: a key whose own edge is wider is of something soft
SOFT_R = 9  # px at 4K: half paper over more than twice this is something see-through, not an edge


def prompt(surfaces: str, key: str, retry: bool = False) -> str:
    text = (
        f"Edit this interior photograph. Paint {surfaces} in a perfectly flat, uniform, pure chroma-key {key} "
        f"({KEYS[key]}), with no shading, texture, shadows, highlights or gradients. Paint every visible part of "
        "those surfaces: around and between objects, in the gaps under and between furniture, between leaves and "
        "inside lamp rings. Do not paint anything in front of the wall or attached to it: furniture, beds, pillows, "
        "lamps, cords, plants, people, pets, toys, curtains, curtain rods, frames, mirrors and their reflections, "
        "windows, doors, sockets, switches, skirting boards, mouldings, trim, panelling, stairs and handrails keep "
        "exactly their current look and outline. Do not paint the ceiling, the floor or any other surface. Keep "
        "everything else exactly as it is, with the same framing."
    )
    if retry:
        text += " Paint only the wall surface itself and leave every other surface untouched."
    return text


def pick_key(plate: np.ndarray) -> str:
    """The key colour least like the room's own saturated colours."""
    hsv = cv2.cvtColor(cv2.resize(plate, (512, 512), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2HSV)
    h, sat = hsv[..., 0].astype(int), hsv[..., 1] > 80
    near = {k: float(((np.abs(h - hue) < 15) & sat).mean()) for k, hue in HUES.items()}
    return min(near, key=near.get)


def keyness(img: np.ndarray, key: str) -> np.ndarray:
    b, g, r = (img[..., i].astype(np.float32) for i in range(3))
    return g - np.maximum(r, b) if key == "green" else np.minimum(r, b) - g


def unpainted(keyed: np.ndarray, key: str) -> np.ndarray:
    """The room away from the key colour (bool): what the reply should show just as the plate does."""
    r = max(1, round(0.005 * max(keyed.shape[:2])))
    painted = (keyness(keyed, key) > SURE[0] / 2).astype(np.uint8)
    return cv2.dilate(painted, np.ones((2 * r + 1,) * 2, np.uint8)) == 0


def key_alpha(
    keyed: np.ndarray,
    key: str,
    walls: np.ndarray,
    plants: np.ndarray | None = None,
    others: np.ndarray | None = None,
) -> np.ndarray:
    """Soft alpha from the keyed image (plate size), anchored to SAM's walls (plate size, bool).

    A keyed area is kept whole when it comes within REACH of SAM's walls or `plants` (SAM's plant masks: the model
    paints the wall between the leaves, deep inside SAM's plant blob; and a panel SAM missed beside one it found),
    and dropped otherwise, as are islands too small to be wall (a stray dot on the ceiling). Beyond that reach, no
    key on `others` (SAM's ceiling and floor).
    """
    H, W = walls.shape
    long = max(H, W)
    k = keyness(keyed, key)
    # the model's flat colour drifts across the image (duller in places), so keyness is judged against the local key
    sure = (k > SURE[0]) & (k > SURE[1] * keyed.max(axis=2))
    ref = fill(np.repeat(k[..., None], 3, axis=2), sure, [long / 64, long / 16, long / 4])[..., 0]
    lo, hi = RAMP
    a = np.clip((k / np.maximum(ref, 40.0) - lo) / (hi - lo), 0, 1)
    r = max(1, round(REACH * long))
    anchor = walls if plants is None else walls | plants
    near = cv2.dilate(anchor.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1,) * 2))
    near = near.astype(bool)
    if others is not None:
        a[others & ~near] = 0
    n, lab, stats, _ = cv2.connectedComponentsWithStats((a > 0.5).astype(np.uint8), connectivity=8)
    keep = np.zeros(n, bool)
    keep[np.unique(lab[near])] = True
    big = stats[:, cv2.CC_STAT_AREA] >= SPECK * H * W
    if plants is not None:  # the gaps between leaves are small
        big[np.unique(lab[plants])] = True
    keep &= big
    keep[0] = True  # the background: its soft pixels are handled below
    five = np.ones((5, 5), np.uint8)
    if not keep.all():  # with their soft fringe
        a[cv2.dilate((~keep)[lab].astype(np.uint8), five).astype(bool)] = 0
    # soft pixels beyond the reach only as the fringe of a kept area
    kept = cv2.dilate(((lab > 0) & keep[lab]).astype(np.uint8), five).astype(bool)
    a[~near & ~kept] = 0
    return a.astype(np.float32)


def overpaint(plate: np.ndarray, a: np.ndarray, lamps: np.ndarray) -> tuple[np.ndarray, float]:
    """The key without paint on lamps: inside `lamps` (SAM's lamp masks, plate size, bool), keyed pixels are kept
    only as far as they look like the wall, judged against the wall colour carried in from the keyed area around.
    Returns (alpha, share of the image removed)."""
    if not lamps.any():
        return a, 0.0
    H, W = a.shape
    long = max(H, W)
    m = round(long / 16)  # work in the lamps' bounding box, with room for the wall colour around them
    ys, xs = np.nonzero(lamps)
    y0, y1, x0, x1 = max(0, ys.min() - m), min(H, ys.max() + m + 1), max(0, xs.min() - m), min(W, xs.max() + m + 1)
    box = (slice(y0, y1), slice(x0, x1))
    inside = lamps[box]
    lab = lab_of(plate[box].astype(np.float32))
    wall = fill(lab, (a[box] > 0.98) & ~inside, [long / 512, long / 128, long / 32])
    lo, hi = OVERPAINT
    w = np.clip((hi - wall_dist(lab[inside], wall[inside], OVERPAINT_DARK)) / (hi - lo), 0, 1)
    out = a.copy()
    sub = out[box]
    removed = float((sub[inside] * (1 - w)).sum() / a.size)
    sub[inside] *= w
    return out, removed


def _guided(img: np.ndarray, p: np.ndarray, r: int, eps: float) -> np.ndarray:
    """Colour guided filter (He et al.): p's edges moved onto img's."""
    box = lambda x: cv2.boxFilter(x, -1, (2 * r + 1, 2 * r + 1))  # noqa: E731
    mI, mp = box(img), box(p)
    cov = np.empty(img.shape[:2] + (3, 3), np.float32)
    for i in range(3):
        for j in range(i, 3):
            cov[..., i, j] = cov[..., j, i] = box(img[..., i] * img[..., j]) - mI[..., i] * mI[..., j]
    cIp = np.stack([box(img[..., i] * p) - mI[..., i] * mp for i in range(3)], -1)
    a = np.linalg.solve(cov + eps * np.eye(3, dtype=np.float32), cIp[..., None])[..., 0]
    b = mp - (a * mI).sum(-1)
    return (box(a) * img).sum(-1) + box(b)


def refine(plate: np.ndarray, a: np.ndarray, sharp: bool = True, tile: int = 512) -> np.ndarray:
    """Guided filter of the alpha by the plate, only along its edge, so it sits on the plate's own edges. Where the
    plate has no edge to follow (white flowers and a white curtain on a white wall: mockup 141), the filter only blurs
    the key's edge; with `sharp` the key's own edge is kept there, in proportion as the plate is flat (below FLAT). On
    by default since 17 Dec 2026 (owner); the admin can turn it off for a mockup (Fix.soft_edges)."""
    H, W = a.shape
    r = max(2, round(GUIDE_R * max(H, W)))
    box = lambda x: cv2.boxFilter(x, -1, (2 * r + 1, 2 * r + 1))  # noqa: E731
    edge = cv2.morphologyEx((a > 0.5).astype(np.uint8), cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8))
    band = cv2.dilate(((a > 0.02) & (a < 0.98) | edge.astype(bool)).astype(np.uint8), np.ones((2 * r + 1,) * 2))
    band = band.astype(bool)
    out = a.copy()
    guide = plate.astype(np.float32) / 255
    m = 4 * r
    for y in range(0, H, tile):
        for x in range(0, W, tile):
            ys, xs = slice(y, min(H, y + tile)), slice(x, min(W, x + tile))
            if not band[ys, xs].any():
                continue
            y0, x0 = max(0, y - m), max(0, x - m)
            y1, x1 = min(H, y + tile + m), min(W, x + tile + m)
            g, p = guide[y0:y1, x0:x1], a[y0:y1, x0:x1]
            q = _guided(g, p, r, GUIDE_EPS)
            if sharp:
                w = np.clip(sum(box(g[..., i] ** 2) - box(g[..., i]) ** 2 for i in range(3)) / FLAT, 0, 1)
                q = p + w * (q - p)
            q = np.clip(q[y - y0 : y - y0 + (ys.stop - y), x - x0 : x - x0 + (xs.stop - x)], 0, 1)
            out[ys, xs] = np.where(band[ys, xs], q, a[ys, xs])
    return out


def crisp(a: np.ndarray, keyed: np.ndarray, plate: np.ndarray, B: np.ndarray) -> np.ndarray:
    """The finished alpha with its edge drawn crisp round firm objects. Refine finds the edge well but leaves it 8 to 13
    px wide wherever the object isn't much darker than the wall, such as a beige lampshade with a thin dark rim (Sofa in
    Livingroom Coastal). So the half-way line is taken, with a photo's own softness. The alpha stands as it is round
    fine things (fur, twigs, cords, the gaps between leaves), and where it's half paper over more than an edge's width
    or the key itself (`keyed`: key_alpha) is soft (sheer curtains, glass). `B`: the wall's colour everywhere."""
    r = max(2, round(GUIDE_R * max(a.shape)))
    box = lambda x: cv2.boxFilter(x.astype(np.float32), -1, (4 * r + 1,) * 2)  # noqa: E731
    disk = lambda n: cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * n + 1,) * 2)  # noqa: E731
    fine = np.zeros(a.shape, np.float32)
    for x in (a, keyed):  # how much of the outline a brush of radius r couldn't follow: a corner's tip is about 1%
        b = (x > 0.5).astype(np.uint8)
        lost = (cv2.morphologyEx(b, cv2.MORPH_OPEN, disk(r)) != b) | (
            cv2.morphologyEx(b, cv2.MORPH_CLOSE, disk(r)) != b
        )
        fine = np.maximum(fine, box(lost))
    half = ((a > 0.1) & (a < 0.9)).astype(np.uint8)
    wide = cv2.morphologyEx(half, cv2.MORPH_OPEN, disk(SOFT_R * r // 6))
    line = box(cv2.morphologyEx((keyed > 0.5).astype(np.uint8), cv2.MORPH_GRADIENT, np.ones((2, 2), np.uint8)))
    width = box((keyed > 0.1) & (keyed < 0.9)) / np.maximum(line, 1e-4)
    ramp = lambda x, lo, hi: np.clip((x - lo) / (hi - lo), 0, 1)  # noqa: E731
    keep = np.maximum(np.maximum(ramp(fine, *FINE), ramp(width, *SOFT_KEY)), np.minimum(box(wide) * 4, 1))
    keep = cv2.GaussianBlur(cv2.dilate(keep, np.ones((2 * r + 1,) * 2, np.uint8)), (0, 0), r / 2)
    # distance to the half-way line in px, from the slope there, so the edge falls between pixels and has no steps
    x = cv2.GaussianBlur(a, (0, 0), CRISP)
    slope = np.hypot(cv2.Sobel(x, cv2.CV_32F, 1, 0), cv2.Sobel(x, cv2.CV_32F, 0, 1)) / 8
    edge = np.clip(0.5 + (x - 0.5) / np.maximum(slope, 1e-4) / EDGE, 0, 1)
    # on the line, a pixel can't hold more wall than leaves the object there a little darker than the darkest beside it:
    # taking more wall light from a dark rim than it has would leave a black dash
    on = (edge > 0) & (edge < 1) & (keep < 1)
    g, wall = gray(plate).astype(np.float32), gray(B.astype(np.uint8)).astype(np.float32)
    dark = RIM * cv2.erode(g, np.ones((5, 5), np.uint8))
    most = np.clip((g - dark) / np.maximum(wall - dark, 1), 0, 1)
    edge[on] = np.minimum(edge, most)[on]
    return keep * a + (1 - keep) * edge


def obey(a: np.ndarray, snapped: np.ndarray, brush: np.ndarray) -> np.ndarray:
    """The alpha with the admin's strokes (`brush`: Fix.brush) as the last word. Refine moves a stroke's rim onto the
    plate's own edges, as it should, but the steps after it go by colour, and put paper back on a white skirting brushed
    out beside a pale wall (mockup 383). So under the strokes the alpha is `snapped`, as refine left it, and further in
    than refine's radius it's exactly what was painted."""
    r = max(2, round(GUIDE_R * max(a.shape)))
    out = np.where(brush != 0, snapped, a)
    disk = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1,) * 2)
    for value in (1, -1):
        out[cv2.erode((brush == value).astype(np.uint8), disk) > 0] = max(value, 0)
    return out


@dataclass
class KeyCheck:
    ok: bool
    room: Verification
    on_walls: float  # share of the keyed area on SAM's walls
    area: float  # keyed share of the image


def check(plate: np.ndarray, keyed: np.ndarray, a: np.ndarray, walls: np.ndarray) -> KeyCheck:
    """The room outside the keyed area unchanged, and the keyed area on SAM's walls."""
    H, W = a.shape
    g = max(3, round(0.005 * max(H, W)))
    keep = ~cv2.dilate((a > 0.02).astype(np.uint8), np.ones((2 * g + 1,) * 2)).astype(bool)
    v = verify(plate, keyed, keep)
    on = a > 0.5
    r = max(1, round(0.01 * max(H, W)))
    near = cv2.dilate(walls.astype(np.uint8), np.ones((2 * r + 1,) * 2)).astype(bool)
    on_walls = float((on & near).sum() / max(1, on.sum()))
    area = float(on.mean())
    return KeyCheck(v.ok and on_walls >= ON_WALLS and area >= MIN_AREA, v, round(on_walls, 3), round(area, 3))
