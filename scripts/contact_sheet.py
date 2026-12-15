"""Review page for the Phase 1 test set and the library (scripts/library_review.py): one room at a time, full
resolution, Good/Bad marks saved by `make review`.

The page is built to spot edge problems quickly: images open at full size, click zooms to 100% at that point, the
zoom and position stay when switching between pattern, mural and plate, and holding Space shows the room without the
wallpaper in the same place (before/after flip). Keys: ←/→ rooms, 1-5 views, Space before, G/B mark, N note, Z fit.
"""

import html
import json
import re
from pathlib import Path

ISSUES = {
    "not_a_room": "Not a room photo",
    "no_wall": "No wall found",
    "geometry_implausible": "Wall shape doesn't make sense",
    "plate_changed_room": "AI clean-up changed the room",
    "plate_failed": "AI clean-up or upscale failed",
    "key_failed": "AI wall mask failed its check (old edge method used)",
    "edge_leak": "Old wall may show at the paper's edge",
    "edge_sliver": "Strip along the paper's edge",
    "surfaces_missing": "A surface didn't get paper",
    "two_walls": "Several walls, only one papered",
    "scale_unknown": "No way to measure the scale",
    "small_wall": "Little wall visible",
    "weak_wall_mask": "Wall detection unsure",
    "scale_uncertain": "Scale estimates disagree",
    "wall_too_tall": "Wall taller than its ceiling (scale wrong)",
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
*{box-sizing:border-box} html,body{height:100%}
body{font:14px/1.45 -apple-system,system-ui,sans-serif;margin:0;background:#1c1c1e;color:#eee;display:flex;
 flex-direction:column}
header{background:#111;padding:8px 16px;display:flex;gap:16px;align-items:baseline;flex-wrap:wrap;
 border-bottom:1px solid #333}
h1{font-size:16px;margin:0} .sum{color:#aaa;font-size:13px} #progress{color:#fff;font-weight:600}
#status{color:#888;font-size:12px}
.app{flex:1;display:flex;min-height:0}
nav{width:230px;overflow-y:auto;background:#151516;border-right:1px solid #333;padding:6px}
.filters{display:flex;gap:4px;flex-wrap:wrap;margin:2px 2px 8px}
.filters button{font:inherit;font-size:12px;padding:2px 8px;border-radius:99px;border:1px solid #444;background:#222;
 color:#ccc;cursor:pointer} .filters button.on{background:#eee;color:#111}
.item{display:flex;gap:8px;align-items:center;padding:4px;border-radius:8px;cursor:pointer}
.item:hover{background:#2a2a2c} .item.cur{background:#3a3a3c}
.item img{width:64px;height:48px;object-fit:cover;border-radius:4px;background:#333}
.item .id{font-weight:600} .item .st{font-size:11px;color:#aaa}
.dot{width:10px;height:10px;border-radius:50%;border:1px solid #666;flex:0 0 auto;margin-left:auto}
.dot.good{background:#34c759;border-color:#34c759} .dot.bad{background:#ff453a;border-color:#ff453a}
section{flex:1;display:flex;flex-direction:column;min-width:0}
.top{padding:8px 14px;display:flex;gap:12px;align-items:baseline;flex-wrap:wrap}
.room{font-weight:700;font-size:18px} .notes{color:#aaa}
.pill{border-radius:99px;padding:1px 10px;font-size:12px;font-weight:600}
.ready{background:#1e4d2b;color:#9fe3b0} .needs_fix{background:#5a4510;color:#ffd77a}
.excluded,.error{background:#444;color:#ddd}
.issues{color:#ffd77a;font-size:13px;padding:0 14px}
.tabs{display:flex;gap:4px;padding:6px 14px 0}
.tabs button{font:inherit;padding:4px 12px;border:1px solid #444;border-bottom:none;border-radius:8px 8px 0 0;
 background:#222;color:#ccc;cursor:pointer} .tabs button.on{background:#000;color:#fff;border-color:#666}
.tabs .k{color:#777;font-size:11px;margin-left:4px}
#view{flex:1;position:relative;overflow:hidden;background:#000;cursor:zoom-in;min-height:200px}
#view.zoomed{cursor:grab} #view.drag{cursor:grabbing}
#view img{position:absolute;left:0;top:0;transform-origin:0 0;image-rendering:auto;user-select:none;
 -webkit-user-drag:none}
#badge{position:absolute;left:10px;top:10px;background:#000a;color:#fff;padding:3px 10px;border-radius:6px;
 font-size:13px;pointer-events:none}
#zoom{position:absolute;right:10px;top:10px;background:#000a;color:#fff;padding:3px 10px;border-radius:6px;
 font-size:13px;pointer-events:none}
.caption{padding:4px 14px;color:#bbb;font-size:13px;min-height:22px}
.ok{color:#5fd47c;font-weight:600} .bad{color:#ff6b61;font-weight:600}
.mark{display:flex;gap:8px;align-items:flex-start;padding:6px 14px 10px;border-top:1px solid #333}
.mark button{font:inherit;padding:6px 18px;border-radius:8px;border:1px solid #555;background:#2a2a2c;color:#eee;
 cursor:pointer} .mark button.on.g{background:#1f8a3b;border-color:#1f8a3b}
.mark button.on.b{background:#c4281c;border-color:#c4281c}
.mark textarea{flex:1;font:inherit;padding:6px 8px;border:1px solid #555;border-radius:8px;background:#111;
 color:#eee;height:56px;resize:vertical}
.prev{max-width:420px;font-size:12px;color:#aaa} .prev b{color:#ddd}
.keys{color:#777;font-size:12px;padding:0 14px 8px}
kbd{background:#333;border-radius:4px;padding:0 5px;color:#ddd;font:inherit;font-size:11px}
details{font-size:12px;color:#aaa;padding:0 14px 8px} pre{white-space:pre-wrap;max-height:240px;overflow:auto}
"""

JS = r"""
const $ = s => document.querySelector(s);
let marks = {}, cur = 0, tab = 'pattern', filter = 'all', before = false;
let view = null;  // {cx, cy: centre as a share of the image; z: screen px per full-plate px} or null = fit
const TABS = [['pattern','Pattern'],['mural','Mural'],['checker','12 in squares'],['plate','Room plate'],
  ['original','Original']];
const save = () => fetch('marks', {method:'POST', headers:{'Content-Type':'application/json'},
  body: JSON.stringify(marks)}).then(r => { $('#status').textContent = r.ok ? 'Saved' : 'Not saved: run make review'; })
  .catch(() => { $('#status').textContent = 'Not saved: open this page with make review'; });
const visible = () => ROOMS.map((r, i) => i).filter(i => {
  const m = (marks[ROOMS[i].room] || {}).mark;
  return filter === 'all' || (filter === 'unmarked' && !m) || (filter === 'bad' && m === 'bad')
    || (filter === 'flagged' && ROOMS[i].flagged);
});
function paintList() {
  const v = visible();
  $('#list').innerHTML = v.map(i => { const r = ROOMS[i], m = (marks[r.room] || {}).mark || '';
    return `<div class="item ${i === cur ? 'cur' : ''}" data-i="${i}"><img loading="lazy" src="${r.thumb || ''}">
      <div><div class="id">${r.room}</div><div class="st">${r.state_label}</div></div>
      <span class="dot ${m}"></span></div>`;
  }).join('') || '<div class="st" style="padding:8px">Nothing here</div>';
  document.querySelectorAll('.item').forEach(e => e.onclick = () => go(+e.dataset.i));
  document.querySelectorAll('.filters button').forEach(b => b.classList.toggle('on', b.dataset.f === filter));
  const all = ROOMS.length, marked = ROOMS.filter(r => (marks[r.room] || {}).mark);
  const good = marked.filter(r => marks[r.room].mark === 'good').length;
  const badFlagged = marked.filter(r => marks[r.room].mark === 'bad' && r.flagged).length;
  $('#progress').textContent = `${marked.length} of ${all} marked · ${good} good` +
    (marked.length ? ` (${Math.round(100 * good / marked.length)}%)` : '') +
    ` · ${marked.length - good} bad, ${badFlagged} of them flagged by the app`;
}
function src(r, t) { return (r.full || {})[t] || (r.images || {})[t]; }
function paintRoom() {
  const r = ROOMS[cur];
  $('#room').textContent = r.room; $('#notes').textContent = r.notes;
  $('#pill').className = 'pill ' + r.state; $('#pill').textContent = r.state_label;
  $('#issues').textContent = r.issues;
  const tabs = TABS.filter(([t]) => src(r, t));
  if (!tabs.some(([t]) => t === tab)) tab = tabs[0] ? tabs[0][0] : 'original';
  $('#tabs').innerHTML = tabs.map(([t, label]) => `<button data-t="${t}" class="${t === tab ? 'on' : ''}">` +
    `${label}<span class="k">${TABS.findIndex(x => x[0] === t) + 1}</span></button>`).join('');
  document.querySelectorAll('#tabs button').forEach(b => b.onclick = () => { tab = b.dataset.t; paintRoom(); });
  const m = marks[r.room] || {};
  $('#good').classList.toggle('on', m.mark === 'good'); $('#bad').classList.toggle('on', m.mark === 'bad');
  $('#note').value = m.note || '';
  const p = r.prev;
  $('#prev').innerHTML = p ? `<b>Last round: ${p.mark || 'not marked'}</b>${p.note ? ' · ' + esc(p.note) : ''}` : '';
  $('#details').textContent = r.details;
  show();
  paintList();
  document.querySelector('.item.cur')?.scrollIntoView({block: 'nearest'});
}
const esc = s => s.replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
function show() {
  const r = ROOMS[cur], t = before ? 'plate' : tab;
  const img = $('#img'), url = src(r, t);
  $('#badge').textContent = before ? 'BEFORE: room without the wallpaper (release Space)' :
    (TABS.find(x => x[0] === t) || [0, ''])[1];
  $('#caption').innerHTML = (r.captions || {})[t] || '';
  if (img.getAttribute('src') !== url) { img.onload = place; img.setAttribute('src', url); } else place();
  [...TABS.map(x => x[0])].forEach(x => { const u = src(r, x); if (u) { const i = new Image(); i.src = u; } });
}
function place() {
  const img = $('#img'), box = $('#view').getBoundingClientRect(), r = ROOMS[cur];
  const w = img.naturalWidth, h = img.naturalHeight; if (!w) return;
  const k = (r.plate_w || w) / w;  // so every view of the room shares one zoom: screen px per plate px
  let z, cx, cy;
  if (!view) { z = Math.min(box.width / w, box.height / h) / k; cx = cy = 0.5; } else ({z, cx, cy} = view);
  const s = z * k;
  img.style.width = w + 'px'; img.style.height = h + 'px';
  img.style.transform = `translate(${box.width / 2 - cx * w * s}px, ${box.height / 2 - cy * h * s}px) scale(${s})`;
  $('#view').classList.toggle('zoomed', !!view);
  $('#zoom').textContent = view ? Math.round(z * 100) + '%' : 'fit';
}
function at(e) {  // image fraction under the mouse
  const img = $('#img'), b = img.getBoundingClientRect();
  return [(e.clientX - b.left) / b.width, (e.clientY - b.top) / b.height];
}
function fitZ() { const img = $('#img'), box = $('#view').getBoundingClientRect(), r = ROOMS[cur];
  const k = (r.plate_w || img.naturalWidth) / img.naturalWidth;
  return Math.min(box.width / img.naturalWidth, box.height / img.naturalHeight) / k; }
let drag = null, moved = false;
function setup() {
  const v = $('#view');
  v.onmousedown = e => { drag = [e.clientX, e.clientY]; moved = false; if (view) v.classList.add('drag'); };
  window.onmouseup = e => {
    v.classList.remove('drag');
    if (drag && !moved && e.target.closest('#view')) {
      if (view) view = null; else { const [fx, fy] = at(e); view = {cx: fx, cy: fy, z: 1}; }
      place();
    }
    drag = null;
  };
  window.onmousemove = e => {
    if (!drag || !view) return;
    const dx = e.clientX - drag[0], dy = e.clientY - drag[1];
    if (Math.abs(dx) + Math.abs(dy) > 3) moved = true;
    const img = $('#img'), b = img.getBoundingClientRect();
    view.cx -= dx / b.width; view.cy -= dy / b.height; drag = [e.clientX, e.clientY]; place();
  };
  v.onwheel = e => {
    e.preventDefault();
    const [fx, fy] = at(e), f = Math.exp(-e.deltaY / 400), z0 = view ? view.z : fitZ();
    const z = Math.min(4, Math.max(fitZ(), z0 * f));
    if (z <= fitZ() + 1e-6) { view = null; place(); return; }
    const c = view || {cx: 0.5, cy: 0.5};
    view = {z, cx: fx - (fx - c.cx) * z0 / z, cy: fy - (fy - c.cy) * z0 / z}; place();
  };
  window.onresize = place;
  $('#good').onclick = () => mark('good'); $('#bad').onclick = () => mark('bad');
  $('#note').oninput = e => {
    const r = ROOMS[cur].room; marks[r] = Object.assign(marks[r] || {}, {note: e.target.value});
    clearTimeout(window._t); window._t = setTimeout(save, 400);
  };
  document.querySelectorAll('.filters button').forEach(b => b.onclick = () => { filter = b.dataset.f; paintList(); });
  window.onkeydown = e => {
    if (e.target.tagName === 'TEXTAREA') { if (e.key === 'Escape') e.target.blur(); return; }
    const k = e.key.toLowerCase();
    if (e.key === ' ') {
      e.preventDefault(); document.activeElement?.blur?.();  // Space must not press a focused button
      if (!before) { before = true; show(); } return;
    }
    if (e.key === 'ArrowRight' || k === 'j') step(1);
    else if (e.key === 'ArrowLeft' || k === 'k') step(-1);
    else if (k === 'g') mark('good');
    else if (k === 'b') mark('bad');
    else if (k === 'n') { e.preventDefault(); $('#note').focus(); }
    else if (k === 'z' || k === '0') { view = null; place(); }
    else if ('12345'.includes(k)) { const t = TABS[+k - 1][0]; if (src(ROOMS[cur], t)) { tab = t; paintRoom(); } }
  };
  window.onkeyup = e => { if (e.key === ' ' && before) { before = false; show(); } };
}
function step(d) {
  const v = visible(); if (!v.length) return;
  const i = v.indexOf(cur); go(v[(i < 0 ? 0 : (i + d + v.length) % v.length)]);
}
function go(i) { cur = i; paintRoom(); }
function mark(value) {
  const r = ROOMS[cur].room, m = marks[r] || {};
  marks[r] = Object.assign(m, {mark: m.mark === value ? null : value}); save(); paintRoom();
  if (marks[r].mark === 'bad') $('#note').focus();
  if (marks[r].mark === 'good') {  // on to the next room not marked yet
    const next = ROOMS.findIndex((x, j) => j > cur && !(marks[x.room] || {}).mark);
    if (next >= 0) setTimeout(() => go(next), 250);
  }
}
setup();
fetch('marks.json').then(r => r.ok ? r.json() : {}).then(m => { marks = m || {}; paintRoom(); })
  .catch(() => paintRoom());
"""


def _caption(r: dict, t: str) -> str:
    m = r.get("metrics", {})
    if t == "original":
        return "Original from Drive" + (" (ChatGPT result)" if r.get("group") == "benchmark" else "")
    if t == "plate":
        kind = {"clean": "cleaned and upscaled to 4K", "upscaled": "upscaled to 4K", "original": "original"}
        check = f" · room unchanged check {m['plate_ssim']}" if "plate_ssim" in m else ""
        return f"Room plate: {kind.get(r.get('plate_kind'), '')}{check}"
    if t == "checker":
        if "wall_in" not in r:
            return ""
        planes = m.get("planes_in")
        walls = (
            " + ".join(f"{w} × {h} in" for w, h in planes) if planes else f"{r['wall_in'][0]} × {r['wall_in'][1]} in"
        )
        src = {"ceiling": "ceiling to floor", "corner": "corner"}.get(m.get("scale_source"), "AI estimate")
        return f"12 in squares · wall {walls} · scale from {src}"
    for x in r.get("renders", []):
        if x["kind"] != t:
            continue
        q = x["qa"]
        verdict = (
            '<span class="ok">QA ok</span>'
            if q["ok"]
            else ('<span class="bad">QA: ' + html.escape(", ".join(QA.get(i, i) for i in q["reasons"])) + "</span>")
        )
        p = x.get("placement")
        size = ""
        if p:
            size = " · " + (
                f"repeat {p['repeat_w_in']} × {p['repeat_h_in']} in, {p['repeats_down_wall']} repeats down the wall"
                if x["kind"] == "pattern"
                else f"mural {p['mural_w_in']} × {p['mural_h_in']} in"
            )
        same = " · same design as the ChatGPT result" if x.get("matches_benchmark") else ""
        return f"{html.escape(x['design'])}{size}{same} · {verdict}"
    return ""


def _room(r: dict, prev: dict) -> dict:
    flagged = r["state"] != "ready" or any(not x["qa"]["ok"] for x in r.get("renders", []))
    images = {"original": r.get("original"), "plate": r.get("plate"), "checker": r.get("checker")}
    images |= {x["kind"]: x["image"] for x in r.get("renders", [])}
    images = {k: v for k, v in images.items() if v}
    details = json.dumps({k: r.get(k) for k in ("metrics", "descriptor", "prepare_s", "total_s")}, indent=1)
    return {
        "room": r["room"],
        "notes": r.get("notes", ""),
        "state": r["state"],
        "state_label": f"{STATE.get(r['state'], r['state'])} {r.get('confidence', 0):.2f}",
        "issues": ", ".join(ISSUES.get(i, i) for i in r.get("issues", [])),
        "flagged": flagged,
        "images": images,
        "full": r.get("full", {}),
        "plate_w": (r.get("plate_size") or [None])[0],
        "thumb": images.get("pattern") or images.get("original"),
        "captions": {t: _caption(r, t) for t in ("original", "plate", "checker", "pattern", "mural")},
        "prev": prev.get(r["room"]),
        "details": details,
    }


def _previous_marks(out: Path) -> tuple[str, dict]:
    """The latest saved round of marks (marks-roundN.json), to show last round's verdict next to each room."""
    rounds = sorted(out.glob("marks-round*.json"), key=lambda p: int(re.sub(r"\D", "", p.stem) or 0))
    if not rounds:
        return "", {}
    return rounds[-1].stem.replace("marks-", ""), json.loads(rounds[-1].read_text())


def testset_head(summary: dict) -> str:
    by = summary["by_state"]
    run = summary["this_run"]
    return (
        f"{summary['rooms']} rooms: {by['ready']} ready, {by['needs_fix']} need a fix, {by['excluded']} excluded"
        f"{f', {by["error"]} errors' if by.get('error') else ''} · {summary['renders']} renders, "
        f"{summary['qa_failed']} failed QA · last run {run['rooms']} rooms in {run['seconds']} s, "
        f"about ${run['cost_usd']} of AI calls"
    )


def write_contact_sheet(out: Path, head: str, rooms: list[dict], title: str = "Mockup test set: Phase 1") -> Path:
    _, prev = _previous_marks(out)
    data = json.dumps([_room(r, prev) for r in rooms], ensure_ascii=False).replace("</", "<\\/")
    page = f"""<!DOCTYPE html><html lang="en-GB"><head><meta charset="utf-8"><title>{html.escape(title)}</title>
<style>{CSS}</style></head><body>
<header><h1>{html.escape(title)}</h1><span class="sum">{html.escape(head)}</span>
<span id="progress"></span><span id="status"></span></header>
<div class="app"><nav><div class="filters"><button data-f="all">All</button><button data-f="unmarked">Unmarked</button>
<button data-f="bad">Bad</button><button data-f="flagged">Flagged by app</button></div><div id="list"></div></nav>
<section><div class="top"><span class="room" id="room"></span><span class="pill" id="pill"></span>
<span class="notes" id="notes"></span></div><div class="issues" id="issues"></div>
<div class="tabs" id="tabs"></div>
<div id="view"><img id="img" alt=""><span id="badge"></span><span id="zoom"></span></div>
<div class="caption" id="caption"></div>
<div class="mark"><button id="good">Good <kbd>G</kbd></button><button id="bad">Bad <kbd>B</kbd></button>
<textarea id="note" placeholder="Note: what's wrong or right (N to type, Esc to leave)"></textarea>
<div class="prev" id="prev"></div></div>
<div class="keys">Mark <b>Good</b> if you'd use both renders as they are. <kbd>←</kbd> <kbd>→</kbd> rooms ·
<kbd>1</kbd>–<kbd>5</kbd> views · hold <kbd>Space</kbd> for the room before wallpaper, in the same place ·
click to zoom to 100% at that point, scroll to zoom, drag to move, <kbd>Z</kbd> to fit · <kbd>G</kbd> good
(then the next room) · <kbd>B</kbd> bad (then type a note)</div>
<details><summary>Details</summary><pre id="details"></pre></details></section></div>
<script>const ROOMS = {data};</script><script>{JS}</script></body></html>"""
    path = out / "contact-sheet.html"
    path.write_text(page)
    return path
