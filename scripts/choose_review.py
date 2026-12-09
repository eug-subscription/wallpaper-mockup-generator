"""Phase 3 test sheet: the app's 10 picks for each test design, rendered, with Keep/Swap marks per pick.

    make choose-review                       # the 5 test designs, then serves the sheet on http://127.0.0.1:8767
    make choose-review ARGS="path/to/a.jpg:mural path/to/b.png:pattern"

Needs `make dev` running: picks come from the local API (POST /choose), which describes rooms not described yet
(paid, once each). Only a copy of each design at most 1024 px on the long side is sent; the renders are made here
from the full design, by code. Marks go to scripts/out/choose/marks.json (served by scripts/review.py).
"""

import base64
import dataclasses
import html
import json
import sys
import urllib.request
from pathlib import Path

import cv2
import numpy as np

from api.settings import get_settings
from engine.imaging import resize_long_side
from engine.render import render
from engine.template import Plane, Template

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT = ROOT / "scripts" / "out" / "choose"
API = "http://127.0.0.1:8000"
SIDE = 1200
# the test set's designs (data/review_designs): three murals and two patterns, one of them for kids
DEFAULT = (
    ("mural", "2_EM321_Wallpaper_Mural_Design_Peel_and_stick.jpg"),
    ("mural", "2_EM324_Contemporary_Alcohol_Ink_Mural_Peel_and_stick.jpg"),
    ("mural", "1-Product497-Black-Horse-Woman-Equestrian-Forest-Peel-and-Stick-Mural.jpg.png"),
    ("pattern", "2_EM319_Botanical_Green_Wallpaper_Patter_Peel_and_stick.jpg"),
    ("pattern", "2_EM323_Cute_Dogs_Kids_Wallpaper_Pattern_Peel_and_Stick.jpg"),
)
ROOMS = {"living": "Living room", "dining": "Dining room", "kids": "Kids' room", "office": "Office", "hall": "Hallway"}


def api(path: str, body: dict | None = None) -> dict:
    token = get_settings().internal_api_token.get_secret_value()
    req = urllib.request.Request(
        API + path,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=900) as r:
        return json.load(r)


def designs(args: list[str]) -> list[tuple[str, Path]]:
    if not args:
        return [(kind, DATA / "review_designs" / kind / name) for kind, name in DEFAULT]
    out = []
    for a in args:
        path, _, kind = a.rpartition(":")
        if kind not in ("mural", "pattern"):
            sys.exit(f"{a}: give each design as path:mural or path:pattern")
        out.append((kind, Path(path)))
    return out


def jpg(path: Path, image: np.ndarray, side: int = SIDE) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(path), resize_long_side(image, side), [cv2.IMWRITE_JPEG_QUALITY, 86])
    return str(path.relative_to(OUT))


def preview_template(tpl: Template, side: int) -> Template:
    """The template at the plate preview's size: pixel arrays resized, pixel measures scaled, inches unchanged."""
    k = side / max(tpl.size)
    size = (round(tpl.size[0] * k), round(tpl.size[1] * k))

    def px(a, nearest=False):
        if a is None:
            return None
        flags = cv2.INTER_NEAREST if nearest else cv2.INTER_AREA
        return cv2.resize(a.astype(np.uint8) if a.dtype == bool else a, size, interpolation=flags)

    def plane(p: Plane) -> Plane:
        return dataclasses.replace(
            p, corners_px=p.corners_px * k, px_per_in=p.px_per_in * k, px_per_in_max=p.px_per_in_max * k
        )

    return dataclasses.replace(
        tpl,
        alpha=px(tpl.alpha),
        B=px(tpl.B),
        S=px(tpl.S),
        protect=px(tpl.protect, nearest=True).astype(bool),
        corners_px=tpl.corners_px * k,
        px_per_in=tpl.px_per_in * k,
        px_per_in_max=tpl.px_per_in_max * k,
        size=size,
        extra_planes=[plane(p) for p in tpl.extra_planes],
        plane_map=px(tpl.plane_map, nearest=True),
    )


def close_up(image: np.ndarray, alpha: np.ndarray) -> np.ndarray:
    """A detail crop of a wide render: the middle half of the wallpaper area (alpha at the image's size)."""
    ys, xs = np.nonzero(alpha > 0.5)
    cx, cy = (xs.min() + xs.max()) // 2, (ys.min() + ys.max()) // 2
    w, h = (xs.max() - xs.min()) // 4, (ys.max() - ys.min()) // 4
    return image[max(cy - h, 0) : cy + h, max(cx - w, 0) : cx + w]


def run_design(kind: str, path: Path) -> dict:
    design = cv2.imread(str(path), cv2.IMREAD_COLOR)
    if design is None:
        sys.exit(f"can't read {path}")
    copy = cv2.imencode(".jpg", resize_long_side(design, 1024), [cv2.IMWRITE_JPEG_QUALITY, 90])[1]
    result = api("/choose", {"kind": kind, "image": base64.b64encode(copy).decode()})
    key = path.stem.split(".")[0]
    result |= {"key": key, "name": path.name, "kind": kind, "thumb": jpg(OUT / key / "design.jpg", design, 600)}
    print(f"{path.name}: {result['rooms']} rooms in {result['folder']}")
    renders: dict[int, tuple[np.ndarray, np.ndarray]] = {}
    for p in result["picks"]:
        mid = p["mockup_id"]
        if mid is None:
            continue
        if mid not in renders:
            directory = DATA / "mockups" / str(mid)
            plate = cv2.imread(str(directory / "preview_plate.jpg"))
            tpl = preview_template(Template.load(directory), max(plate.shape[:2]))
            if (plate.shape[1], plate.shape[0]) != tpl.size:
                plate = cv2.resize(plate, tpl.size, interpolation=cv2.INTER_AREA)
            renders[mid] = (render(plate, tpl, design, kind).image, tpl.alpha)
        image, alpha = renders[mid]
        if p["crop"] == "detail":
            image = close_up(image, alpha)
        p["image"] = jpg(OUT / key / f"{p['slot']:02d}.jpg", image)
        print(f"  {p['slot']:2}  #{mid:<4} {p['room_type']:9} {'gap  ' if p['gap'] else ''}{p['reason']}")
    return result


def _swatches(hexes: list[str]) -> str:
    return "".join(f'<i style="background:{h}" title="{h}"></i>' for h in hexes)


def _card(d: dict, p: dict) -> str:
    key = f"{d['key']}|{p['slot']}"
    if p["mockup_id"] is None:
        body = '<div class="empty">No room left in this folder</div>'
        title = "—"
    else:
        room = ROOMS.get(p["room_type"], (p["room_type"] or "").capitalize())
        title = f"{room} #{p['mockup_id']}" + (" · close-up" if p["crop"] else "")
        body = f'<a href="{p["image"]}" target="_blank"><img src="{p["image"]}" loading="lazy"></a>'
    chip = '<span class="chip">gap</span>' if p["gap"] else ""
    return f"""<div class="card" data-key="{html.escape(key)}">
<div class="slot">{p["slot"]} · {html.escape(p["label"])} {chip}</div>{body}
<div class="title">{html.escape(title)}</div><div class="reason">{html.escape(p["reason"] or "")}</div>
<div class="marks"><button data-v="keep">Keep</button><button data-v="swap">Swap</button>
<input placeholder="Note (why swap, what instead)"></div></div>"""


def write_sheet(results: list[dict], gaps: dict) -> Path:
    sections = []
    for d in results:
        de = d["design"]
        about = ", ".join(dict.fromkeys(de["style"] + de["theme_tags"]))
        sections.append(f"""<section><div class="head"><img src="{d["thumb"]}"><div>
<h2>{html.escape(d["name"])}</h2><p>{d["kind"].capitalize()} · picks from {html.escape(d["folder"])} \
({d["rooms"]} approved rooms) · for {de["audience"]}</p><p>{html.escape(de["subject"])}: {html.escape(about)}</p>
<p class="sw">{_swatches(de["palette_hex"])}</p><p class="tally" data-design="{html.escape(d["key"])}"></p></div></div>
<div class="grid">{"".join(_card(d, p) for p in d["picks"])}</div></section>""")
    gap_lines = "".join(
        f"<li><b>{html.escape(folder)}</b>: {html.escape('; '.join(g['short']) or 'no gaps')}</li>"
        for folder, g in gaps.items()
    )
    page = f"""<!DOCTYPE html><html lang="en-GB"><head><meta charset="utf-8"><title>Phase 3: the 10 picks</title>
<style>
body{{font:14px/1.4 -apple-system,system-ui,sans-serif;margin:24px;color:#222;background:#fafaf8}}
h1{{font-size:22px;margin:0 0 4px}} h2{{font-size:16px;margin:0 0 4px}} p{{margin:2px 0;color:#555}}
section{{margin:28px 0;padding-top:16px;border-top:1px solid #ddd}} .head{{display:flex;gap:16px;align-items:center}}
.head img{{width:180px;height:120px;object-fit:cover;border-radius:6px}}
.sw i{{display:inline-block;width:18px;height:18px;border-radius:3px;margin-right:4px;border:1px solid #0002}}
.grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:14px;margin-top:14px}}
.card{{background:#fff;border:1px solid #e3e3e0;border-radius:8px;padding:10px;display:flex;
flex-direction:column;gap:6px}}
.card img{{width:100%;height:220px;object-fit:cover;border-radius:4px;display:block}}
.empty{{height:220px;display:grid;place-items:center;background:#f0f0ee;color:#999;border-radius:4px}}
.slot{{font-weight:600}} .title{{font-weight:500}} .reason{{color:#555;min-height:2.8em}}
.chip{{background:#fde8c8;color:#8a5200;border-radius:9px;padding:1px 8px;font-size:12px;font-weight:500}}
.marks{{display:flex;gap:6px;flex-wrap:wrap}}
.marks input{{flex:1 1 100%;padding:5px;border:1px solid #ccc;border-radius:4px}}
button{{padding:5px 14px;border:1px solid #bbb;border-radius:4px;background:#fff;cursor:pointer}}
button.on[data-v=keep]{{background:#2e7d32;color:#fff;border-color:#2e7d32}}
button.on[data-v=swap]{{background:#c62828;color:#fff;border-color:#c62828}}
.card.keep{{border-color:#2e7d32}} .card.swap{{border-color:#c62828}} #status{{color:#888}}
</style></head><body>
<h1>Phase 3: the app's 10 picks for each test design</h1>
<p>Mark each pick <b>Keep</b> or <b>Swap</b> (with a note: why, and which room you'd rather have). Done when you keep \
at least 8 of 10 without swapping. Slots are in listing order; <span class="chip">gap</span> means no approved room \
fits that slot, so it holds the next best.</p>
<p>Library gaps: <ul>{gap_lines}</ul></p><p id="status"></p>
{"".join(sections)}
<script>
let marks = {{}};
const save = () => fetch('marks', {{method:'POST', headers:{{'Content-Type':'application/json'}},
  body: JSON.stringify(marks)}}).then(r => {{ document.getElementById('status').textContent =
  r.ok ? 'Saved' : 'Not saved: run make choose-review'; }});
function paint() {{
  document.querySelectorAll('.card').forEach(c => {{ const m = marks[c.dataset.key] || {{}};
    c.className = 'card ' + (m.mark || '');
    c.querySelectorAll('button').forEach(b => b.classList.toggle('on', b.dataset.v === m.mark));
    c.querySelector('input').value = m.note || ''; }});
  document.querySelectorAll('.tally').forEach(t => {{ const d = t.dataset.design;
    const ms = Object.entries(marks).filter(([k, m]) => k.startsWith(d + '|') && m.mark);
    const keep = ms.filter(([, m]) => m.mark === 'keep').length;
    t.textContent = ms.length ? `Kept ${{keep}} of ${{ms.length}} marked` : ''; }});
}}
document.querySelectorAll('.card').forEach(c => {{ const k = c.dataset.key;
  c.querySelectorAll('button').forEach(b => b.onclick = () => {{ const m = marks[k] || {{}};
    marks[k] = Object.assign(m, {{mark: m.mark === b.dataset.v ? null : b.dataset.v}}); save(); paint(); }});
  c.querySelector('input').onchange = e => {{ marks[k] = Object.assign(marks[k] || {{}}, {{note: e.target.value}});
    save(); }}; }});
fetch('marks.json').then(r => r.ok ? r.json() : {{}}).then(m => {{ marks = m || {{}}; paint(); }});
</script></body></html>"""
    path = OUT / "contact-sheet.html"
    path.write_text(page)
    return path


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    results = [run_design(kind, path) for kind, path in designs(sys.argv[1:])]
    gaps = api("/library/gaps")
    (OUT / "results.json").write_text(json.dumps({"designs": results, "gaps": gaps}, indent=1, ensure_ascii=False))
    print(f"Sheet: {write_sheet(results, gaps)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
