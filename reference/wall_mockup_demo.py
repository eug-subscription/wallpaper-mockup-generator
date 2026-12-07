"""
Wallpaper mockup demo (Nov 2026): template preparation (once per mockup) + render (per design).

    python wall_mockup_demo.py demo_mockup.png demo_design.jpg mural
    python wall_mockup_demo.py demo_mockup.png my_tile.png pattern 0.71x0.71   # repeat in metres

prepare(mockup)  -> template: wall plane corners, scale, soft wall mask, wall light map
render(template, design, kind, size) -> finished mockup

Scope and limits: one frontal wall, classical computer vision (colour + edges) for the wall mask.
Production replaces the wall-mask step with SAM 3 (see docs/RENDER_ENGINE.md); the geometry,
lighting and compositing parts carry over. Units here are metres; production works in inches.
"""
import json
import os
import sys

import cv2
import numpy as np

CEILING_HEIGHT_M = 2.5  # demo assumption; production default is 8 ft, cross-checked against furniture


# ---------- colour helpers ----------
def to_lin(img_u8):
    x = img_u8.astype(np.float32) / 255.0
    return np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4)


def to_srgb(lin):
    lin = np.clip(lin, 0, 1)
    x = np.where(lin <= 0.0031308, lin * 12.92, 1.055 * lin ** (1 / 2.4) - 0.055)
    return x * 255.0


def lab_of(img_f_bgr):
    """Lab (float, L 0-100) from BGR float 0-255."""
    return cv2.cvtColor(np.clip(img_f_bgr, 0, 255).astype(np.float32) / 255.0, cv2.COLOR_BGR2LAB)


def wall_dist(lab, ref):
    """Colour distance to the wall that forgives shadow (darker) but not brighter or different hue."""
    d = lab - ref
    dl = np.where(d[..., 0] < 0, 0.35 * d[..., 0], d[..., 0])
    return np.sqrt(dl ** 2 + d[..., 1] ** 2 + d[..., 2] ** 2)


def masked_blur(img, mask, sigma):
    """Normalised convolution: blur using only pixels where mask=1."""
    m = mask.astype(np.float32)
    m3 = m[..., None] if img.ndim == 3 else m
    num = cv2.GaussianBlur(img * m3, (0, 0), sigma)
    den = cv2.GaussianBlur(m, (0, 0), sigma)
    if img.ndim == 3:
        den = den[..., None]
    return num / np.maximum(den, 1e-6)


# ---------- 1. template preparation ----------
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
    ref = lab[int(b_top) + 40: int(b_top) + 200].reshape(-1, 3)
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
    clean = [b for b in bands if np.median(lowest[b[0] // 4: b[1] // 4]) >= fy - 6]

    # skirting top: thin highlight line 30-160 px above the floor
    L = lab[..., 0]
    ridge = np.zeros(130)
    for x0, x1 in clean:
        col = L[:, x0:x1].mean(1)
        for i, y in enumerate(range(fy - 160, fy - 30)):
            ridge[i] += col[y] - 0.5 * (col[y - 4] + col[y + 4])
    sk = int(np.argmax(ridge)) + fy - 160
    return dict(k=float(k_top), b_top=float(b_top), floor=float(fy), skirting=float(sk))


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
        zone[max(0, y - 60): y + h + 60, max(0, x - 8): x + w + 8] = 1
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


def prepare(mockup_path, out_npz):
    img = cv2.imread(mockup_path)
    H, W = img.shape[:2]
    lines = detect_lines(img)
    alpha, core, B = wall_mask(img, lines)

    # wall plane: ceiling line -> floor line, image edges left/right (wall runs past both)
    yc0, ycW = lines["b_top"], lines["k"] * W + lines["b_top"]
    yf = lines["floor"]
    corners_px = np.float32([[0, yc0], [W, ycW], [W, yf], [0, yf]])
    px_per_m = (yf - (yc0 + ycW) / 2) / CEILING_HEIGHT_M
    wall_w_m = W / px_per_m

    # light map (linear), tint of the paint removed, brightest 2% of wall = 1.0
    B_lin = to_lin(np.clip(B, 0, 255).astype(np.uint8))
    m = core.astype(bool)
    mean_c = B_lin[m].mean(0)
    S = B_lin / mean_c
    Y = 0.0722 * S[..., 0] + 0.7152 * S[..., 1] + 0.2126 * S[..., 2]  # BGR order
    S = S / np.percentile(Y[m], 98)

    np.savez_compressed(out_npz, alpha=alpha, core=core, B=B.astype(np.float32), S=S.astype(np.float32),
                        corners_px=corners_px, meta=json.dumps(dict(
                            lines=lines, px_per_m=px_per_m, wall_w_m=wall_w_m,
                            wall_h_m=CEILING_HEIGHT_M, size=[W, H])))
    return lines, px_per_m, wall_w_m


# ---------- 2. render ----------
def plane_to_img(corners_px, wall_w_m, wall_h_m):
    src = np.float32([[0, 0], [wall_w_m, 0], [wall_w_m, wall_h_m], [0, wall_h_m]])
    return cv2.getPerspectiveTransform(src, corners_px)


def saliency(design):
    """How much each design pixel differs from the artwork's background colour."""
    lab = lab_of(design.astype(np.float32))
    border = np.concatenate([lab[:10].reshape(-1, 3), lab[-10:].reshape(-1, 3),
                             lab[:, :10].reshape(-1, 3), lab[:, -10:].reshape(-1, 3)])
    s = np.linalg.norm(lab - np.median(border, 0), axis=2)
    return cv2.GaussianBlur(s, (0, 0), max(design.shape[:2]) / 100)


def render(mockup_path, tpl_path, design_path, out_path, kind="mural", size_m=None):
    img = cv2.imread(mockup_path).astype(np.float32)
    t = np.load(tpl_path)
    meta = json.loads(str(t["meta"]))
    W, H = meta["size"]
    alpha, B, S = t["alpha"], t["B"], t["S"]
    wall_w, wall_h, ppm = meta["wall_w_m"], meta["wall_h_m"], meta["px_per_m"]
    P = plane_to_img(t["corners_px"], wall_w, wall_h)
    design = cv2.imread(design_path)
    dh, dw = design.shape[:2]

    if kind == "mural":
        # mural spans floor to ceiling; width follows the artwork's proportions
        mh = size_m[1] if size_m else wall_h
        mw = size_m[0] if size_m else mh * dw / dh
        # pre-scale to output resolution (keeps resampling clean)
        target_w = int(round(mw * ppm))
        d = cv2.resize(design, (target_w, int(round(target_w * dh / dw))), interpolation=cv2.INTER_AREA)
        k = mw / d.shape[1]  # metres per design pixel

        # horizontal offset: show as much of the artwork as possible on visible, unblocked wall
        sal = saliency(d)
        small = 4
        a_s = cv2.resize(alpha, (W // small, H // small), interpolation=cv2.INTER_AREA)
        best, best_x = -1.0, 0.0
        offsets = np.linspace(-(mw - wall_w), 0, 80) if mw > wall_w else [(wall_w - mw) / 2]
        for x0 in offsets:
            M = np.diag([1 / small, 1 / small, 1]) @ P @ np.array([[k, 0, x0], [0, k, 0], [0, 0, 1]])
            ws = cv2.warpPerspective(sal, M, (W // small, H // small))
            score = float((ws * a_s).sum())
            if score > best:
                best, best_x = score, float(x0)
        M = P @ np.array([[k, 0, best_x], [0, k, 0], [0, 0, 1]])
        D = cv2.warpPerspective(d, M, (W, H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
        placement = dict(mural_w_m=round(mw, 2), mural_h_m=round(mh, 2), offset_x_m=round(best_x, 2))
    else:
        # pattern: tile at real repeat size
        rep_w = size_m[0]
        rep_h = rep_w * dh / dw
        target_w = max(8, int(round(rep_w * ppm)))
        tile = cv2.resize(design, (target_w, int(round(target_w * dh / dw))), interpolation=cv2.INTER_AREA)
        nx, ny = int(np.ceil(wall_w / rep_w)) + 1, int(np.ceil(wall_h / rep_h)) + 1
        big = np.tile(tile, (ny, nx, 1))
        k = rep_w / tile.shape[1]
        M = P @ np.array([[k, 0, 0], [0, k, 0], [0, 0, 1]])
        D = cv2.warpPerspective(big, M, (W, H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REFLECT)
        placement = dict(repeat_w_m=rep_w, repeat_h_m=round(rep_h, 3))

    # light the design with the wall's own light, in linear space
    DS = to_srgb(to_lin(D) * S)
    # swap the wall's contribution for the lit design; keeps photo grain, soft shadows and clean edges
    out = img + alpha[..., None] * (DS - B)
    cv2.imwrite(out_path, np.clip(out, 0, 255).astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, 95])
    return placement


if __name__ == "__main__":
    mock, design, kind = sys.argv[1], sys.argv[2], sys.argv[3]
    size = [float(v) for v in sys.argv[4].split("x")] if len(sys.argv) > 4 else None
    os.makedirs("out", exist_ok=True)
    print("template:", prepare(mock, "out/template.npz"))
    print("placement:", render(mock, "out/template.npz", design, f"out/result_{kind}.jpg", kind, size))
