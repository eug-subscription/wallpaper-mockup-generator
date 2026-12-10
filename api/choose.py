"""Choosing the 10 for a design (HANDOVER §6) from the library's selectable mockups in the design's own folder.

Each mockup's room descriptor (engine/choose.py) is described once from its plate and kept in its descriptor
(`descriptor_json["room"]`) and in its record, so preparing it again replays the answer for free. A room with people
or pets also gets their boxes from SAM 3 (`descriptor_json["subjects"]`), so the default crops keep them whole.
"""

import json
import logging
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.models import Mockup
from api.settings import get_settings
from api.storage import cache_dir, mockup_dir
from engine import choose as ch
from engine.ai import AIError, make_provider
from engine.imaging import decode
from engine.prep.record import Record, RecordedAI, RecordedSegmenter
from engine.prep.segment import SegmentError

log = logging.getLogger(__name__)

# Drive subfolders: a mural design uses only "For murals", a pattern only "For patterns" (owner, 8 Dec 2026)
FOLDERS = {"mural": "For murals/", "pattern": "For patterns/"}
MAX_DESIGN_SIDE = 1024  # the chat model may see the design at most this size (CLAUDE.md non-negotiable 1)
DESCRIBE_AT_ONCE = 4


def ai_provider(meter=None):
    """The configured provider; `meter` records its paid calls (api/costs.py)."""
    s = get_settings()
    return make_provider(
        s.ai_provider,
        kie_api_key=s.kie_api_key.get_secret_value(),
        vision_model=s.ai_vision_model,
        image_model=s.ai_image_model,
        cache_dir=cache_dir(s.data_dir, "ai"),
        meter=meter,
    )


def describe_room(ai, directory: Path) -> dict | None:
    """The room descriptor from the mockup's plate, replayed from its record when asked before."""
    plate = directory / "preview_plate.jpg"
    if not plate.is_file():
        return None
    recorded = RecordedAI(ai, Record(directory / "record"))
    return ch.normalise_room(recorded.describe(decode(plate.read_bytes()), ch.ROOM_PROMPT, ch.ROOM_SCHEMA))


def find_subjects(sam, directory: Path, room: dict) -> list[dict]:
    """Boxes of the room's people and pets (engine/choose.py subject_boxes), from SAM 3 on the plate, replayed from
    the mockup's record when asked before. No call when the room has neither."""
    prompts = ch.subject_prompts(room)
    plate = directory / "preview_plate.jpg"
    if not prompts or not plate.is_file():
        return []
    masks = RecordedSegmenter(sam, Record(directory / "record")).segment_many(decode(plate.read_bytes()), prompts)
    return ch.subject_boxes(masks)


def selectable(db: Session, kind: str) -> list[Mockup]:
    rows = db.scalars(select(Mockup).where(Mockup.name.startswith(FOLDERS[kind])).order_by(Mockup.id))
    return [m for m in rows if m.selectable]


def rooms_of(db: Session, mockups: list[Mockup], ai, data_dir: Path, sam=None) -> dict[int, dict]:
    """Room descriptors for these mockups; the missing ones are described now (a few at a time) and kept. With
    `sam`, the people and pets of rooms that have them but no boxes yet are found too (a call per kind, $0.005)."""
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
    return {m.id: m.descriptor_json["room"] for m in mockups if "room" in (m.descriptor_json or {})}


def choose_for(db: Session, design_image: np.ndarray, kind: str, ai, data_dir: Path, sam=None) -> dict:
    """The design's descriptor and its 10 picks in listing order. `design_image` is the design downscaled to at most
    MAX_DESIGN_SIDE on the long side: the full design never reaches this code."""
    if kind not in FOLDERS:
        raise ValueError(f"kind must be mural or pattern, not {kind!r}")
    if max(design_image.shape[:2]) > MAX_DESIGN_SIDE:
        raise ValueError(f"the design copy must be at most {MAX_DESIGN_SIDE} px on the long side")
    design = ch.normalise_design(ai.describe(design_image, ch.DESIGN_PROMPT.format(kind=kind), ch.DESIGN_SCHEMA), kind)
    design["aspect"] = round(design_image.shape[1] / design_image.shape[0], 3)
    mockups = selectable(db, kind)
    rooms = rooms_of(db, mockups, ai, data_dir, sam)
    ratings = ch.parse_ratings(ai.ask(ch.rate_prompt(design, rooms), ch.RATE_SCHEMA), rooms) if rooms else {}
    aspects = {m.id: (m.width or 1) / (m.height or 1) for m in mockups}
    areas = {}
    for m in mockups:
        if (meta := mockup_dir(data_dir, m.id) / "meta.json").is_file():
            areas[m.id] = ch.area_aspect(json.loads(meta.read_text()))
    return {
        "design": design,
        "folder": FOLDERS[kind].rstrip("/"),
        "rooms": len(rooms),
        "picks": ch.choose(design, rooms, ratings, aspects, areas),
    }


def gaps(db: Session) -> dict:
    """The library-gaps report per folder, from the rooms described so far (no model calls)."""
    out = {}
    for kind, folder in FOLDERS.items():
        mockups = selectable(db, kind)
        rooms = rooms_of(db, mockups, None, Path())
        out[folder.rstrip("/")] = ch.library_gaps(rooms) | {"not_described": len(mockups) - len(rooms)}
    return out
