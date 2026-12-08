"""Review sheet for the prepared library mockups: the Phase 1 contact sheet (scripts/contact_sheet.py), fed from the
local app, with Good/Bad marks and notes saved to scripts/out/library/marks.json (owner, 8 Dec 2026: judging with
marks and notes worked better than fixing by hand).

    make review-library               # every prepared mockup outside the test set, then serves the sheet
    make review-library ARGS="9 35"   # only some

Needs `make dev` running: each mockup's state and review-render QA come from the local API. The images are linked
from data/mockups/<id>/, not copied, so preparing a mockup again updates the sheet.
"""

import json
import sys
import urllib.request
from pathlib import Path

from api.settings import get_settings
from scripts.contact_sheet import write_contact_sheet

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "mockups"
OUT = ROOT / "scripts" / "out" / "library"
API = "http://127.0.0.1:8000"


def api(path: str) -> dict:
    token = get_settings().internal_api_token.get_secret_value()
    req = urllib.request.Request(API + path, headers={"Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.load(r)


def link(mockup_id: int, name: str) -> str | None:
    """The mockup's file linked under OUT for the review server, or None when it isn't there."""
    src = DATA / str(mockup_id) / name
    if not src.is_file():
        return None
    dst = OUT / "rooms" / str(mockup_id) / name
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.unlink(missing_ok=True)
    dst.symlink_to(src)
    return str(dst.relative_to(OUT))


def room(m: dict) -> dict:
    i = m["id"]
    meta_path = DATA / str(i) / "meta.json"
    meta = json.loads(meta_path.read_text()) if meta_path.is_file() else {}
    renders = [
        {
            "kind": r["kind"],
            "design": r["design"],
            "image": link(i, f"preview_{r['kind']}.jpg"),
            "qa": {"ok": r["qa_ok"], "reasons": r["qa"]},
        }
        for r in (m["metrics"] or {}).get("review", [])
    ]
    full = {
        "pattern": link(i, "render_pattern.jpg"),
        "mural": link(i, "render_mural.jpg"),
        "plate": link(i, "plate.png"),
        "original": link(i, "original.png"),
    }
    rec = {
        "room": str(i),
        "notes": ((m["descriptor"] or {}).get("notes") or "") + (" · approved in the app" if m["approved"] else ""),
        "state": m["state"],
        "confidence": m["confidence"] or 0,
        "issues": m["issues"] or [],
        "plate_kind": m["plate_kind"],
        "plate_size": m["plate_size"],
        "metrics": m["metrics"],
        "descriptor": m["descriptor"],
        "original": link(i, "preview_original.jpg"),
        "plate": link(i, "preview_plate.jpg"),
        "checker": link(i, "preview_checker.jpg"),
        "renders": [r for r in renders if r["image"]],
        "full": {k: v for k, v in full.items() if v},
    }
    if meta:
        rec["wall_in"] = [round(meta["wall_w_in"]), round(meta["wall_h_in"])]
    return rec


def main() -> None:
    testset = json.loads((ROOT / "scripts" / "testset_mockups.json").read_text())
    skip = {x["drive_file_id"] for x in testset["mockups"]}
    listed = api("/mockups")["mockups"]
    if sys.argv[1:]:
        ids = [int(a) for a in sys.argv[1:]]
    else:
        ids = sorted(m["id"] for m in listed if m["state"] not in ("new", "preparing"))
    rooms = [room(m) for m in (api(f"/mockups/{i}") for i in ids) if m["drive_file_id"] not in skip or sys.argv[1:]]
    by = {s: sum(r["state"] == s for r in rooms) for s in ("ready", "needs_fix", "excluded", "failed")}
    renders = [x for r in rooms for x in r["renders"]]
    head = (
        f"{len(rooms)} mockups: {by['ready']} ready, {by['needs_fix']} need a fix, {by['excluded']} excluded"
        f"{f', {by["failed"]} failed' if by['failed'] else ''} · {len(renders)} renders, "
        f"{sum(not x['qa']['ok'] for x in renders)} failed QA"
    )
    path = write_contact_sheet(OUT, head, rooms, title="Mockup library review")
    print(f"{head}\nSheet: {path}")


if __name__ == "__main__":
    main()
