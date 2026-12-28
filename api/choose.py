"""Choosing the 10 for a design (HANDOVER §6) from the library's selectable mockups in the design's own folder and
"Universal".

Each mockup's room descriptor (engine/choose.py) is described once from its plate and kept in its descriptor
(`descriptor_json["room"]`) and in its record, so preparing it again replays the answer for free. A room with people
or pets also gets their boxes from SAM 3 (`descriptor_json["subjects"]`), so the default crops keep them whole.
"""

import json
import logging
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from sqlalchemy import ColumnElement, func, or_, select
from sqlalchemy.orm import Session

from api.models import Mockup, Product, Render
from api.settings import get_settings
from api.storage import cache_dir, mockup_dir
from engine import choose as ch
from engine.ai import AIError, make_provider
from engine.imaging import decode
from engine.prep.record import Record, RecordedAI, RecordedSegmenter
from engine.prep.segment import SegmentError

log = logging.getLogger(__name__)

# Drive subfolders: a mural design uses "For murals", a pattern "For patterns" (owner, 8 Dec 2026), and both use
# "Universal" (owner, 16 Dec 2026). Matched whatever the capitals, as web/lib/display.ts does.
FOLDERS = {"mural": "For murals/", "pattern": "For patterns/"}
UNIVERSAL = "Universal/"
MAX_DESIGN_SIDE = 1024  # the chat model may see the design at most this size (CLAUDE.md non-negotiable 1)
DESCRIBE_AT_ONCE = 4
RECENT_PRODUCTS = 20  # the gaps report counts the next best in a folder's latest products


def ai_provider(ws: int, meter=None, models: str = "", allow=None):
    """The configured provider, with the workspace's own saved answers; `meter` records its paid calls (api/costs.py)
    and `allow` may stop them (api/limits.py). `models`: the chat models to try in order instead of the vision
    models."""
    s = get_settings()
    return make_provider(
        s.ai_provider,
        kie_api_key=s.kie_api_key.get_secret_value(),
        vision_model=models or s.ai_vision_model,
        image_model=s.ai_image_model,
        cache_dir=cache_dir(s.data_dir, ws, "ai"),
        meter=meter,
        allow=allow,
    )


def describe_room(ai, directory: Path, record: Path | None = None) -> dict | None:
    """The room descriptor from the mockup's plate, replayed from its record when asked before. `record`: where that is,
    for a plate that isn't in the mockup's folder yet."""
    plate = directory / "preview_plate.jpg"
    if not plate.is_file():
        return None
    recorded = RecordedAI(ai, Record(record or directory / "record"))
    return ch.normalise_room(recorded.describe(decode(plate.read_bytes()), ch.ROOM_PROMPT, ch.ROOM_SCHEMA))


def find_subjects(sam, directory: Path, room: dict, record: Path | None = None) -> list[dict]:
    """Boxes of the room's people and pets (engine/choose.py subject_boxes), from SAM 3 on the plate, replayed from
    the mockup's record when asked before (`record` as in describe_room). No call when the room has neither."""
    prompts = ch.subject_prompts(room)
    plate = directory / "preview_plate.jpg"
    if not prompts or not plate.is_file():
        return []
    recorded = RecordedSegmenter(sam, Record(record or directory / "record"))
    masks = recorded.segment_many(decode(plate.read_bytes()), prompts)
    return ch.subject_boxes(masks)


def used_for(kind: str) -> ColumnElement[bool]:
    """The mockups this kind of design uses: its own folder's and the universal ones."""
    name = func.lower(Mockup.name)
    return or_(name.startswith(FOLDERS[kind].lower()), name.startswith(UNIVERSAL.lower()))


def kinds_of(name: str) -> tuple[str, ...]:
    """The kinds of design a mockup is used for, by its Drive folder. A universal one's pattern comes first, for the
    library card: a wrong wall size shows on a pattern's repeat, but not on a mural, which is scaled to the wall."""
    name = name.lower()
    if name.startswith(UNIVERSAL.lower()):
        return ("pattern", "mural")
    return tuple(kind for kind, folder in FOLDERS.items() if name.startswith(folder.lower()))


def selectable(db: Session, kind: str) -> list[Mockup]:
    rows = db.scalars(select(Mockup).where(used_for(kind)).order_by(Mockup.id))
    return [m for m in rows if m.selectable]


def rooms_of(db: Session, mockups: list[Mockup], ai, data_dir: Path, sam=None) -> dict[int, dict]:
    """Room descriptors for these mockups, by number; the missing ones are described now (a few at a time) and kept.
    With `sam`, the people and pets of rooms that have them but no boxes yet are found too (a call per kind, $0.005)."""
    missing = [m for m in mockups if "room" not in (m.descriptor_json or {})]
    if missing and ai is not None:

        def one(m: Mockup):
            try:
                return describe_room(ai, mockup_dir(data_dir, m.id))
            except AIError:
                log.exception("room description failed for mockup %s", m.id)
                return None

        with ThreadPoolExecutor(DESCRIBE_AT_ONCE) as ex:
            for m, room in zip(missing, ex.map(one, missing), strict=True):
                if room is not None:
                    m.descriptor_json = {**(m.descriptor_json or {}), "room": room}
        db.commit()
    unboxed = [m for m in mockups if "room" in (m.descriptor_json or {}) and "subjects" not in m.descriptor_json]
    if unboxed and sam is not None:
        for m in unboxed:
            try:
                subjects = find_subjects(sam, mockup_dir(data_dir, m.id), m.descriptor_json["room"])
            except SegmentError:  # without boxes the crops are as before; tried again next time
                log.exception("finding people and pets failed for mockup %s", m.id)
                continue
            m.descriptor_json = {**m.descriptor_json, "subjects": subjects}
        db.commit()
    return {m.number: m.descriptor_json["room"] for m in mockups if "room" in (m.descriptor_json or {})}


def choose_for(db: Session, design_image: np.ndarray, kind: str, ai, data_dir: Path, sam=None) -> dict:
    """The design's descriptor and its 10 picks in listing order. `design_image` is the design downscaled to at most
    MAX_DESIGN_SIDE on the long side: the full design never reaches this code. Rooms go by their number, to the model
    too, as its reasons are shown: `mockup_id` and `alternatives` in the picks are numbers."""
    if kind not in FOLDERS:
        raise ValueError(f"kind must be mural or pattern, not {kind!r}")
    if max(design_image.shape[:2]) > MAX_DESIGN_SIDE:
        raise ValueError(f"the design copy must be at most {MAX_DESIGN_SIDE} px on the long side")
    design = ch.normalise_design(ai.describe(design_image, ch.DESIGN_PROMPT.format(kind=kind), ch.DESIGN_SCHEMA), kind)
    design["aspect"] = round(design_image.shape[1] / design_image.shape[0], 3)
    mockups = selectable(db, kind)
    rooms = rooms_of(db, mockups, ai, data_dir, sam)
    ratings = ch.parse_ratings(ai.ask(ch.rate_prompt(design, rooms), ch.RATE_SCHEMA), rooms) if rooms else {}
    aspects = {m.number: (m.width or 1) / (m.height or 1) for m in mockups}
    areas = {}
    for m in mockups:
        if (meta := mockup_dir(data_dir, m.id) / "meta.json").is_file():
            areas[m.number] = ch.area_aspect(json.loads(meta.read_text()))
    return {
        "design": design,
        "folder": FOLDERS[kind].rstrip("/"),
        "rooms": len(rooms),
        "picks": ch.choose(design, rooms, ratings, aspects, areas),
    }


def gaps(db: Session) -> dict:
    """The library-gaps report per folder, from the rooms described so far (no model calls). `rows` is the Library's
    Gaps table: what a set of 10 needs against the approved rooms that have it, and in how many of the folder's
    latest products those slots got the next best room or none. Also the folder's photos still to review or prepare.
    Universal mockups count in both folders.
    """
    out = {}
    for kind, folder in FOLDERS.items():
        mockups = selectable(db, kind)
        rooms = rooms_of(db, mockups, None, Path())
        report = ch.library_gaps(rooms)
        recent = recent_gaps(db, kind)
        in_folder = list(db.scalars(select(Mockup).where(used_for(kind), Mockup.in_drive)))
        out[folder.rstrip("/")] = report | {
            "not_described": len(mockups) - len(rooms),
            "to_review": sum(m.state == "needs_fix" or (m.state == "ready" and not m.approved_at) for m in in_folder),
            "not_prepared": sum(m.state == "new" for m in in_folder),
            "products": len(recent),
            "rows": gap_rows(report["counts"], recent),
        }
    return out


def recent_gaps(db: Session, kind: str) -> list[list[dict]]:
    """The gap slots of the folder's latest products that got their picks."""
    picked = select(Render.id).where(Render.product_id == Product.id).exists()
    q = select(Product.gaps_json).where(Product.kind == kind, picked).order_by(Product.id.desc())
    return [g or [] for g in db.scalars(q.limit(RECENT_PRODUCTS))]


def gap_rows(counts: dict, recent: list[list[dict]]) -> list[dict]:
    """One row per need: its slots, the approved rooms that have it (None for themed rooms: that depends on the
    design), how many a set needs, and how many of the recent products were short there."""
    slots_of: dict[str, list[int]] = {}
    for n, need, _ in ch.SLOTS:
        slots_of.setdefault("wide" if need == "wide_other" else need, []).append(n)

    def short_in(slots: list[int]) -> int:
        return sum(any(g["slot"] in slots for g in p) for p in recent)

    empty = sum(any(g.get("empty") for g in p) for p in recent)
    rows = [{"need": "rooms", "slots": [], "have": counts["rooms"], "needs": len(ch.SLOTS), "products_short": empty}]
    for need, slots in slots_of.items():
        have, needs = counts.get(need), ch.NEEDS.get(need)
        rows.append({"need": need, "slots": slots, "have": have, "needs": needs, "products_short": short_in(slots)})
    rows.append({"need": "kids", "slots": [], "have": counts["kids"], "needs": 1, "products_short": None})
    return rows
