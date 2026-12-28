"""The endings of the room photos' alt texts on Shopify ("behind a cream sofa in a living room"), written from what the
photo shows: the room's bare wall (preview_plate.jpg), cut to the Shopify square, never the design on it (CLAUDE.md
non-negotiable 1). The code joins one of the design's short names in front (shopify_text.room_alts).

They used to be written from the description of the whole room, and named what the square cuts out: 6 of 34 did
(docs/reports/shopify-improvements-2026-12-19.md, 1.2).

The default squares, of the whole room and of its close-up, depend only on the room, so each room is described once,
when it's prepared, and keeps the endings with the squares they're for in `descriptor_json["shopify_crops"]`. A
product's image uses one only when its own square is the same. A square moved by hand, or framed before the room's
default changed (once its dog was found, say), is described by itself and kept with the render
(`params_json["shopify_alt_tail"]`).
"""

import json
import logging
import zlib
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from pathlib import Path
from zipfile import BadZipFile

from sqlalchemy import select

from api import limits
from api.db import session
from api.models import Mockup, Render
from api.shopify_text import TAIL_PROMPT, alt_tail, plain_tail
from api.storage import PREVIEW_SIDE, mockup_dir
from engine.ai import AIError
from engine.exports import SHOPIFY, close_up_box, default_crop
from engine.imaging import content_hash, decode
from engine.prep.record import Record
from engine.render.view import WHOLE, view_size, whole_alpha

log = logging.getLogger(__name__)

AT_ONCE = 8  # an ending takes the chat model 18-88 s, and 8 at a time went through without a refusal (19 Dec 2026)
SAME = 0.002  # boxes this close, in shares of the photo, show the same picture
# what reading a room's files raises when one is missing or damaged (meta.json, template.npz, preview_plate.jpg)
UNREADABLE = (OSError, ValueError, KeyError, EOFError, BadZipFile, zlib.error)


def same(a: Iterable[float], b: Iterable[float]) -> bool:
    return all(abs(x - y) <= SAME for x, y in zip(a, b, strict=True))


def default_squares(directory: Path, subjects: list[dict]) -> dict[str, list[float]]:
    """The room's default Shopify squares, of the whole photo and of its close-up, as products.preview frames them."""
    W, H = view_size(json.loads((directory / "meta.json").read_text())["size"], WHOLE, PREVIEW_SIDE)
    alpha = whole_alpha(directory, (W, H))
    keep = [s["box"] for s in subjects]
    x, y, w, h = close_up_box(alpha)
    return {
        "default": list(default_crop(alpha, SHOPIFY, WHOLE, keep)),
        "detail": list(default_crop(alpha, SHOPIFY, (x / W, y / H, w / W, h / H), keep)),
    }


def describe_square(
    ai, directory: Path, box: list[float], room_type: str | None, record_dir: Path | None = None
) -> str:
    """The ending for one square of the room's bare wall, replayed from the mockup's record when asked before."""
    plate = decode((directory / "preview_plate.jpg").read_bytes())
    h, w = plate.shape[:2]
    x0, y0, x1, y1 = (round(v) for v in (box[0] * w, box[1] * h, (box[0] + box[2]) * w, (box[1] + box[3]) * h))
    square = plate[y0:y1, x0:x1]
    record = Record(record_dir or directory / "record")
    # the box is in the key: two squares of a plain wall can look alike to the record's fingerprint
    key = content_hash("alt_tail", TAIL_PROMPT, str(room_type), str([round(v, 3) for v in box]))
    if path := record.get(key, square, ".json"):
        return json.loads(path.read_text())["alt_tail"]
    tail = alt_tail(ai, square, room_type)
    record.put(key, square, ".json", json.dumps({"alt_tail": tail}).encode())
    return tail


def describe_room(ai, directory: Path, descriptor: dict, record: Path | None = None) -> dict[str, dict]:
    """The room's `shopify_crops`: its default squares and their endings, keeping those whose square is unchanged.
    `record`: the mockup's, for a preparation whose files aren't in its folder yet."""
    room_type = (descriptor.get("room") or {}).get("room_type")
    have = descriptor.get("shopify_crops") or {}

    def one(item: tuple[str, list[float]]) -> tuple[str, dict]:
        kind, box = item
        if kind in have and same(have[kind]["box"], box):
            return kind, have[kind]
        return kind, {"box": box, "alt_tail": describe_square(ai, directory, box, room_type, record)}

    with ThreadPoolExecutor(2) as ex:
        return dict(ex.map(one, default_squares(directory, descriptor.get("subjects") or []).items()))


def describe_and_keep(ws: int, ai, data_dir: Path, m: Mockup) -> None:
    """Describe a room's default squares and store them, unless it was prepared again meanwhile."""
    crops = describe_room(ai, mockup_dir(data_dir, m.id), m.descriptor_json or {})
    with session(ws) as db:
        row = db.get(Mockup, m.id, with_for_update=True)
        if row is not None and row.prepared_at == m.prepared_at:
            row.descriptor_json = {**(row.descriptor_json or {}), "shopify_crops": crops}
    m.descriptor_json = {**(m.descriptor_json or {}), "shopify_crops": crops}


def square_of(r: Render) -> list[float] | None:
    """The Shopify square a render shows: as saved once it's in Drive, else as framed now (products.crops_of)."""
    saved = (r.exports_json or {}).get("shopify") or {}
    if saved.get("drive_file_id"):
        return saved["box"]
    params = r.params_json or {}
    return moved_to(r) or (params.get("default_crops") or {}).get("shopify")


def moved_to(r: Render) -> list[float] | None:
    """The square as moved by hand, if it was."""
    return ((r.params_json or {}).get("crops") or {}).get("shopify", {}).get("box")


def known(r: Render, m: Mockup | None) -> str | None:
    """The ending written for exactly this render's square: the room's, or its own."""
    box = square_of(r)
    stored = list(((m.descriptor_json or {}).get("shopify_crops") or {}).values()) if m is not None else []
    own = (r.params_json or {}).get("shopify_alt_tail")
    return next((c["alt_tail"] for c in (*stored, own) if c and box and same(c["box"], box)), None)


def _describe_render(ws: int, ai, data_dir: Path, r: Render, m: Mockup | None) -> str:
    """The ending for a square that isn't its room's, kept with the render. The room alone, not kept, when there's no
    picture to describe: it has left the library since, or its file is damaged. Save again wouldn't change that."""
    if m is None:
        return plain_tail(r.room_type)
    box, room_type = square_of(r), (m.descriptor_json or {}).get("room", {}).get("room_type")
    try:
        tail = describe_square(ai, mockup_dir(data_dir, m.id), box, room_type)
    except UNREADABLE as e:
        log.warning("room %s can't be described (%s: %s)", m.id, type(e).__name__, e)
        return plain_tail(r.room_type)
    with session(ws) as db:
        row = db.get(Render, r.id, with_for_update=True)  # so a square moved by hand this moment isn't lost
        if row is not None and row.mockup_id == m.id:
            row.params_json = row.params_json | {"shopify_alt_tail": {"box": box, "alt_tail": tail}}
    return tail


def _describe_if_readable(ws: int, ai, data_dir: Path, m: Mockup) -> None:
    """describe_and_keep, where a room with a damaged file is left to _describe_render."""
    try:
        describe_and_keep(ws, ai, data_dir, m)
    except UNREADABLE as e:
        log.warning("the Shopify squares of room %s can't be worked out (%s: %s)", m.id, type(e).__name__, e)


def tails(
    ws: int, product_id: int, data_dir: Path, provider: Callable, slots: Iterable[int] | None = None
) -> dict[int, str]:
    """The ending for each of the product's room images (or those in `slots`), by slot. What isn't described yet is
    described now: the room's default squares when it has none or they've changed, else the image's own square.
    `provider` is called only then."""
    with session(ws) as db:
        renders = list(db.scalars(select(Render).where(Render.product_id == product_id).order_by(Render.slot)))
        renders = [r for r in renders if square_of(r) and (slots is None or r.slot in slots)]
        ids = {r.mockup_id for r in renders if r.mockup_id is not None}
        rooms = {m.id: m for m in db.scalars(select(Mockup).where(Mockup.id.in_(ids)))} if ids else {}
    missing = [r for r in renders if known(r, rooms.get(r.mockup_id)) is None]
    if missing:
        ai = provider()
        stale = {r.mockup_id for r in missing if r.mockup_id in rooms and not moved_to(r)}
        with ThreadPoolExecutor(AT_ONCE // 2) as ex:  # two squares each
            list(ex.map(partial(_describe_if_readable, ws, ai, data_dir), [rooms[i] for i in sorted(stale)]))
        left = [r for r in missing if known(r, rooms.get(r.mockup_id)) is None]
        with ThreadPoolExecutor(AT_ONCE) as ex:
            own = dict(ex.map(lambda r: (r.id, _describe_render(ws, ai, data_dir, r, rooms.get(r.mockup_id))), left))
    else:
        own = {}
    return {r.slot: own.get(r.id) or known(r, rooms.get(r.mockup_id)) for r in renders}


def backfill(ws: int, data_dir: Path, provider: Callable) -> int:
    """Describe the workspace's every approved room that has no endings yet (prepared before they existed), so that no
    Save waits for it. Returns how many were done; one that fails is left for later and the run fails at the end, so it
    shows. Once the provider refuses a call for the spending cap or a pause (limits.gate), the rest are left for later
    too, which is no failure."""
    with session(ws) as db:
        rooms = [m for m in db.scalars(select(Mockup).order_by(Mockup.id)) if m.selectable]
    rooms = [m for m in rooms if "shopify_crops" not in (m.descriptor_json or {})]
    if not rooms:
        return 0
    ai, failed, left = provider(), [], []

    def one(m: Mockup) -> None:
        if left:
            left.append(m.number)
            return
        try:
            describe_and_keep(ws, ai, data_dir, m)
        except limits.Stopped as e:
            log.info("the Shopify squares of room %s are left for later (%s)", m.id, e.why)
            left.append(m.number)
        except (AIError, *UNREADABLE) as e:
            log.warning("describing the Shopify squares of room %s failed: %s", m.id, e)
            failed.append(m.number)

    with ThreadPoolExecutor(AT_ONCE // 2) as ex:  # two squares each
        list(ex.map(one, rooms))
    done = len(rooms) - len(failed) - len(left)
    log.info("described the Shopify squares of %d rooms, %d left for later", done, len(left))
    if failed:
        raise AIError(f"couldn't describe the Shopify squares of {len(failed)} of {len(rooms)} rooms: {sorted(failed)}")
    return done
