"""Phase 1 test-set harness (HANDOVER §10, CLAUDE.md "Testing").

Pulls the test set from Drive (the 25 library mockups in scripts/testset_mockups.json, plus the benchmark photos as
rooms, plus the designs), prepares every room with the real services, renders one pattern and one mural on each,
runs QA, and writes scripts/out/testset/contact-sheet.html and results.json. Review with `make review`.

    make testset            # everything (cached calls are reused, so a rerun costs nothing)
    make testset ARGS="m03 m11"   # only some rooms
"""

import json
import logging
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import cv2
import numpy as np

from api.drive import DriveReader, load_service_account
from api.settings import get_settings
from engine import qa
from engine.ai import make_provider
from engine.imaging import decode, resize_long_side
from engine.prep.pipeline import prepare_mockup
from engine.prep.segment import FalSam3
from engine.render import checker_preview, render
from scripts.contact_sheet import testset_head, write_contact_sheet

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "scripts" / "out" / "testset"
CACHE = ROOT / "scripts" / "out" / "cache"
PREVIEW_SIDE = 1600
WORKERS = 3  # 4K rooms need about 2-3 GB each while preparing
PRICE = {"chat": 0.001, "task_4K": 0.045, "sam3": 0.005}  # US$ estimates (HANDOVER §12)


def em_code(name: str) -> str | None:
    m = re.search(r"EM\d+", name)
    return m.group(0) if m else None


def fetch(drive: DriveReader, file_id: str, name: str) -> np.ndarray:
    path = CACHE / "drive" / f"{file_id}{Path(name).suffix.lower() or '.img'}"
    if not path.is_file():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(drive.download(file_id))
    return decode(path.read_bytes())


def save_preview(img: np.ndarray, path: Path) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(path), resize_long_side(img, PREVIEW_SIDE), [cv2.IMWRITE_JPEG_QUALITY, 85])
    return str(path.relative_to(OUT))


def save_full(img: np.ndarray, path: Path) -> str:
    """Full resolution, for zooming to 100% on the review page."""
    path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(path), img, [cv2.IMWRITE_JPEG_QUALITY, 90])
    return str(path.relative_to(OUT))


def collect(drive: DriveReader, folder_id: str):
    """Rooms (library mockups + benchmark photos) and designs (patterns, murals)."""
    files = drive.list_files(folder_id)
    designs = []
    for f in files:
        folder = f["path"].split("/")[0]
        if folder in ("Patterns", "Murals") and f["mimeType"].startswith("image/"):
            kind = "pattern" if folder == "Patterns" else "mural"
            designs.append({"id": f["id"], "name": f["path"].split("/")[-1], "kind": kind, "em": em_code(f["path"])})
    rooms = []
    for m in json.loads((ROOT / "scripts" / "testset_mockups.json").read_text())["mockups"]:
        rooms.append(
            {
                "room": f"m{m['n']:02d}",
                "file_id": m["drive_file_id"],
                "name": m["name"],
                "group": m["group"],
                "notes": m["notes"],
            }
        )
    for f in files:
        if f["path"].startswith("Benchmarks/") and f["mimeType"].startswith("image/"):
            em = em_code(f["path"])
            rooms.append(
                {
                    "room": f"b-{em or f['id'][:6]}",
                    "file_id": f["id"],
                    "name": f["path"].split("/")[-1],
                    "group": "benchmark",
                    "notes": "ChatGPT result as the room: its wallpaper is cleaned off, then the same design is placed",
                    "em": em,
                }
            )
    return rooms, designs


def pick_designs(room: dict, index: int, designs: list[dict]) -> list[dict]:
    patterns = [d for d in designs if d["kind"] == "pattern"]
    murals = [d for d in designs if d["kind"] == "mural"]
    chosen = {}
    if room.get("em"):
        match = next((d for d in designs if d["em"] == room["em"]), None)
        if match:
            chosen[match["kind"]] = match
    if "pattern" not in chosen and patterns:
        chosen["pattern"] = patterns[index % len(patterns)]
    if "mural" not in chosen and murals:
        chosen["mural"] = murals[index % len(murals)]
    return [chosen[k] for k in ("pattern", "mural") if k in chosen]


def run_room(room, index, drive, ai, sam, designs, design_imgs):
    d = OUT / "rooms" / room["room"]
    t0 = time.perf_counter()
    original = fetch(drive, room["file_id"], room["name"])
    rec = dict(room, size=[original.shape[1], original.shape[0]])
    rec["original"] = save_preview(original, d / "original.jpg")
    if room["group"] == "benchmark":
        rec["benchmark"] = rec["original"]
    try:
        p = prepare_mockup(original, sam, ai=ai, upscale=True)
    except Exception as e:  # noqa: BLE001 - one bad room must not stop the run
        logging.exception("prepare failed for %s", room["room"])
        rec.update(state="error", confidence=0.0, issues=[f"error: {type(e).__name__}: {e}"], renders=[])
        return rec
    rec["prepare_s"] = round(time.perf_counter() - t0, 1)
    rec.update(state=p.state, confidence=p.confidence, issues=p.issues, metrics=p.metrics, descriptor=p.descriptor)
    rec["renders"] = []
    if p.template is None:
        return rec
    tpl = p.template
    rec["plate_kind"] = tpl.plate_kind
    rec["plate_size"] = list(tpl.size)
    rec["px_per_in"] = round(tpl.px_per_in, 2)
    rec["wall_in"] = [round(tpl.wall_w_in), round(tpl.wall_h_in)]
    rec["plate"] = save_preview(p.plate, d / "plate.jpg")
    rec["full"] = {"plate": save_full(p.plate, d / "full" / "plate.jpg")}
    rec["checker"] = save_preview(checker_preview(p.plate, tpl), d / "checker.jpg")
    for design in pick_designs(room, index, designs):
        t1 = time.perf_counter()
        r = render(p.plate, tpl, design_imgs[design["id"]], design["kind"])
        result = qa.check(p.plate, tpl, r, design["kind"])
        rec["renders"].append(
            {
                "kind": design["kind"],
                "design": design["name"],
                "matches_benchmark": bool(room.get("em") and room["em"] == design["em"]),
                "image": save_preview(r.image, d / f"render_{design['kind']}.jpg"),
                "full": save_full(r.image, d / "full" / f"render_{design['kind']}.jpg"),
                "placement": r.placement,
                "qa": result,
                "render_s": round(time.perf_counter() - t1, 1),
            }
        )
        rec["full"][design["kind"]] = rec["renders"][-1]["full"]
    rec["total_s"] = round(time.perf_counter() - t0, 1)
    return rec


def main(argv: list[str]) -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(filename=OUT / "run.log", level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    s = get_settings()
    if not s.testset_folder_id:
        print("TESTSET_FOLDER_ID is not set in .env", file=sys.stderr)
        return 2
    drive = DriveReader(load_service_account(s))
    ai = make_provider(
        s.ai_provider,
        kie_api_key=s.kie_api_key.get_secret_value(),
        vision_model=s.ai_vision_model,
        image_model=s.ai_image_model,
        cache_dir=CACHE / "ai",
    )
    sam = FalSam3(s.fal_key.get_secret_value(), cache_dir=CACHE / "sam3")

    rooms, designs = collect(drive, s.testset_folder_id)
    if argv:
        rooms = [r for r in rooms if r["room"] in argv]
    design_imgs = {d["id"]: fetch(drive, d["id"], d["name"]) for d in designs}
    print(f"{len(rooms)} rooms, {len(designs)} designs; preparing {WORKERS} at a time")

    results_path = OUT / "results.json"
    previous = {r["room"]: r for r in json.loads(results_path.read_text())["rooms"]} if results_path.is_file() else {}
    t0 = time.perf_counter()
    done = []
    with ThreadPoolExecutor(WORKERS) as ex:
        futures = {ex.submit(run_room, r, i, drive, ai, sam, designs, design_imgs): r for i, r in enumerate(rooms)}
        for f in as_completed(futures):
            rec = f.result()
            done.append(rec)
            qa_txt = " ".join(
                f"{x['kind']}:{'ok' if x['qa']['ok'] else ','.join(x['qa']['reasons'])}" for x in rec["renders"]
            )
            print(f"  {rec['room']:9} {rec['state']:9} {rec['confidence']:.2f}  {', '.join(rec['issues'])}  {qa_txt}")

    merged = {**previous, **{r["room"]: r for r in done}}
    calls = dict(ai.stats) | dict(sam.stats)
    cost = round(sum(PRICE.get(k, 0) * n for k, n in calls.items()), 2)
    summary = {
        "rooms": len(merged),
        "by_state": {
            st: sum(r["state"] == st for r in merged.values()) for st in ("ready", "needs_fix", "excluded", "error")
        },
        "renders": sum(len(r["renders"]) for r in merged.values()),
        "qa_failed": sum(not x["qa"]["ok"] for r in merged.values() for x in r["renders"]),
        "this_run": {"rooms": len(done), "seconds": round(time.perf_counter() - t0), "calls": calls, "cost_usd": cost},
    }
    ordered = sorted(merged.values(), key=lambda r: (r["group"] == "benchmark", r["room"]))
    results_path.write_text(json.dumps({"summary": summary, "rooms": ordered}, indent=1))
    write_contact_sheet(OUT, testset_head(summary), ordered)
    print(json.dumps(summary, indent=1))
    print(f"Contact sheet: {OUT / 'contact-sheet.html'}   Review with marks: make review")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
