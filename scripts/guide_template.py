"""Draw the two "How to measure your wall" templates (engine/guide/etsy.png and shopify.png).

Run once, and again only when the wording or the layout changes, on a Mac: Futura and Helvetica come with macOS. The
headings are in Kumbh Sans Black (github.com/google/fonts, ofl/kumbhsans; free for commercial use), which replaced
Heavitas, whose commercial licence is paid (owner, 17 Dec 2026). No font goes to the server: the templates are
finished pictures.

    uv run python scripts/guide_template.py --exports <folder> --headings <KumbhSans.ttf> --chrome <headless Chrome>

`--exports` holds the owner's Figma exports "Noise + Blur.png" (background) and "Noise.png" (black grain, laid over
the background in Overlay mode).
"""

import argparse
import base64
import subprocess
import tempfile
from pathlib import Path

import cv2
import numpy as np

SIZE = 2500
OUT = Path(__file__).resolve().parent.parent / "engine" / "guide"
INK, BOARD, GREY = "#222222", "#fcfcfc", "#d9d9d9"
HEADINGS = "Headings;font-weight:900;word-spacing:.18em"
# Per shop: name; the left edges of the name, the divider and the title; the header bar's width; and the grain's
# strength as in the owner's finished images. Lotus as the owner adjusted it on 17 Dec 2026 (42 px right, bar wider)
SHOPS = {
    "etsy": ("Lotus Wallpapers", 107, 884.5, 934, 2110, 0.55),
    "shopify": ("Funky Designs", 106, 802, 892, 2068, 0.8),
}


def background(exports: Path, grain: float) -> np.ndarray:
    """The background with the grain over it, 2500 × 2500, square corners (the export's are rounded)."""
    bg = cv2.imread(str(exports / "Noise + Blur.png"), cv2.IMREAD_UNCHANGED)
    noise = cv2.imread(str(exports / "Noise.png"), cv2.IMREAD_UNCHANGED)[..., 3].astype(np.float32) / 255
    img, hole = bg[..., :3], (bg[..., 3] < 255).astype(np.uint8)
    img = cv2.inpaint(img, cv2.dilate(hole, np.ones((3, 3), np.uint8)), 5, cv2.INPAINT_TELEA).astype(np.float32) / 255
    over = np.where(img <= 0.5, 0, 2 * img - 1)  # Overlay with black
    out = img + (over - img) * (noise * grain)[..., None]
    out = cv2.copyMakeBorder(out, 0, SIZE - out.shape[0], 0, SIZE - out.shape[1], cv2.BORDER_REPLICATE)
    return np.round(out * 255).clip(0, 255).astype(np.uint8)


def text(x, y, s, font, size, fill, spacing=0.0, extra="") -> str:
    style = f"font-family:{font};font-size:{size}px;letter-spacing:{spacing}px;fill:{fill}"
    return f'<text x="{x}" y="{y}" style="{style}" xml:space="preserve" {extra}>{s}</text>'


def line(points, width=3.0, close=False, fill="none") -> str:
    tag, pts = ("polygon" if close else "polyline"), " ".join(f"{x},{y}" for x, y in points)
    return f'<{tag} points="{pts}" fill="{fill}" stroke="{INK}" stroke-width="{width}"/>'


def arrow(points) -> str:
    """A line with an open arrowhead at each end."""
    out = line(points)
    for (x, y), (u, v) in ((points[0], points[1]), (points[-1], points[-2])):
        d = np.array([u - x, v - y], float)
        d /= np.hypot(*d)
        n = np.array([-d[1], d[0]])
        tip = np.array([x, y], float)
        out += line([tuple(tip + 11 * d + 10.5 * n), (x, y), tuple(tip + 11 * d - 10.5 * n)])
    return out


def labels(width_x, width_y, height_x, height_y) -> str:
    """WIDTH centred under its arrow, HEIGHT turned beside its own."""
    mid = 'text-anchor="middle"'
    return text(width_x, width_y, "WIDTH", HEADINGS, 31.4, INK, 2.7, mid) + text(
        0, 0, "HEIGHT", HEADINGS, 31.4, INK, 2.7, f'{mid} transform="translate({height_x} {height_y}) rotate(-90)"'
    )


def your_wall(x, y) -> str:
    """The wall's label on a light plate, so it reads on any design."""
    return f'<rect x="{x - 132}" y="{y - 29}" width="264" height="58" rx="29" fill="#fff" fill-opacity=".88"/>' + text(
        x, y + 12.5, "YOUR WALL", HEADINGS, 34, INK, 1.4, 'text-anchor="middle"'
    )


def board(x0, x1, top, bottom, label_x) -> str:
    return (
        f'<rect x="{x0}" y="{top}" width="{x1 - x0}" height="{bottom - top}" fill="{BOARD}"/>'
        + line([(x0, top), (x1, top)], 1.5)
        + text(label_x, bottom - 7.5, "BASEBOARD", HEADINGS, 13, "#8f8f8f", 0.9, 'text-anchor="middle"')
    )


def walls(paper: str) -> str:
    """The four walls; `paper` is the flat colour where the wallpaper goes."""

    def room(points, inside):
        paper_, outline = line(points, close=True, fill=paper), line(points, close=True)
        return f'<g filter="url(#shadow)">{paper_}{inside}{outline}</g>'

    standard = room(
        [(176.5, 652.5), (1052, 652.5), (1052, 1209), (176.5, 1209)], board(176.5, 1052, 1184, 1209, 614)
    ) + your_wall(614, 918)
    L, A, B, R = 1380, 1501.5, 2094.5, 2213.5
    outline = [(L, 698), (A, 654.5), (B, 654.5), (R, 698), (R, 1279), (B, 1209.5), (A, 1209.5), (L, 1279)]
    sides = "".join(
        f'<polygon points="{o},1252 {i},1182 {i},1209.5 {o},1279" fill="{BOARD}"/>' + line([(o, 1252), (i, 1182)], 1.5)
        for o, i in ((L, A), (R, B))
    )
    corners = line([(A, 654.5), (A, 1209.5)]) + line([(B, 654.5), (B, 1209.5)])
    multiple = room(outline, board(A, B, 1182, 1209.5, 1798) + sides + corners) + your_wall(1798, 920)
    door = (
        f'<rect x="319.5" y="1806.5" width="189" height="370" fill="{GREY}" stroke="{INK}" stroke-width="1.5"/>'
        f'<circle cx="345" cy="1979" r="8.5" fill="none" stroke="{INK}" stroke-width="1.5"/>'
        f'<rect x="719.5" y="1704" width="164" height="214.5" fill="{GREY}" stroke="{INK}" stroke-width="1.5"/>'
    )
    doors = room(
        [(175, 1620.5), (1051, 1620.5), (1051, 2177), (175, 2177)], board(175, 1051, 2152, 2177, 780) + door
    ) + your_wall(780, 2030)
    sloped = room(
        [(1430, 1620.5), (1961, 1620.5), (2307, 1953), (2307, 2177), (1430, 2177)],
        board(1430, 2307, 2153, 2177, 1868),
    ) + your_wall(1840, 1886)
    arrows = (
        arrow([(136, 651), (136, 1181)])
        + arrow([(184, 1246.5), (1052, 1246.5)])
        + arrow([(1329, 699), (1329, 1249)])
        + arrow([(1381, 1326), (1501, 1248), (2098, 1248), (2214, 1320)])
        + arrow([(136, 1620), (136, 2150)])
        + arrow([(184, 2214.5), (1052, 2214.5)])
        + arrow([(1392, 1620), (1392, 2150)])
        + arrow([(1440, 2214.5), (2308, 2214.5)])
    )
    names = (
        labels(617, 1281, 118.5, 928)
        + labels(1797, 1283, 1311.5, 930)
        + labels(617, 2249, 118.5, 1884)
        + labels(1873, 2249, 1374.5, 1884)
    )
    return standard + multiple + doors + sloped + arrows + names


def copy(platform: str) -> str:
    """Everything written on the page except the walls' own labels."""
    shop, shop_x, bar_x, title_x, *_ = SHOPS[platform]
    shadow, bold = 'filter="url(#shadow)"', 'style="font-weight:700;fill:#111"'
    body = {"font": "Helvetica;font-weight:700", "size": 40, "fill": "#111", "spacing": 3.9}

    def section(x, y, title, *rows, first=72):
        out = text(x, y, title, HEADINGS, 47.8, "#fff", 4.6)
        return out + "".join(text(x, y + first + 42 * i, r, **body) for i, r in enumerate(rows))

    return (
        text(shop_x, 185, shop, "Futura;font-weight:700", 78.8, "#fff", 0.7, shadow)
        + f'<rect x="{bar_x}" y="92" width="9" height="151" fill="#fff"/>'
        + text(
            title_x, 182, 'How to <tspan fill="#ffbff4">measure</tspan> your wall', "Futura;font-weight:700", 78.8,
            "#fff", 0.7, shadow,
        )
        + text(
            108, 353, f"We require two measurements: the maximum <tspan {bold}>width</tspan> and "
            f"<tspan {bold}>height</tspan> of your wall.", "Helvetica", 66, "#fff", 0.53,
        )
        + section(106, 490, "STANDARD WALL", "Measure the full width and height of your",
                  "standard wall, excluding the baseboard.", first=65)
        + section(1330, 490, "MULTIPLE WALLS", "Treat multiple adjacent walls as one.", first=69)
        + section(106, 1458, "WALL WITH DOOR OR WINDOW", "Treat a wall with obstacles as a", "standard wall.", first=64)
        + section(1330, 1458, "SLOPED WALL", "Treat a sloped wall as if it were a full", "rectangle.", first=64)
        + text(107, 2327, '<tspan style="font-weight:700">NOTE:</tspan> When you place your order, add 1–2 inches / '
               "2.5–5 cm to your measurement", "Helvetica", 61.4, "#fff")
        + text(107, 2417, "to make installation easier and safer.", "Helvetica", 61.4, "#fff")
    )  # fmt: skip


def page(platform: str, paper: str, bg_uri: str, font_uri: str) -> str:
    return f"""<!doctype html><meta charset="utf-8"><style>
@font-face{{font-family:Headings;font-weight:100 900;src:url({font_uri})}}
body{{margin:0;width:{SIZE}px;height:{SIZE}px;position:relative;overflow:hidden}}
body>*{{position:absolute;left:0;top:0}}
#pill{{left:42px;top:45px;width:{SHOPS[platform][4]}px;height:217px;box-sizing:border-box;border-radius:109px;
  border:1px solid rgba(255,255,255,.55);background:rgba(20,40,90,.03);backdrop-filter:blur(8px)}}
</style><img src="{bg_uri}" width="{SIZE}" height="{SIZE}"><div id="pill"></div>
<svg width="{SIZE}" height="{SIZE}"><defs>
<filter id="shadow" x="-5%" y="-20%" width="110%" height="150%">
  <feDropShadow dx="0" dy="4" stdDeviation="2" flood-opacity=".25"/></filter>
</defs>{copy(platform)}{walls(paper)}</svg>"""


def uri(data: bytes, mime: str) -> str:
    return f"data:{mime};base64," + base64.b64encode(data).decode()


def shoot(chrome: Path, html: str, folder: Path) -> np.ndarray:
    (folder / "page.html").write_text(html)
    shot = folder / "shot.png"
    subprocess.run(
        [str(chrome), "--headless", f"--screenshot={shot}", f"--window-size={SIZE},{SIZE}", "--hide-scrollbars",
         "--force-device-scale-factor=1", "--force-color-profile=srgb", "--virtual-time-budget=5000",
         (folder / "page.html").as_uri()],
        check=True, capture_output=True, timeout=120,
    )  # fmt: skip
    return cv2.imread(str(shot), cv2.IMREAD_COLOR)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--exports", type=Path, required=True)
    ap.add_argument("--headings", type=Path, required=True)
    ap.add_argument("--chrome", type=Path, required=True)
    args = ap.parse_args()
    font = uri(args.headings.read_bytes(), "font/ttf")
    for platform, (*_, grain) in SHOPS.items():
        bg = uri(cv2.imencode(".png", background(args.exports, grain))[1].tobytes(), "image/png")
        with tempfile.TemporaryDirectory() as tmp:
            # drawn on black and on white paper: what differs is the paper, which gives the exact transparency
            black, white = (shoot(args.chrome, page(platform, p, bg, font), Path(tmp)) for p in ("#000", "#fff"))
        a = 1 - (white.astype(np.float32) - black).mean(2) / 255
        a[a > 0.99] = 1
        colour = black / np.maximum(a, 1e-3)[..., None]
        out = np.dstack([colour.clip(0, 255), a * 255]).round().astype(np.uint8)
        cv2.imwrite(str(OUT / f"{platform}.png"), out, [cv2.IMWRITE_PNG_COMPRESSION, 9])
        print(platform, out.shape, f"paper {np.mean(a < 0.5):.1%} of the image")


if __name__ == "__main__":
    main()
