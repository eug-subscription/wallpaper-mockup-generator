"""Wall geometry for a frontal wall: ceiling, floor and skirting lines; wall-plane corners; scale.

Phase 1 adds angled walls (four-corner homography from wall-mask edges); see RENDER_ENGINE §3.4.
"""

import cv2
import numpy as np

from engine.color import lab_of


def detect_lines(img):
    """Ceiling line, floor line and skirting-top line for a frontal wall."""
    H, W = img.shape[:2]
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(np.float32)
    gy = np.abs(np.diff(g, axis=0))
    bands = [(x, x + 80) for x in range(0, W - 80, 80)]

    # ceiling: strongest horizontal edge in the top 30%, per column band
    tops = []
    for x0, x1 in bands:
        prof = gy[: int(H * 0.3), x0:x1].mean(1)
        y = int(np.argmax(prof))
        if prof[y] > 15:
            tops.append(((x0 + x1) / 2, y + 1))
    tx, ty = np.array(tops).T
    # robust line fit: drop bands that hit something else (e.g. the top of a mirror arch)
    keep = np.abs(ty - np.median(ty)) < 10
    k_top, b_top = np.polyfit(tx[keep], ty[keep], 1) if keep.sum() > 2 else (0.0, float(np.median(ty)))

    # floor: lowest extent of wall-coloured paint, in columns where the wall reaches the floor
    lab = lab_of(img.astype(np.float32))
    ref = lab[int(b_top) + 40 : int(b_top) + 200].reshape(-1, 3)
    a0, b0 = np.median(ref[:, 1]), np.median(ref[:, 2])
    wallish = np.hypot(lab[..., 1] - a0, lab[..., 2] - b0) < 6
    wallish = cv2.morphologyEx(wallish.astype(np.uint8), cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    # keep only paint connected to the strip just under the ceiling (drops bedding, rugs etc.)
    n, lbl = cv2.connectedComponents(wallish, connectivity=4)
    seeds = lbl[int(b_top) + 30, :]
    ids = np.bincount(seeds[seeds > 0])
    wallish = lbl == int(np.argmax(ids))
    lowest = []
    for x in range(0, W, 4):
        rows = np.where(wallish[: int(H * 0.95), x])[0]
        if len(rows):
            lowest.append(rows.max())
    lowest = np.array(lowest)
    # floor = lowest row that a decent share of columns agree on (furniture tops are higher)
    hist = np.convolve(np.bincount(lowest, minlength=H), np.ones(7), "same")
    fy = int(np.max(np.where(hist >= 0.04 * len(lowest))[0])) - 2
    clean = [b for b in bands if np.median(lowest[b[0] // 4 : b[1] // 4]) >= fy - 6]

    # skirting top: thin highlight line 30-160 px above the floor
    L = lab[..., 0]
    ridge = np.zeros(130)
    for x0, x1 in clean:
        col = L[:, x0:x1].mean(1)
        for i, y in enumerate(range(fy - 160, fy - 30)):
            ridge[i] += col[y] - 0.5 * (col[y - 4] + col[y + 4])
    sk = int(np.argmax(ridge)) + fy - 160
    return dict(k=float(k_top), b_top=float(b_top), floor=float(fy), skirting=float(sk))


def wall_corners(lines, width):
    """Wall plane: ceiling line -> floor line, image edges left/right (the wall runs past both)."""
    yc0, ycW = lines["b_top"], lines["k"] * width + lines["b_top"]
    yf = lines["floor"]
    return np.float32([[0, yc0], [width, ycW], [width, yf], [0, yf]])


def scale_px_per_in(lines, width, ceiling_in):
    """Pixels per inch at the wall centre, assuming floor-to-ceiling = ceiling_in."""
    yc0, ycW = lines["b_top"], lines["k"] * width + lines["b_top"]
    return (lines["floor"] - (yc0 + ycW) / 2) / ceiling_in
