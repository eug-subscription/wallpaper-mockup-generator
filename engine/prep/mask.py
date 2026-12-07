"""Classical wall mask from the Nov 2026 demo (colour + edges, one frontal wall).

Phase 1 replaces the core-mask step with SAM 3 and keeps the soft-alpha refinement;
see RENDER_ENGINE §3.3 and §3.6.
"""

import cv2
import numpy as np

from engine.color import lab_of, masked_blur, wall_dist


def wall_mask(img, lines):
    """Soft wall mask (alpha), hard core mask and local wall colour B (BGR float)."""
    H, W = img.shape[:2]
    f = img.astype(np.float32)
    lab = lab_of(f)
    yy, xx = np.mgrid[0:H, 0:W]
    top = lines["k"] * xx + lines["b_top"]
    band = (yy >= top + 1) & (yy <= lines["skirting"] - 1)

    # wall = smooth paint bounded by object outlines (soft shadows have no hard edges, objects do)
    sm = cv2.GaussianBlur(lab, (0, 0), 3.0)
    gm = np.zeros((H, W), np.float32)
    for c, w in ((0, 1.0), (1, 2.0), (2, 2.0)):  # chroma edges weighted up
        gx = cv2.Sobel(sm[..., c], cv2.CV_32F, 1, 0, ksize=3)
        gy = cv2.Sobel(sm[..., c], cv2.CV_32F, 0, 1, ksize=3)
        gm += w * np.hypot(gx, gy)
    ref = band & (gm < np.percentile(gm[band], 40))
    a0, b0 = np.median(lab[..., 1][ref]), np.median(lab[..., 2][ref])
    chroma_d = np.hypot(lab[..., 1] - a0, lab[..., 2] - b0)
    cand = (band & (gm < 11.0) & (chroma_d < 14)).astype(np.uint8)
    n, lbl, stats, _ = cv2.connectedComponentsWithStats(cand, 4)
    row = lbl[int(lines["b_top"]) + 20]
    main_id = int(np.bincount(row[row > 0]).argmax())
    core = (lbl == main_id).astype(np.uint8)

    # hairline gaps (soft shadow edges): close them, but only where colour still matches the wall
    B0 = masked_blur(lab, core, 4.0)
    closed = cv2.morphologyEx(core, cv2.MORPH_CLOSE, np.ones((11, 11), np.uint8))
    ok = wall_dist(lab, B0) < 8
    core = (core | (closed & ok.astype(np.uint8))) & band.astype(np.uint8)

    # tiny gaps hugging object edges (between leaves): wall-coloured, close to the wall, small
    B_ext = masked_blur(lab, core, 15.0)
    dE = np.linalg.norm(lab - B_ext, axis=2)
    dist = cv2.distanceTransform((1 - core).astype(np.uint8), cv2.DIST_L2, 5)
    dL = lab[..., 0] - B_ext[..., 0]
    pocket = (band & (core == 0) & (dE < 8) & (dL > -20) & (dL < 4) & (dist < 100)).astype(np.uint8)

    # protect big wall-coloured areas that are NOT the wall: mirror reflections, framed prints
    wall_far = masked_blur(lab, core, 60.0)
    look_alike = (band & (core == 0) & (wall_dist(lab, wall_far) < 10)).astype(np.uint8)
    n3, lbl3, st3, _ = cv2.connectedComponentsWithStats(look_alike, 8)
    big_ids = 1 + np.where(st3[1:, cv2.CC_STAT_AREA] > 0.01 * H * W)[0]
    big = np.isin(lbl3, big_ids)
    zone = cv2.morphologyEx(big.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((41, 41), np.uint8))
    cnts, _ = cv2.findContours(zone, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    cv2.drawContours(zone, cnts, -1, 1, thickness=-1)
    for i in big_ids:  # whole outline + margin
        x, y, w, h = st3[i, :4]
        zone[max(0, y - 60) : y + h + 60, max(0, x - 8) : x + w + 8] = 1
    zone = cv2.dilate(zone, np.ones((15, 15), np.uint8)).astype(bool)
    pocket[zone] = 0

    n2, lbl2, st2, _ = cv2.connectedComponentsWithStats(pocket, 8)
    keep = 1 + np.where((st2[1:, cv2.CC_STAT_AREA] > 20) & (st2[1:, cv2.CC_STAT_AREA] < 6000))[0]
    core |= np.isin(lbl2, keep).astype(np.uint8)

    # grow into shadowed edges (contact shadows above the headboard, under shelves)
    # (step-by-step, so thin frames block it)
    Bg = masked_blur(lab, core, 6.0)
    allowed = (band & ~zone & (wall_dist(lab, Bg) < 5)).astype(np.uint8)
    for _ in range(8):
        core = core | (cv2.dilate(core, np.ones((3, 3), np.uint8)) & allowed)

    # local wall colour (what the wall would look like at each pixel) and soft alpha
    B = masked_blur(f, core, 3.0)
    dE = wall_dist(lab, lab_of(B))
    alpha = np.clip((12.0 - dE) / (12.0 - 4.0), 0, 1)
    near = cv2.dilate(core, np.ones((7, 7), np.uint8)).astype(bool) & band & ~zone
    alpha = np.where(near, alpha, 0).astype(np.float32)
    alpha = np.maximum(alpha, cv2.erode(core, np.ones((3, 3), np.uint8)).astype(np.float32))
    return alpha, core, B
