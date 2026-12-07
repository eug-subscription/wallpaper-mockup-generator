"""Contact sheet for the Phase 1 test set: one card per room, Good/Bad marks saved by `make review`."""

import html
import json
from pathlib import Path

ISSUES = {
    "not_a_room": "Not a room photo",
    "no_wall": "No wall found",
    "geometry_implausible": "Wall shape doesn't make sense",
    "plate_changed_room": "AI clean-up changed the room",
    "plate_failed": "AI clean-up or upscale failed",
    "two_walls": "Corner or several walls",
    "scale_unknown": "No way to measure the scale",
    "small_wall": "Little wall visible",
    "weak_wall_mask": "Wall detection unsure",
    "scale_uncertain": "Scale estimates disagree",
    "ceiling_not_visible": "Ceiling out of frame (scale estimated)",
    "floor_not_visible": "Floor line hidden (scale estimated)",
    "low_line_support": "Ceiling or floor line only partly visible",
    "framed_area": "Wallpaper sits in a frame (arch, panel, headboard)",
    "ceiling_estimated": "Ceiling height estimated, not 8 ft",
}
QA = {
    "design_fidelity": "design distorted by lighting",
    "low_coverage": "little wallpaper visible",
    "clipping": "highlights or shadows clipped",
    "scale": "repeat size off",
}
STATE = {"ready": "Ready", "needs_fix": "Needs a fix", "excluded": "Excluded", "error": "Error"}

CSS = """
body{font:15px/1.45 -apple-system,system-ui,sans-serif;margin:0;background:#f4f3f0;color:#1d1d1f}
header{position:sticky;top:0;background:#fff;border-bottom:1px solid #ddd;padding:12px 24px;z-index:2}
h1{font-size:20px;margin:0 0 4px} .sum{color:#555;font-size:14px}
main{padding:16px 24px;max-width:1800px}
.card{background:#fff;border-radius:12px;padding:14px 16px;margin:0 0 18px;box-shadow:0 1px 2px #0001}
.top{display:flex;gap:12px;align-items:baseline;flex-wrap:wrap}
.room{font-weight:600;font-size:16px} .notes{color:#555}
.pill{border-radius:99px;padding:1px 10px;font-size:13px;font-weight:600}
.ready{background:#dcf5e3;color:#11612b} .needs_fix{background:#fdf0cf;color:#7a5200}
.excluded,.error{background:#e8e8e8;color:#444}
.issues{color:#7a5200;font-size:13px;margin:4px 0}
.row{display:flex;gap:10px;overflow-x:auto;padding:8px 0}
figure{margin:0;flex:0 0 auto} figure img{height:300px;border-radius:6px;display:block;cursor:zoom-in}
figcaption{font-size:12px;color:#555;max-width:420px;margin-top:3px}
.ok{color:#11612b;font-weight:600} .bad{color:#b3261e;font-weight:600}
.mark{display:flex;gap:8px;align-items:center;margin-top:6px}
.mark button{font:inherit;padding:5px 16px;border-radius:8px;border:1px solid #bbb;background:#fff;cursor:pointer}
.mark button.on.g{background:#11612b;color:#fff;border-color:#11612b}
.mark button.on.b{background:#b3261e;color:#fff;border-color:#b3261e}
.mark input{flex:1;font:inherit;padding:5px 8px;border:1px solid #ccc;border-radius:8px;max-width:700px}
.saved{font-size:12px;color:#888}
details{font-size:12px;color:#555} pre{white-space:pre-wrap}
"""

JS = """
let marks = {};
const save = () => fetch('marks', {method:'POST', headers:{'Content-Type':'application/json'},
  body: JSON.stringify(marks)}).then(r => { document.getElementById('status').textContent =
  r.ok ? 'Marks saved' : 'Not saved: run make review'; }).catch(() => {
  document.getElementById('status').textContent = 'Not saved: open this page with make review'; });
function paint() {
  document.querySelectorAll('.card').forEach(c => {
    const m = marks[c.dataset.room] || {};
    c.querySelector('.g').classList.toggle('on', m.mark === 'good');
    c.querySelector('.b').classList.toggle('on', m.mark === 'bad');
    c.querySelector('input').value = m.note || '';
  });
  const cards = [...document.querySelectorAll('.card')];
  const marked = cards.filter(c => marks[c.dataset.room]?.mark);
  const good = marked.filter(c => marks[c.dataset.room].mark === 'good');
  const badFlagged = marked.filter(c => marks[c.dataset.room].mark === 'bad' && c.dataset.flagged === '1');
  const bad = marked.length - good.length;
  document.getElementById('progress').textContent = `Marked ${marked.length} of ${cards.length}: ` +
    `${good.length} good` + (marked.length ? ` (${Math.round(100 * good.length / marked.length)}%)` : '') +
    `, ${bad} bad, of which ${badFlagged.length} were flagged by the app`;
}
function mark(room, value) {
  marks[room] = Object.assign(marks[room] || {}, {mark: (marks[room] || {}).mark === value ? null : value});
  paint(); save();
}
function note(room, value) { marks[room] = Object.assign(marks[room] || {}, {note: value}); save(); }
fetch('marks.json').then(r => r.ok ? r.json() : {}).then(m => { marks = m || {}; paint(); }).catch(paint);
"""


def _img(src: str | None, caption: str) -> str:
    if not src:
        return ""
    s = html.escape(src)
    link = f'<a href="{s}" target="_blank"><img src="{s}" loading="lazy"></a>'
    return f"<figure>{link}<figcaption>{caption}</figcaption></figure>"


def _card(r: dict) -> str:
    room = html.escape(r["room"])
    issues = ", ".join(html.escape(ISSUES.get(i, i)) for i in r.get("issues", []))
    flagged = r["state"] != "ready" or any(not x["qa"]["ok"] for x in r.get("renders", []))
    figs = [_img(r.get("original"), "Original" + (" (ChatGPT result)" if r["group"] == "benchmark" else ""))]
    if r.get("plate"):
        kind = {"clean": "cleaned and upscaled to 4K", "upscaled": "upscaled to 4K", "original": "original"}
        m = r.get("metrics", {})
        check = f" · room unchanged check {m['plate_ssim']}" if "plate_ssim" in m else ""
        figs.append(_img(r["plate"], f"Room plate: {kind.get(r.get('plate_kind'), '')}{check}"))
    if r.get("checker"):
        m = r.get("metrics", {})
        figs.append(
            _img(
                r["checker"],
                f"12 in squares · wall {r['wall_in'][0]} × {r['wall_in'][1]} in · scale from "
                f"{'ceiling to floor' if m.get('scale_source') == 'ceiling' else 'AI estimate'}",
            )
        )
    for x in r.get("renders", []):
        q = x["qa"]
        verdict = (
            '<span class="ok">QA ok</span>'
            if q["ok"]
            else ('<span class="bad">QA: ' + html.escape(", ".join(QA.get(i, i) for i in q["reasons"])) + "</span>")
        )
        p = x["placement"]
        size = (
            f"repeat {p['repeat_w_in']} × {p['repeat_h_in']} in, {p['repeats_down_wall']} repeats down the wall"
            if x["kind"] == "pattern"
            else f"mural {p['mural_w_in']} × {p['mural_h_in']} in"
        )
        same = " · same design as the ChatGPT result" if x.get("matches_benchmark") else ""
        figs.append(
            _img(x["image"], f"{x['kind'].capitalize()}: {html.escape(x['design'])} · {size}{same} · {verdict}")
        )
    details = json.dumps({k: r.get(k) for k in ("metrics", "descriptor", "prepare_s", "total_s")}, indent=1)
    return f"""<section class="card" data-room="{room}" data-flagged="{int(flagged)}">
<div class="top"><span class="room">{room}</span><span class="notes">{html.escape(r.get("notes", ""))}</span>
<span class="pill {r["state"]}">{STATE.get(r["state"], r["state"])} {r.get("confidence", 0):.2f}</span></div>
{f'<div class="issues">{issues}</div>' if issues else ""}
<div class="row">{"".join(figs)}</div>
<div class="mark"><button class="g" onclick="mark('{room}','good')">Good</button>
<button class="b" onclick="mark('{room}','bad')">Bad</button>
<input placeholder="Note (optional): what's wrong or right" onchange="note('{room}', this.value)"></div>
<details><summary>Details</summary><pre>{html.escape(details)}</pre></details></section>"""


def write_contact_sheet(out: Path, summary: dict, rooms: list[dict]) -> Path:
    by = summary["by_state"]
    run = summary["this_run"]
    head = (
        f"{summary['rooms']} rooms: {by['ready']} ready, {by['needs_fix']} need a fix, {by['excluded']} excluded"
        f"{f', {by["error"]} errors' if by.get('error') else ''} · {summary['renders']} renders, "
        f"{summary['qa_failed']} failed QA · last run {run['rooms']} rooms in {run['seconds']} s, "
        f"about ${run['cost_usd']} of AI calls"
    )
    page = f"""<!DOCTYPE html><html lang="en-GB"><head><meta charset="utf-8"><title>Mockup test set</title>
<style>{CSS}</style></head><body><header><h1>Mockup test set: Phase 1</h1>
<div class="sum">{html.escape(head)}</div>
<div class="sum">Mark each room <b>Good</b> if you'd use the renders as they are (wall found, scale, edges, lighting),
or <b>Bad</b> if not, with a note. Click an image to open it full size. <span id="progress"></span>
<span id="status" class="saved"></span></div></header><main>
{"".join(_card(r) for r in rooms)}</main><script>{JS}</script></body></html>"""
    path = out / "contact-sheet.html"
    path.write_text(page)
    return path
