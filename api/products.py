"""Products (HANDOVER §7, Phase 4): a design's set of 10, from upload to Save.

New product -> select (the design described from a copy at most 1024 px, the 10 picked: api/choose.py) -> each slot
rendered at 1600 px for the review grid, with QA -> review (approve, reject, swap, move the mural, pattern scale,
Etsy shape and crops) -> Save: each approved render is rendered again at export size, crop by crop, from the design
file itself, then uploaded to Drive (api/drive_write.py). Nothing reaches Drive before Save (CLAUDE.md
non-negotiable 3), and only Ready, approved mockups are ever rendered (non-negotiable 4): checked again at each render
and at Save, which also sends back to review an image whose room was prepared again after it was made.

Used by the API (create, review actions) and the worker (select, render and save jobs). Functions take internal ids and
the workspace's session, or for the worker's own its workspace (`ws`); what goes to the browser has numbers instead
(api/models.py Numbered), in file names too.
"""

import io
import json
import logging
import os
import re
from collections.abc import Callable
from datetime import UTC
from math import ceil
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image
from sqlalchemy import select
from sqlalchemy.orm import Session

from api import alt_tails, choose, shopify_draft, shopify_text
from api.db import by_number, get_setting, session, tag_of
from api.drive_write import DriveWriteError, DriveWriter, decrypt
from api.models import AuditLog, DriveConnection, Mockup, Product, Render, now
from api.settings import get_settings
from api.storage import (
    PREVIEW_SIDE,
    design_dir,
    export_dir,
    guide_template,
    mockup_dir,
    render_dir,
    scratch,
    without_folders,
)
from engine import qa
from engine.exports import (
    ETSY_SHAPES,
    ETSY_SQUARE,
    FORMATS,
    SHOPIFY,
    ExportSpec,
    close_up_box,
    default_crop,
    encode_for,
    encode_webp,
    etsy_spec,
    export_name,
    fit_box,
    shape_of,
)
from engine.guide import measure_guide
from engine.imaging import decode, resize_long_side
from engine.render import render
from engine.render.view import WHOLE, load_view, view_size

log = logging.getLogger(__name__)

KINDS = ("mural", "pattern")
DESIGN_SUFFIXES = {".jpg": ".jpg", ".jpeg": ".jpg", ".png": ".png", ".webp": ".webp"}
MAX_DESIGN_BYTES = 200 * 1024 * 1024
# New product can turn the design in quarter turns (owner, 10 Dec 2026). The file stays as uploaded and the turn is
# applied as it's read: a quarter turn moves pixels without resampling them.
ROTATIONS = {0: None, 90: cv2.ROTATE_90_CLOCKWISE, 180: cv2.ROTATE_180, 270: cv2.ROTATE_90_COUNTERCLOCKWISE}
# Resolution warning (HANDOVER §2.2, §7.2), as web/lib/units.ts. It warns when a typical room of the design's folder
# would enlarge the design, and notes close-ups enlarged more than 1.5× (owner, 9 Dec 2026). Measured on the
# approved rooms at Etsy export size (9 Dec 2026), at the wall's nearest point:
# - patterns (6 rooms): a wide shot shows a median 32 px per inch of wall, a close-up 64 (64 / 1.5 = 43);
# - murals (16 rooms): 16.5 and 40. A mural is stretched to cover each room's wallpaper area, so it's sized as if
#   covering a typical area of about 128 × 100 in.
PATTERN_ROOM_PPI = 32
PATTERN_CLOSE_UP_PPI = 43
MURAL_WALL_IN = (128.0, 100.0)
MURAL_ROOM_PPI = 17
MURAL_CLOSE_UP_PPI = 26
# A render whose exports enlarge the design more than this is marked "Soft" (owner, 10 Dec 2026), the close-up rule
# above applied to each render. On the local products (10 Dec 2026), patterns are at most 0.6×; murals 0.6–1.7×
# in room shots and up to 2.5× in close-ups, so the mark lands on a few mural close-ups and the odd room shot.
SOFT_ENLARGEMENT = 1.5
SWAP_CHOICES = 5
# A product's slots can change in review and after Save, all but the images in Drive (owner, 10 Dec 2026)
EDITABLE = ("rendering", "review", "saved")
BUSY = ("queued", "rendering")
# as the browser asks for them, with numbers: a slot's preview or full size; a candidate room's preview in Swap
PREVIEW_NAME = re.compile(r"^(?:(\d{1,9})-(v\d+(?:-full)?)|try-(\d{1,9})-(\d{1,9})-([a-z0-9.]+))\.jpg$")
DESIGN_PREVIEW = "preview.jpg"  # in designs/<id>/, beside the design as uploaded
DESIGN_THUMB = "thumb.jpg"  # the same, smaller, for the Products list and grid
THUMB_SIDE = 640  # a grid card is about 290 px wide, so this is sharp at 2x
FOLDER_DASH = " – "  # `SKU – Design name` (decision 2)
# The "How to measure your wall" image, one per shop, numbered after the 10 slots (owner, 17 Dec 2026)
GUIDE_NAME = "11-how-to-measure"
GUIDE_SPECS = {"etsy": ETSY_SQUARE, "shopify": SHOPIFY}
GUIDE_PREVIEW_SIDE = 1200
# The design on its own, for Shopify's second image and Drive (owner, 19 Dec 2026): always WebP, 2048 px on the long
# side like the other Shopify images, never enlarged
DESIGN_EXPORT = "00-design.webp"
DESIGN_SIDE = 2048
# why a slot's room can't be used as it was reviewed (room_change), worded to follow "the room" or "slot 3's room"
ROOM_GONE = "was removed from the library"
ROOM_UNAPPROVED = "isn't approved in the library now"
ROOM_PREPARED = "was prepared again"


class ProductError(Exception):
    """A request that can't be done in the product's current state; the message is shown to the user."""


CLEARED = "this product's images and design file were cleared from the app after 30 days, so it can't change"


def _not_cleared(p: Product) -> None:
    if p.cleared_at is not None:
        raise ProductError(CLEARED)


def audit(db: Session, user: str, action: str, entity: str, entity_id: int | None, **data: Any) -> None:
    db.add(AuditLog(user_email=user or "admin", action=action, entity=entity, entity_id=entity_id, data_json=data))


# --- New product -------------------------------------------------------------------------------------------------


def resolution(kind: str, width: int, height: int, repeat_in: float) -> dict:
    """Design pixels per inch at its size on the wall (a mural: on a typical mural wall), with a warning when renders
    would look soft, worded in the file's own pixels against the size needed (owner, 9 Dec 2026)."""
    if kind == "pattern":
        px, side, inches, low, close = width, "wide", repeat_in, PATTERN_ROOM_PPI, PATTERN_CLOSE_UP_PPI
    else:  # the mural's height when it covers a typical wall, as place_mural sizes it
        inches = max(MURAL_WALL_IN[1], MURAL_WALL_IN[0] * height / width)
        px, side, low, close = height, "high", MURAL_ROOM_PPI, MURAL_CLOSE_UP_PPI
    ppi = px / inches
    warning = level = None  # level: "soft" or "close_ups", for the product page's short label
    if ppi < low:
        needs = "this repeat needs" if kind == "pattern" else "a mural needs"
        warning = f"Renders will look soft: the design is {px} px {side}, and {needs} at least {ceil(low * inches)} px."
        level = "soft"
    elif ppi < close:
        warning = (
            f"Close-ups will look a little soft (room shots are fine): the design is {px} px {side}; "
            f"{ceil(close * inches)} px keeps them sharp."
        )
        level = "close_ups"
    return {"ppi": round(ppi, 1), "warning": warning, "level": level}


def _names(sku: str, name: str) -> tuple[str, str]:
    """The SKU and design name, trimmed and checked: together they name the Drive folder."""
    sku, name = sku.strip(), name.strip()
    if not sku or not name:
        raise ProductError("SKU and name are both needed")
    if len(sku) > 64 or len(name) > 300:
        raise ProductError("the SKU can be up to 64 characters and the name up to 300")
    return sku, name


def create_product(
    db: Session,
    data: bytes,
    filename: str,
    kind: str,
    sku: str,
    name: str,
    repeat_in: float | None,
    user: str,
    data_dir: Path,
    rotation: int = 0,
) -> Product:
    """Store the design as uploaded and record the product, with its turn (degrees clockwise). The caller commits,
    then queues the select job."""
    if kind not in KINDS:
        raise ProductError("choose pattern or mural")
    if rotation not in ROTATIONS:
        raise ProductError("the design can only be turned by 90, 180 or 270 degrees")
    sku, name = _names(sku, name)
    if len(data) > MAX_DESIGN_BYTES:
        raise ProductError(f"the design is over {MAX_DESIGN_BYTES // 2**20} MB")
    suffix = DESIGN_SUFFIXES.get(Path(filename).suffix.lower())
    if suffix is None:
        raise ProductError("the design must be a JPG, PNG or WebP file")
    try:
        image = read_design(data)
    except ValueError as e:
        raise ProductError("the design file can't be read as an image") from e
    if repeat_in is not None and not 2 <= repeat_in <= 200:
        raise ProductError("the repeat width must be between 2 and 200 inches")
    h, w = image.shape[:2]
    if rotation % 180:
        w, h = h, w
    p = Product(
        sku=sku,
        name=name,
        kind=kind,
        repeat_in=repeat_in if kind == "pattern" else None,
        design_file="",
        design_w=w,
        design_h=h,
        rotation=rotation,
        status="selecting",
        created_by=user,
    )
    db.add(p)
    db.flush()
    folder = design_dir(data_dir, p.id)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"design{suffix}").write_bytes(data)  # untouched: renders resample from this file
    p.design_file = str((folder / f"design{suffix}").relative_to(data_dir))
    audit(db, user, "product.create", "product", p.id, sku=sku, name=name, kind=kind, size=[w, h], rotation=rotation)
    return p


# a file's EXIF orientation (2–8) as the flips and quarter turns that show it upright, as a browser does
EXIF_TURNS = {
    2: lambda a: a[:, ::-1],
    3: lambda a: a[::-1, ::-1],
    4: lambda a: a[::-1],
    5: lambda a: a.swapaxes(0, 1),
    6: lambda a: cv2.rotate(a, cv2.ROTATE_90_CLOCKWISE),
    7: lambda a: a.swapaxes(0, 1)[::-1, ::-1],
    8: lambda a: cv2.rotate(a, cv2.ROTATE_90_COUNTERCLOCKWISE),
}


def read_design(data: bytes) -> np.ndarray:
    """A design file's pixels as 8-bit BGR, as a browser shows the file (11 Dec 2026, codebase review P4, P5): a 16-bit
    PNG brought to 8 bits (every step after assumes 8, so its renders came out white or garbled), grey as colour,
    transparency over white, and the file's EXIF orientation applied (OpenCV ignores it when reading a file as it is,
    so renders used a phone photo unturned while New product showed and measured it turned). Only flips and quarter
    turns, as the browser makes them (non-negotiable 1). Raises ValueError for a file that isn't an image."""
    img = decode(data, cv2.IMREAD_UNCHANGED)
    if img.dtype == np.uint16:
        img = cv2.convertScaleAbs(img, alpha=1 / 257)
    if img.ndim == 2:
        img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
    elif img.shape[2] == 4:
        a = img[..., 3:].astype(np.float32) / 255
        img = (img[..., :3] * a + 255 * (1 - a)).astype(np.uint8)
    turn = EXIF_TURNS.get(_orientation(data))
    return img if turn is None else np.ascontiguousarray(turn(img))


def _orientation(data: bytes) -> int:
    """The file's EXIF orientation, read from its header only (Pillow's getexif would decode a PNG's pixels to look
    further). 1, shown as stored, when there's none or it can't be read."""
    try:
        raw = Image.open(io.BytesIO(data)).info.get("exif")
        if not raw:
            return 1
        exif = Image.Exif()
        exif.load(raw)
        return int(exif.get(0x0112, 1))
    except Exception:
        return 1


def load_design(data_dir: Path, p: Product) -> np.ndarray:
    """The design as 8-bit BGR, as the browser shows the file (read_design), turned as chosen on New product."""
    path = Path(data_dir) / p.design_file
    if not path.is_file():
        raise ProductError("the design file is missing")
    try:
        img = read_design(path.read_bytes())
    except ValueError as e:
        raise ProductError("the design file can't be read as an image") from e
    turn = ROTATIONS[p.rotation]
    return img if turn is None else cv2.rotate(img, turn)


def design_preview(db: Session, data_dir: Path, product_id: int) -> Path:
    """The design at most 1024 px on the long side, for the product page (display only). Selection writes it from
    the chat model's copy; a product made before that gets one on first request."""
    p = _product(db, product_id)
    path = design_dir(data_dir, p.id) / DESIGN_PREVIEW
    if not path.is_file():
        _write_preview(path, resize_long_side(load_design(data_dir, p), choose.MAX_DESIGN_SIDE))
    return path


def design_thumb(db: Session, data_dir: Path, product_id: int) -> Path:
    """The design at most 640 px on the long side, for the Products page; made once, from the preview."""
    path = design_dir(data_dir, product_id) / DESIGN_THUMB
    if not path.is_file():
        preview = cv2.imread(str(design_preview(db, data_dir, product_id)))
        _write_preview(path, resize_long_side(preview, THUMB_SIDE), quality=82)
    return path


def has_guides(p: Product) -> bool:
    """New products only (owner, 17 Dec 2026): one whose Drive folder was made before the guides existed never gets
    them. Save exports the guides before it makes the folder, so from then on guides_json tells the two apart."""
    return bool(p.guides_json) or not (p.drive_json or {}).get("folder_id")


def _guide(db: Session, p: Product, template: Path, design: np.ndarray, side: int) -> np.ndarray:
    return measure_guide(template, design, p.kind, p.repeat_in or float(get_setting(db, "pattern_repeat_in")), side)


def guide_preview(db: Session, data_dir: Path, product_id: int, platform: str) -> Path:
    """A shop's measuring guide for the product page, made on first request from the design's preview."""
    p = _product(db, product_id)
    _not_cleared(p)
    template = guide_template(data_dir, p.workspace_id, platform)
    if template is None:
        raise LookupError("this shop has no measuring guide")
    path = render_dir(data_dir, product_id) / f"guide-{platform}.jpg"
    if not path.is_file():
        design = cv2.imread(str(design_preview(db, data_dir, product_id)))
        path.parent.mkdir(parents=True, exist_ok=True)
        _write_preview(path, _guide(db, p, template, design, GUIDE_PREVIEW_SIDE), quality=85)
    return path


def _write_preview(path: Path, image: np.ndarray, quality: int = 90) -> None:
    tmp = scratch(path)  # written whole, then renamed, so a reader never sees half a file
    cv2.imwrite(str(tmp), image, [cv2.IMWRITE_JPEG_QUALITY, quality])
    tmp.replace(path)


def select_product(ws: int, product_id: int, ai, data_dir: Path, sam=None) -> list[tuple[int, int]]:
    """Describe the design from a copy at most 1024 px, pick the 10 and record a render per slot. Returns the
    (render id, version) pairs to render; the caller queues them."""
    with session(ws) as db:
        p = db.get(Product, product_id)
        if p is None or p.status != "selecting":
            return []
        copy = resize_long_side(load_design(data_dir, p), choose.MAX_DESIGN_SIDE)
        _write_preview(design_dir(data_dir, p.id) / DESIGN_PREVIEW, copy)
        result = choose.choose_for(db, copy, p.kind, ai, data_dir, sam)
        p.design_json = result["design"] | {"folder": result["folder"], "rooms": result["rooms"]}
        repeat = p.repeat_in or float(get_setting(db, "pattern_repeat_in"))
        renders = []
        ids = {number: mid for number, mid in db.execute(select(Mockup.number, Mockup.id))}  # the picks go by number
        for k in result["picks"]:
            r = Render(
                product_id=p.id,
                slot=k["slot"],
                need=k["need"],
                label=k["label"],
                mockup_id=ids.get(k["mockup_id"]),  # None too for one gone from Drive this minute: its render says so
                room_type=k["room_type"],
                crop=k["crop"],
                gap=k["gap"],
                reason=(k["reason"] or "")[:1000],  # the column's size: Postgres refused a longer one, failing the pick
                score=k["score"],
                alternatives_json=[ids[n] for n in k.get("alternatives", []) if n in ids],
                status="queued" if k["mockup_id"] else "empty",
                params_json={"repeat_in": repeat} if p.kind == "pattern" else {},
            )
            db.add(r)
            renders.append(r)
        p.gaps_json = [
            {"slot": k["slot"], "label": k["label"], "empty": k["mockup_id"] is None}
            for k in result["picks"]
            if k["gap"]
        ]
        p.status = "rendering" if any(r.status == "queued" for r in renders) else "review"
        db.flush()
        return [(r.id, r.version) for r in renders if r.status == "queued"]


# --- Rendering ---------------------------------------------------------------------------------------------------


def _size_in(kind: str, params: dict) -> tuple[float, float] | None:
    return (params["repeat_in"], params["repeat_in"]) if kind == "pattern" else None


def _offsets(kind: str, params: dict) -> dict:
    if kind != "mural" or "offset_x_in" not in params:
        return {}
    return {"offset_in": params["offset_x_in"], "offset_y_in": params["offset_y_in"]}


def _clamp_offsets(tpl, design: np.ndarray, params: dict) -> dict:
    """Keep a moved mural covering the wallpaper area: it can slide only as far as its spare artwork allows."""
    if "offset_x_in" not in params:
        return params
    x0, y0, x1, y1 = tpl.strip_area()
    aw, ah = x1 - x0, y1 - y0
    dh, dw = design.shape[:2]
    mh = max(ah, aw * dh / dw)
    mw = mh * dw / dh
    clamp = lambda v, spare: min(max(v, -spare), 0.0) if spare > 0 else -spare / 2  # noqa: E731
    return params | {
        "offset_x_in": round(clamp(params["offset_x_in"], mw - aw), 2),
        "offset_y_in": round(clamp(params["offset_y_in"], mh - ah), 2),
    }


def preview(
    directory: Path, design: np.ndarray, kind: str, crop: str | None, slot: int, params: dict, keep: list | None = None
) -> dict:
    """A slot's 1600 px preview with QA, and the params that reproduce it at export size: the mural's offsets
    (fixed on the first render), the close-up's box, the Etsy shape and the default crops, which keep the boxes in
    `keep` (the room's people and pets) whole."""
    plate_prev = cv2.imread(str(directory / "preview_plate.jpg"), cv2.IMREAD_COLOR)
    W, H = json.loads((directory / "meta.json").read_text())["size"]
    plate, tpl = load_view(directory, WHOLE, view_size((W, H), WHOLE, PREVIEW_SIDE), plate=plate_prev)
    params = _clamp_offsets(tpl, design, dict(params))
    r = render(plate, tpl, design, kind, _size_in(kind, params), **_offsets(kind, params))
    if kind == "mural":
        params |= {"offset_x_in": r.placement["offset_x_in"], "offset_y_in": r.placement["offset_y_in"]}
    frame = WHOLE
    if crop == "detail":
        if "close_up" not in params:
            x, y, w, h = close_up_box(tpl.alpha)
            params["close_up"] = [x / tpl.size[0], y / tpl.size[1], w / tpl.size[0], h / tpl.size[1]]
        frame = tuple(params["close_up"])
        plate, ctpl = load_view(directory, frame, view_size((W, H), frame, PREVIEW_SIDE), plate=plate_prev)
        r = render(plate, ctpl, design, kind, _size_in(kind, params), **_offsets(kind, params))
        result = qa.check(plate, ctpl, r, kind)
    else:
        result = qa.check(plate, tpl, r, kind)
    fw, fh = frame[2] * W, frame[3] * H
    defaults = {s: list(default_crop(tpl.alpha, spec, frame, keep)) for s, spec in ETSY_SHAPES.items()}
    defaults["shopify"] = list(default_crop(tpl.alpha, SHOPIFY, frame, keep))
    params |= {
        "plate_size": [W, H],
        "default_crops": defaults,
        "etsy_shape": params.get("etsy_shape") or shape_of(etsy_spec(round(fw), round(fh), slot)),
    }
    return {"image": r.image, "params": params, "placement": r.placement, "qa": result}


def full_view(directory: Path, design: np.ndarray, kind: str, params: dict) -> np.ndarray:
    """The slot's frame (the whole photo, or the close-up) at the plate's own resolution: "Full size at 100%"."""
    frame = tuple(params.get("close_up") or WHOLE)
    plate, tpl = load_view(directory, frame)
    return render(plate, tpl, design, kind, _size_in(kind, params), **_offsets(kind, params)).image


def render_slot(ws: int, render_id: int, version: int, full: bool, data_dir: Path) -> str:
    """The worker's render job for one slot (its preview, or with `full` its full-size view). A job for an older
    version (the slot was swapped or adjusted since) leaves the slot alone. A slot whose room was taken out of the
    library since it was picked fails instead, to swap or reject."""
    with session(ws) as db:
        r = db.get(Render, render_id)
        if r is None or r.version != version or (full and r.mockup_id is None):
            return "stale"
        p = db.get(Product, r.product_id)
        m = db.get(Mockup, r.mockup_id) if r.mockup_id is not None else None
        unusable = None if full else room_unusable(m)
        if unusable:
            r.status, r.error = "failed", f"The room {unusable}: swap it for another, or reject it."
        elif not full:
            r.status = "rendering"
        job = dict(kind=p.kind, product_id=p.id, mockup_id=r.mockup_id, crop=r.crop, slot=r.slot)
        params = dict(r.params_json)
        keep = [s["box"] for s in (m.descriptor_json or {}).get("subjects", [])] if m is not None else []
        stamp = prepared_stamp(m) if m is not None else None
        design = None if unusable else load_design(data_dir, p)
    if unusable:
        finish_rendering(ws, job["product_id"])
        return "failed"
    directory = mockup_dir(data_dir, job["mockup_id"])
    out_dir = render_dir(data_dir, job["product_id"])
    out_dir.mkdir(parents=True, exist_ok=True)
    name = f"{render_id}-v{version}{'-full' if full else ''}.jpg"
    try:
        if full:
            cv2.imwrite(
                str(out_dir / name), full_view(directory, design, job["kind"], params), [cv2.IMWRITE_JPEG_QUALITY, 92]
            )
            out = None
        else:
            out = preview(directory, design, job["kind"], job["crop"], job["slot"], params, keep)
            cv2.imwrite(str(out_dir / name), out["image"], [cv2.IMWRITE_JPEG_QUALITY, 88])
    except Exception as e:
        log.exception("render %s v%s failed", render_id, version)
        if full:  # the job fails, so it shows under the bell, and its failure callback tells the page (full_failed)
            raise
        with session(ws) as db:
            r = db.get(Render, render_id)
            if r is not None and r.version == version and not full:
                r.status, r.error = "failed", f"{type(e).__name__}: {e}"[:2000]
        finish_rendering(ws, job["product_id"])
        return "failed"
    with session(ws) as db:
        r = db.get(Render, render_id)
        if r is None or r.version != version:
            (out_dir / name).unlink(missing_ok=True)
            return "stale"
        if full:
            r.params_json = r.params_json | {"full_version": version}
        else:  # with the room's preparation it was made from, which Save checks (room_change)
            r.params_json = out["params"] | {"room_prepared_at": stamp}
            r.placement_json, r.qa_json = out["placement"], out["qa"]
            r.status, r.error = ("done" if out["qa"]["ok"] else "qa_failed"), None
            for old in out_dir.glob(f"{render_id}-v*.jpg"):  # earlier versions' previews (local files only)
                if not old.name.startswith(f"{render_id}-v{version}"):
                    old.unlink(missing_ok=True)
    finish_rendering(ws, job["product_id"])
    return "done"


def finish_rendering(ws: int, product_id: int) -> None:
    """A product moves to review once none of its slots is waiting or rendering."""
    with session(ws) as db:
        p = db.get(Product, product_id)
        busy = db.scalars(select(Render.id).where(Render.product_id == product_id, Render.status.in_(BUSY))).first()
        if p is not None and p.status == "rendering" and busy is None:
            p.status = "review"


# --- Review ------------------------------------------------------------------------------------------------------


def _product(db: Session, product_id: int) -> Product:
    p = db.get(Product, product_id)
    if p is None:
        raise LookupError("product not found")
    return p


def _render(db: Session, render_id: int) -> tuple[Render, Product]:
    r = db.get(Render, render_id)
    if r is None:
        raise LookupError("render not found")
    p = db.get(Product, r.product_id)
    _not_cleared(p)
    if p.status not in EDITABLE:
        raise ProductError("this product can't be changed now")
    return r, p


def in_drive(r: Render) -> bool:
    """Uploaded to Drive (either file): the image is fixed from then on, as the app never changes anything there."""
    return any(e.get("drive_file_id") for e in (r.exports_json or {}).values())


def fully_saved(r: Render) -> bool:
    return all((r.exports_json or {}).get(k, {}).get("drive_file_id") for k in ("etsy", "shopify"))


def to_save(r: Render) -> bool:
    """Approved and not yet in Drive as both files: what the next Save uploads. An image with one file in Drive (a
    Save that failed between its two uploads) can't change, but is still to save, so Save can finish it."""
    return r.decision == "approved" and not fully_saved(r)


def _unsaved(r: Render) -> None:
    if in_drive(r):
        raise ProductError("this image is saved to Drive, so it can't change")


def prepared_stamp(m: Mockup) -> str | None:
    """The room's preparation a render is made from (its prepared_at, in UTC), kept with the render."""
    t = m.prepared_at
    if t is None:
        return None
    return (t.replace(tzinfo=UTC) if t.tzinfo is None else t.astimezone(UTC)).isoformat()


def room_unusable(m: Mockup | None) -> str | None:
    """Why a room can't be rendered from now, if so: only Ready, approved rooms are (CLAUDE.md non-negotiable 4)."""
    if m is None:
        return ROOM_GONE
    return None if m.selectable else ROOM_UNAPPROVED


def room_change(r: Render, m: Mockup | None) -> str | None:
    """Why an approved image can't be saved as it was reviewed, if so (11 Dec 2026): its room is gone or unusable, or
    was prepared again after the image was made, so its exports would come from a mask nobody reviewed. An image with
    a file in Drive already can't go back to review, so it's finished from its room as it is, if still usable.
    Renders made before the stamp (11 Dec 2026) are checked for a gone or unusable room only."""
    why = room_unusable(m)
    made = r.params_json.get("room_prepared_at")
    if why is None and made and made != prepared_stamp(m) and not in_drive(r):
        why = ROOM_PREPARED
    return why


def _cant_finish(left: list[tuple[int, str]]) -> str:
    """Why images half in Drive can't be finished: their rooms can't be used now, and what's in Drive can't change."""
    return "; ".join(
        f"slot {slot} can't be finished: one of its files is in Drive, and its room {why}" for slot, why in left
    )


def _rooms(db: Session, renders: list[Render]) -> dict[int, Mockup]:
    ids = {r.mockup_id for r in renders if r.mockup_id is not None}
    return {m.id: m for m in db.scalars(select(Mockup).where(Mockup.id.in_(ids)))} if ids else {}


def renders_of(db: Session, product_id: int) -> list[Render]:
    return list(db.scalars(select(Render).where(Render.product_id == product_id).order_by(Render.slot)))


def lead_id(renders: list[Render]) -> int | None:
    """The listing's first photo: the first slot with a room that isn't rejected. Its Etsy shape is always 4:3."""
    return next((r.id for r in renders if r.mockup_id and r.status != "empty" and r.decision != "rejected"), None)


def crops_of(r: Render, lead: bool) -> tuple[str | None, dict]:
    """The Etsy shape in force and the crop boxes (shares of the photo) for each platform."""
    params = r.params_json
    defaults = params.get("default_crops")
    if not defaults:
        return None, {}
    shape = "landscape" if lead else params.get("etsy_shape", "landscape")
    chosen = params.get("crops", {})
    etsy = chosen.get("etsy", {})
    return shape, {
        "etsy": etsy["box"] if etsy.get("shape") == shape else defaults[shape],
        "shopify": chosen.get("shopify", {}).get("box") or defaults["shopify"],
    }


def rerender(r: Render, **params: Any) -> tuple[int, int]:
    """New params for a slot: back to queued with a new version and a pending decision."""
    r.params_json = {k: v for k, v in (r.params_json | params).items() if v is not None}
    r.version += 1
    r.status, r.error, r.decision, r.qa_json = "queued", None, "pending", {}
    return r.id, r.version


def decide(db: Session, render_id: int, decision: str, user: str) -> None:
    """Approve, reject, or back to pending (undo)."""
    if decision not in ("approved", "rejected", "pending"):
        raise ProductError("the decision is approved, rejected or pending")
    r, p = _render(db, render_id)
    _unsaved(r)
    if decision == "approved" and r.status != "done":
        raise ProductError("only a finished render that passed QA can be approved")
    r.decision = decision
    p.error = None  # the last Save's message: a change in review answers it (it used to stay until a Save worked)
    audit(db, user, f"render.{decision}", "render", r.id, slot=r.slot)


def approve_all(db: Session, product_id: int, user: str) -> int:
    p = _product(db, product_id)
    _not_cleared(p)
    if p.status not in EDITABLE:
        raise ProductError("this product can't be changed now")
    n = 0
    for r in renders_of(db, product_id):
        if r.status == "done" and r.decision == "pending":
            r.decision, n = "approved", n + 1
    p.error = None  # the last Save's message (decide)
    audit(db, user, "product.approve_all", "product", product_id, approved=n)
    return n


def rename(db: Session, product_id: int, sku: str, name: str, user: str) -> None:
    """A new SKU and name (owner, 10 Dec 2026). They name the Drive folder, so only until Save has made it: the app
    never renames anything in Drive (CLAUDE.md non-negotiable 3)."""
    p = _product(db, product_id)
    _not_cleared(p)
    if p.status not in ("selecting", *EDITABLE) or (p.drive_json or {}).get("folder_id"):
        raise ProductError("the Drive folder is made, so the SKU and name can't change now")
    p.sku, p.name = _names(sku, name)
    audit(db, user, "product.rename", "product", product_id, sku=p.sku, name=p.name)


def retry_select(db: Session, product_id: int, user: str) -> None:
    """Pick the rooms again after picking failed (owner, 11 Dec 2026, after a kie.ai outage failed one). A failed
    pick records no slots, so it starts afresh; the caller commits, then queues it."""
    p = _product(db, product_id)
    _not_cleared(p)
    if p.status != "failed":
        raise ProductError("only a product whose picking failed can be tried again")
    p.status, p.error = "selecting", None
    audit(db, user, "product.retry", "product", product_id)


def try_name(r: Render, mockup_id: int) -> str:
    """The file of a candidate room's preview in Swap (owner, 10 Dec 2026): this product's design on that room as the
    slot would show it (a close-up stays a close-up, a pattern at the slot's repeat: a new repeat, a new file)."""
    return _try_name(r, r.id, mockup_id)


def _try_name(r: Render, render: int, mockup: int) -> str:
    repeat = r.params_json.get("repeat_in")
    return f"try-{render}-{mockup}-{f'r{repeat:g}' if repeat else 'm'}.jpg"


def swap_choices(db: Session, renders: list[Render], r: Render, limit: int | None = SWAP_CHOICES) -> list[dict]:
    """The rooms a slot can swap to, best first (all of them with `limit` None): from its ranked alternatives, still
    selectable, not already used by another slot (a close-up may use a room shown elsewhere in the set). Each with
    its preview in Swap once made (`try`), or `failed`."""
    used = {x.mockup_id for x in renders if x.id != r.id and x.mockup_id and not x.crop}
    if r.crop:
        used = set()
    ids = [i for i in r.alternatives_json if i not in used and i != r.mockup_id]
    rows = {m.id: m for m in db.scalars(select(Mockup).where(Mockup.id.in_(ids)))} if ids else {}
    tries = render_dir(get_settings().data_dir, r.product_id)
    out = []
    for i in ids:
        m = rows.get(i)
        if m is not None and m.selectable:
            room = (m.descriptor_json or {}).get("room", {})
            tried = tries / try_name(r, i)
            out.append(
                {
                    "mockup_id": m.number,
                    "room_type": room.get("room_type"),
                    "summary": room.get("summary", ""),
                    "thumb": "thumb_plate.jpg",  # the cleaned room, not the Drive photo with its old wallpaper
                    "prepared_at": prepared_stamp(m),  # its images' version (render_view)
                    "try": _try_name(r, r.number, m.number) if tried.is_file() else None,
                    "failed": tried.with_suffix(".failed").is_file(),
                }
            )
        if limit and len(out) == limit:
            break
    return out


def slot_choices(db: Session, render_id: int, everything: bool) -> dict:
    """Swap's candidates for a slot: the best SWAP_CHOICES, or with `everything` all of them, and how many there are."""
    r = db.get(Render, render_id)
    if r is None:
        raise LookupError("render not found")
    every = swap_choices(db, renders_of(db, r.product_id), r, None)
    return {"choices": every if everything else every[:SWAP_CHOICES], "total": len(every)}


def request_tries(db: Session, render_id: int, numbers: list[int]) -> dict[int, int]:
    """The candidate rooms, by number, whose previews in Swap need making (each once; a failed one is tried again):
    their internal ids."""
    r, _ = _render(db, render_id)
    _unsaved(r)
    allowed = {c["mockup_id"] for c in swap_choices(db, renders_of(db, r.product_id), r, None)}
    if not set(numbers) <= allowed:
        raise ProductError("that room isn't one of this slot's choices")
    tries = render_dir(get_settings().data_dir, r.product_id)
    todo = {}
    for number in dict.fromkeys(numbers):
        mid = by_number(db, Mockup, number).id
        path = tries / try_name(r, mid)
        if not path.is_file():
            path.with_suffix(".failed").unlink(missing_ok=True)
            todo[number] = mid
    return todo


def try_room(ws: int, render_id: int, mockup_id: int, data_dir: Path) -> str:
    """The worker's job for a candidate room in Swap: its 1600 px preview with this product's design, as the slot
    would show it. The slot itself doesn't change until the room is swapped in (which renders it again, with QA)."""
    with session(ws) as db:
        r = db.get(Render, render_id)
        if r is None or db.get(Mockup, mockup_id) is None:  # its files are found by the id alone, so it's checked here
            return "gone"
        p = db.get(Product, r.product_id)
        name, kind, crop, slot, pid = try_name(r, mockup_id), p.kind, r.crop, r.slot, p.id
        params = {"repeat_in": r.params_json["repeat_in"]} if r.params_json.get("repeat_in") else {}
        design = load_design(data_dir, p)
    out_dir = render_dir(data_dir, pid)
    path = out_dir / name
    if path.is_file():
        return "done"
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        out = preview(mockup_dir(data_dir, mockup_id), design, kind, crop, slot, params)
        tmp = out_dir / f".{name}"  # whole or not at all: the page may ask for it any moment
        cv2.imwrite(str(tmp), out["image"], [cv2.IMWRITE_JPEG_QUALITY, 88])
        os.replace(tmp, path)
    except Exception:
        log.exception("preview of room %s for render %s failed", mockup_id, render_id)
        path.with_suffix(".failed").touch()
        return "failed"
    return "done"


def try_failed(ws: int, render_id: int, mockup_id: int, data_dir: Path) -> None:
    """Mark a candidate room's preview failed, so Swap stops waiting for it (picking the room asks again): for a job
    that raised before try_room could, or was killed (worker.jobs.on_try_failure)."""
    with session(ws) as db:
        r = db.get(Render, render_id)
        if r is None:
            return
        name, out_dir = try_name(r, mockup_id), render_dir(data_dir, r.product_id)
    if not (out_dir / name).is_file():
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / name).with_suffix(".failed").touch()


def swap(db: Session, render_id: int, number: int, user: str) -> tuple[int, int]:
    """Put the candidate room with this number in the slot."""
    r, p = _render(db, render_id)
    _unsaved(r)
    if number not in [c["mockup_id"] for c in swap_choices(db, renders_of(db, r.product_id), r, None)]:
        raise ProductError("that room isn't one of this slot's choices")
    m = by_number(db, Mockup, number)
    mockup_id, old = m.id, r.mockup_id
    r.alternatives_json = ([old] if old else []) + [i for i in r.alternatives_json if i not in (old, mockup_id)]
    r.mockup_id, r.room_type = mockup_id, (m.descriptor_json or {}).get("room", {}).get("room_type")
    r.gap, r.score, r.reason = False, None, "Swapped in review"
    keep = {"repeat_in": r.params_json.get("repeat_in")}
    r.params_json = {}
    p.error = None  # the last Save's message (decide)
    audit(db, user, "render.swap", "render", r.id, slot=r.slot, from_mockup=old, to_mockup=mockup_id)
    return rerender(r, **keep)


def adjust(db: Session, render_id: int, body: dict, user: str) -> tuple[int, int] | None:
    """Move the mural, set the pattern's repeat, the Etsy shape or a crop. Returns the re-render to queue, if any."""
    r, p = _render(db, render_id)
    _unsaved(r)
    if r.status in BUSY or r.status == "empty":
        raise ProductError("wait until this slot has rendered")
    if "offset" in body:
        if p.kind != "mural":
            raise ProductError("only murals can be moved")
        x, y = body["offset"]
        p.error = None  # the last Save's message (decide)
        audit(db, user, "render.move", "render", r.id, offset=[x, y])
        return rerender(r, offset_x_in=float(x), offset_y_in=float(y))
    if "repeat_in" in body:
        if p.kind != "pattern":
            raise ProductError("only patterns have a repeat")
        value = float(body["repeat_in"])
        if not 2 <= value <= 200:
            raise ProductError("the repeat width must be between 2 and 200 inches")
        p.error = None  # the last Save's message (decide)
        audit(db, user, "render.scale", "render", r.id, repeat_in=value)
        return rerender(r, repeat_in=round(value, 2))
    params = dict(r.params_json)
    lead = r.id == lead_id(renders_of(db, r.product_id))
    if "etsy_shape" in body:
        if body["etsy_shape"] not in ETSY_SHAPES:
            raise ProductError("the Etsy shape is landscape, portrait or square")
        if lead:
            raise ProductError("the listing's first photo is always 4:3 landscape")
        params["etsy_shape"] = body["etsy_shape"]
        params["crops"] = {k: v for k, v in params.get("crops", {}).items() if k != "etsy"}
    elif "crop" in body:
        platform, x, y = body["crop"]["platform"], float(body["crop"]["x"]), float(body["crop"]["y"])
        shape, boxes = crops_of(r, lead)
        if platform not in boxes:
            raise ProductError("the crop is for etsy or shopify")
        spec = SHOPIFY if platform == "shopify" else ETSY_SHAPES[shape]
        W, H = params["plate_size"]
        _, _, w, h = boxes[platform]
        frame = tuple(params.get("close_up") or WHOLE)
        box = list(fit_box((x, y, w, h), spec, W, H, frame))
        params["crops"] = params.get("crops", {}) | {
            platform: {"box": box} | ({"shape": shape} if platform == "etsy" else {})
        }
    else:
        raise ProductError("nothing to change")
    r.params_json = params
    p.error = None  # the last Save's message (decide)
    audit(db, user, "render.crop", "render", r.id, **{k: body[k] for k in ("etsy_shape", "crop") if k in body})
    return None


def square_to_describe(db: Session, render_id: int) -> bool:
    """Whether the slot's Shopify square, just moved, will need an alt-text ending and has none (api/alt_tails.py)."""
    r = db.get(Render, render_id)
    if not shopify_draft.gets_draft(db.get(Product, r.product_id), shopify_draft.connection(db)):
        return False
    return alt_tails.known(r, db.get(Mockup, r.mockup_id) if r.mockup_id is not None else None) is None


def request_full(db: Session, render_id: int) -> tuple[int, int] | None:
    """Queue the slot's full-size view, unless it's already made for this version. One that failed (full_failed) can
    be asked for again."""
    r = db.get(Render, render_id)
    if r is None:
        raise LookupError("render not found")
    _not_cleared(db.get(Product, r.product_id))
    if r.status not in ("done", "qa_failed"):
        raise ProductError("wait until this slot has rendered")
    if r.mockup_id is None:  # its job would find no room and stop, and the page would wait for it for good
        raise ProductError(f"its room {ROOM_GONE}")
    if r.params_json.get("full_version") == r.version:
        return None
    r.params_json = {k: v for k, v in r.params_json.items() if k != "full_failed"}
    return r.id, r.version


# --- Views for the API -------------------------------------------------------------------------------------------


def product_summary(p: Product, renders: list[Render], tag: str) -> dict:
    count = lambda f: sum(1 for r in renders if f(r))  # noqa: E731
    folder = (p.drive_json or {}).get("folder_id")
    return {
        "id": p.number,
        "tag": tag,  # its workspace's, in its images' addresses
        "sku": p.sku,
        "name": p.name,
        "kind": p.kind,
        "status": p.status,
        "error": without_folders(get_settings().data_dir, p.error),
        "created_by": p.created_by,
        "created_at": p.created_at.isoformat() if p.created_at else None,
        "saved_at": p.saved_at.isoformat() if p.saved_at else None,
        "cleared_at": p.cleared_at.isoformat() if p.cleared_at else None,
        "approved": count(lambda r: r.decision == "approved"),
        "rejected": count(lambda r: r.decision == "rejected"),
        "slots": count(lambda r: r.status != "empty"),
        "busy": count(lambda r: r.status in BUSY),
        "drive_folder": (p.drive_json or {}).get("folder_name"),
        "drive_url": f"https://drive.google.com/drive/folders/{folder}" if folder else None,
    }


def enlargement(p: Product, r: Render, shape: str | None, crops: dict) -> float | None:
    """How far the render's exports enlarge the design: export pixels per inch of wall at the wall's nearest point,
    over the design's own pixels per inch; the larger of Etsy and Shopify. None when that can't be known yet."""
    meta_path = mockup_dir(get_settings().data_dir, r.mockup_id) / "meta.json"
    if not (shape and crops and meta_path.is_file()):
        return None
    if p.kind == "pattern":
        design_ppi = p.design_w / r.params_json["repeat_in"]
    elif "mural_h_in" in r.placement_json:
        design_ppi = p.design_h / r.placement_json["mural_h_in"]
    else:
        return None
    meta = json.loads(meta_path.read_text())
    wall_ppi = max([meta["px_per_in_max"]] + [q["px_per_in_max"] for q in meta.get("extra_planes", [])])
    specs = {"etsy": ETSY_SHAPES[shape], "shopify": SHOPIFY}
    return max(wall_ppi * s.width / (crops[k][2] * meta["size"][0]) for k, s in specs.items()) / design_ppi


def render_view(
    db: Session, p: Product, r: Render, renders: list[Render], lead: int | None, room: Mockup | None
) -> dict:
    shape, crops = crops_of(r, r.id == lead)
    saved = in_drive(r)
    if saved:  # as exported: those files are in Drive
        ex = r.exports_json
        crops = {k: ex[k]["box"] if k in ex else crops[k] for k in crops}
        if "etsy" in ex:
            size = (ex["etsy"]["width"], ex["etsy"]["height"])
            shape = next(k for k, v in ETSY_SHAPES.items() if (v.width, v.height) == size)
    params = r.params_json
    shown = r.status in ("done", "qa_failed") and p.cleared_at is None  # cleared: its images are gone (api/cleanup.py)
    stretch = enlargement(p, r, shape, crops) if shown else None
    return {
        "id": r.number,
        "slot": r.slot,
        "need": r.need,
        "label": r.label,
        "mockup_id": room.number if room is not None else None,
        # the room's preparation now: its images' version in their address, as they're cached for a year
        "room_prepared_at": prepared_stamp(room) if room is not None else None,
        "room_type": r.room_type,
        "crop": r.crop,
        "gap": r.gap,
        "reason": r.reason,
        "status": r.status,
        "version": r.version,
        "error": without_folders(get_settings().data_dir, r.error),
        "decision": r.decision,
        "qa": r.qa_json,
        "preview": f"{r.number}-v{r.version}.jpg" if shown else None,
        "full": f"{r.number}-v{r.version}-full.jpg" if shown and params.get("full_version") == r.version else None,
        "full_failed": params.get("full_failed") == r.version,  # so the page stops waiting for it
        "frame": list(params.get("close_up") or WHOLE),
        "plate_size": params.get("plate_size"),
        "repeat_in": params.get("repeat_in"),
        "offset": [params["offset_x_in"], params["offset_y_in"]] if "offset_x_in" in params else None,
        "mural_in": [r.placement_json.get("mural_w_in"), r.placement_json.get("mural_h_in")]
        if "mural_w_in" in r.placement_json
        else None,
        "etsy_shape": shape,
        "lead": r.id == lead,
        "crops": crops,
        "enlarged": round(stretch, 1) if stretch and stretch > SOFT_ENLARGEMENT else None,
        "alternatives": swap_choices(db, renders, r) if (shown or r.status == "failed") and not saved else [],
        "exports": r.exports_json,
        "saved": saved,
        "to_save": to_save(r),
    }


def product_view(db: Session, product_id: int) -> dict:
    p = _product(db, product_id)
    renders = renders_of(db, product_id)
    lead = lead_id(renders)
    rooms = _rooms(db, renders)
    return product_summary(p, renders, tag_of(db)) | {
        "repeat_in": p.repeat_in,
        "design": p.design_json,
        "design_size": [p.design_w, p.design_h],
        "resolution": resolution(
            p.kind, p.design_w, p.design_h, p.repeat_in or float(get_setting(db, "pattern_repeat_in"))
        ),
        "gaps": p.gaps_json,
        # per shop with a measuring guide, whether it's in Drive; None when the product has none to show
        "guides": guides_shown(p),
        "renders": [render_view(db, p, r, renders, lead, rooms.get(r.mockup_id)) for r in renders],
        # the Shopify draft: its link in the admin, its last error, and whether Save has Shopify work left
        "shopify": shopify_draft.view(p, renders, shopify_draft.connection(db)),
    }


def guides_shown(p: Product) -> dict[str, bool] | None:
    """The product's measuring guides on its page, and whether each is in Drive."""
    if not has_guides(p) or p.cleared_at is not None:
        return None
    data_dir = get_settings().data_dir
    has = [k for k in GUIDE_SPECS if k in p.guides_json or guide_template(data_dir, p.workspace_id, k)]
    return {k: bool(p.guides_json.get(k, {}).get("drive_file_id")) for k in has} or None


def list_products(db: Session, q: str = "") -> list[dict]:
    """The workspace's every product, newest first (cleared ones stay listed, HANDOVER §7.2), searched by SKU or name
    with `q`. The slots' counts are read from their status and decision alone, not whole render rows."""
    rows = list(db.scalars(select(Product).order_by(Product.id.desc())))
    if q:
        ql = q.lower()
        rows = [p for p in rows if ql in p.sku.lower() or ql in p.name.lower()]
    renders: dict[int, list] = {}
    if rows:
        for r in db.execute(select(Render.product_id, Render.status, Render.decision)):
            renders.setdefault(r.product_id, []).append(r)
    return [product_summary(p, renders.get(p.id, []), tag_of(db)) for p in rows]


# --- Save --------------------------------------------------------------------------------------------------------


def drive_connection(db: Session) -> DriveConnection | None:
    """The workspace's own: never another's."""
    return db.scalar(select(DriveConnection))


def writer_for(conn: DriveConnection) -> DriveWriter:
    """A Drive writer on the stored connection (its refresh token decrypted only here, never logged)."""
    s = get_settings()
    token = decrypt(s.app_encryption_key.get_secret_value(), conn.refresh_token_enc)
    return DriveWriter(s.auth_google_id, s.auth_google_secret.get_secret_value(), token)


def start_save(db: Session, product_id: int, user: str) -> tuple[bool, list[tuple[int, int]]]:
    """Start Save, or refuse. Returns whether Save started (the caller commits, then queues it) and the renders to
    queue. An approved image whose room changed since it was made (room_change) goes back to review instead and
    nothing is saved, with why in the product's error: rendered again from the room as it is now, or failed, to swap
    or reject, when the room can't be used. An image half in Drive whose room can't be used can't be finished: Save
    is refused if only such images are left, and otherwise saves the rest and says so (save_product)."""
    p = _product(db, product_id)
    _not_cleared(p)
    if p.status not in ("review", "saved"):
        raise ProductError("only a product in review can be saved")
    renders = renders_of(db, product_id)
    if any(r.status in BUSY for r in renders):
        raise ProductError("wait until every slot has rendered")
    todo = [r for r in renders if to_save(r)]
    # unfinished Shopify work is something to save too: Save again finishes the draft (SHOPIFY_PLAN.md)
    shop_todo = shopify_draft.pending(p, renders, shopify_draft.connection(db))
    if not todo and not shop_todo:
        raise ProductError("approve another image first" if any(map(in_drive, renders)) else "approve an image first")
    conn = drive_connection(db)
    if conn is None or not conn.output_folder_id:
        raise ProductError("connect Drive and pick the output folder in Settings first")
    rooms = _rooms(db, todo)
    changed = [(r, why) for r in todo if (why := room_change(r, rooms.get(r.mockup_id)))]
    back = [(r, why) for r, why in changed if not in_drive(r)]
    if back:
        jobs = []
        for r, why in back:
            if why == ROOM_PREPARED:  # framed again from the new mask: the close-up and any crops moved by hand go
                jobs.append(rerender(r, close_up=None, crops=None, shopify_alt_tail=None))
            else:
                r.decision, r.status, r.error = (
                    "pending",
                    "failed",
                    f"The room {why}: swap it for another, or reject it.",
                )
        each = ", ".join(f"slot {r.slot}'s room {why}" for r, why in back)
        p.error = (
            f"Nothing was saved: since approval, {each}. Check {'it' if len(back) == 1 else 'them'} again, then Save."
        )
        audit(db, user, "product.save_rooms_changed", "product", product_id, slots=[r.slot for r, _ in back])
        return False, jobs
    if todo and len(changed) == len(todo) and not shop_todo:  # only images half in Drive that can't be finished
        raise ProductError(_cant_finish([(r.slot, why) for r, why in changed]))
    p.status, p.error, p.saved_by = "saving", None, user
    audit(db, user, "product.save_start", "product", product_id)
    return True, []


def export_image(
    directory: Path, plate: np.ndarray, design: np.ndarray, kind: str, params: dict, spec: ExportSpec, box
) -> np.ndarray:
    """One export: the crop box rendered at the export's exact size from the design file (never an enlarged
    render), with the design fidelity check (CLAUDE.md "Testing")."""
    vplate, tpl = load_view(directory, tuple(box), (spec.width, spec.height), plate=plate)
    r = render(vplate, tpl, design, kind, _size_in(kind, params), **_offsets(kind, params))
    result = qa.check(vplate, tpl, r, kind)
    if result["fidelity"] < qa.MIN_FIDELITY:
        raise ProductError(f"the design fidelity check failed on an export ({result['fidelity']})")
    return r.image


def copy_writer(copy_ai: Callable, design: np.ndarray) -> shopify_text.CopyWriter:
    """The writer of the Shopify text, which sees the design at most MAX_DESIGN_SIDE on the long side."""
    return shopify_text.CopyWriter(copy_ai, resize_long_side(design, choose.MAX_DESIGN_SIDE))


def write_text(ws: int, product_id: int, data_dir: Path, shopify_for: Callable, copy_ai: Callable) -> bool:
    """The worker's background job once the rooms are picked: the product's Shopify text, so Save needn't wait for it.
    Returns whether there was any to write: not without Shopify connected, or for a product that gets no draft."""
    with session(ws) as db:
        p = db.get(Product, product_id)
        if p is None or not shopify_draft.gets_draft(p, shopify_draft.connection(db)):
            return False
        if (p.shopify_json or {}).get("text"):
            return False
        design = load_design(data_dir, p)
    log.info(
        "text of product %s: %s",
        product_id,
        shopify_draft.write_text(ws, product_id, shopify_for, copy_writer(copy_ai, design)),
    )
    return True


def save_product(
    ws: int,
    product_id: int,
    data_dir: Path,
    writer_for: Callable[[DriveConnection], DriveWriter],
    shopify_for: Callable | None = None,
    copy_ai: Callable | None = None,
) -> str:
    """The worker's Save job: export each approved render not yet in Drive (Etsy in its shape, Shopify square),
    named by its slot number (slot 4: `04-…`, owner, 10 Dec 2026), then upload to `<output folder>/<SKU – name>/
    {Etsy,Shopify}/`. A slot's number never changes, so a later Save adds files beside the earlier ones and nothing in
    Drive is renamed or replaced; a retry after a failure skips what's already uploaded, and finishes an image with
    one file uploaded. The product goes back to review with the error if anything fails, or if a room changed in the
    library since Save was pressed (start_save checks it again then). The first Save also adds each shop's measuring
    guide, uploaded before the images so that a Save that fails on one can be pressed again. An image half in Drive
    whose room can't be used is left out, and the saved product's error says which; if nothing else was to save, Save
    fails with that.

    Each Save also adds the design on its own (`Shopify/00-design.webp`) when it isn't in Drive yet. Then, once
    everything is in Drive, the Shopify step (api/shopify_draft.py) makes or adds to the product's draft: for a product
    whose Drive folder was made while Shopify was connected. A Shopify failure never undoes Drive: the product is saved,
    and its error says what's left for Save again to finish. `copy_ai` makes the AI provider that writes its text
    (api/shopify_text.py), which sees the design at most MAX_DESIGN_SIDE on the long side."""
    with session(ws) as db:
        p = _product(db, product_id)
        if p.status != "saving":
            return "not saving"
        renders = renders_of(db, product_id)
        lead = lead_id(renders)
        todo = [r for r in renders if to_save(r)]
        rooms = _rooms(db, todo)
        for r in todo:
            why = room_change(r, rooms.get(r.mockup_id))
            if why and not in_drive(r):
                p.status, p.error = "review", f"Save failed: slot {r.slot}'s room {why}. Save again to check it."
                audit(db, p.saved_by or "admin", "product.save_failed", "product", product_id, error=p.error)
                return "failed"
        design = load_design(data_dir, p)
        conn = drive_connection(db)
        kind, folder_base, output = p.kind, f"{p.sku}{FOLDER_DASH}{p.name}", conn.output_folder_id
        fmt = get_setting(db, "export_format")  # webp or jpg (Settings › Exports)
        writer = writer_for(conn)
        work, left = [], []
        for r in todo:
            if why := room_change(r, rooms.get(r.mockup_id)):
                left.append((r.slot, why))  # half in Drive, and its room can't be used: it can't be finished
                continue
            name = export_name(r.slot, r.room_type, r.need, r.crop, fmt)
            shape, crops = crops_of(r, r.id == lead)
            work.append((r.id, r.version, r.mockup_id, dict(r.params_json), name, shape, crops))
        shop_todo = shopify_draft.pending(p, renders, shopify_draft.connection(db))
        if left and not work and not shop_todo:  # only those are left (their rooms changed after Save was pressed)
            p.status, p.error = "review", f"Save failed: {_cant_finish(left)}."
            audit(db, p.saved_by or "admin", "product.save_failed", "product", product_id, error=p.error)
            return "failed"
        # a shop without a template gets no guide (WORKSPACES_PLAN.md)
        guides = {k: t for k in GUIDE_SPECS if has_guides(p) and (t := guide_template(data_dir, ws, k))}
        guides = {k: t for k, t in guides.items() if not p.guides_json.get(k, {}).get("drive_file_id")}
        alone = not (p.design_export_json or {}).get("drive_file_id")  # the design on its own, not in Drive yet
    out = export_dir(data_dir, product_id)
    try:
        for platform, template in guides.items():
            spec, name = GUIDE_SPECS[platform], f"{GUIDE_NAME}.{fmt}"
            with session(ws) as db:
                p = db.get(Product, product_id)
                data = encode_for(spec, _guide(db, p, template, design, spec.width), fmt)
                path = out / platform.capitalize() / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
                record = {"name": name, "width": spec.width, "height": spec.height, "bytes": len(data)}
                p.guides_json = p.guides_json | {platform: record | {"drive_file_id": None}}
        if alone:
            path = out / "Shopify" / DESIGN_EXPORT
            image = design_alone(design)
            data = encode_webp(image)  # always WebP, at the exports' quality, whatever the format setting
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            h, w = image.shape[:2]
            with session(ws) as db:
                db.get(Product, product_id).design_export_json = {
                    "name": DESIGN_EXPORT,
                    "width": w,
                    "height": h,
                    "bytes": len(data),
                    "drive_file_id": None,
                }
        for rid, version, mockup_id, params, name, shape, crops in work:
            directory = mockup_dir(data_dir, mockup_id)
            plate = None
            for platform, spec in (("etsy", ETSY_SHAPES[shape]), ("shopify", SHOPIFY)):
                with session(ws) as db:
                    done = db.get(Render, rid).exports_json.get(platform, {})
                if done.get("drive_file_id"):
                    continue  # in Drive already: never exported again
                if done.get("name") == name and done.get("version") == version and done.get("box") == crops[platform]:
                    continue
                if plate is None:
                    plate = cv2.imread(str(directory / "plate.png"), cv2.IMREAD_COLOR)
                image = export_image(directory, plate, design, kind, params, spec, crops[platform])
                data = encode_for(spec, image, fmt)
                path = out / ("Etsy" if platform == "etsy" else "Shopify") / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
                record = {"name": name, "version": version, "box": crops[platform], "width": spec.width}
                record |= {"height": spec.height, "bytes": len(data), "drive_file_id": None}
                with session(ws) as db:
                    r = db.get(Render, rid)
                    r.exports_json = r.exports_json | {platform: record}
        with session(ws) as db:
            p = db.get(Product, product_id)
            drive = dict(p.drive_json or {})
            if not drive.get("folder_id"):
                taken = writer.child_names(output)
                name, k = folder_base, 2
                while name in taken:
                    name, k = f"{folder_base} ({k})", k + 1
                drive = {"folder_id": writer.create_folder(name, output), "folder_name": name}
                p.drive_json = drive
                # a new product: it gets a Shopify draft when Shopify is connected now (products saved to Drive
                # before then get none, as with the measuring guides)
                shop = shopify_draft.connection(db)
                db.refresh(p, ["shopify_json"], with_for_update=True)  # the background may have written the text since
                if shop is not None and not (p.shopify_json or {}).get("store"):
                    p.shopify_json = {**(p.shopify_json or {}), "store": shop.store}
        for sub in ("etsy", "shopify"):
            if not drive.get(sub):
                drive[sub] = writer.create_folder("Etsy" if sub == "etsy" else "Shopify", drive["folder_id"])
                with session(ws) as db:
                    db.get(Product, product_id).drive_json = dict(drive)
        for platform in guides:
            with session(ws) as db:
                record = dict(db.get(Product, product_id).guides_json[platform])
            data = (out / platform.capitalize() / record["name"]).read_bytes()
            mime = FORMATS[Path(record["name"]).suffix[1:]]
            record["drive_file_id"] = writer.upload(record["name"], drive[platform], data, mime)
            with session(ws) as db:
                p = db.get(Product, product_id)
                p.guides_json = p.guides_json | {platform: record}
        if alone:
            with session(ws) as db:
                record = dict(db.get(Product, product_id).design_export_json)
            data = (out / "Shopify" / record["name"]).read_bytes()
            record["drive_file_id"] = writer.upload(record["name"], drive["shopify"], data, FORMATS["webp"])
            with session(ws) as db:
                db.get(Product, product_id).design_export_json = record
        for rid, *_ in work:
            for platform in ("etsy", "shopify"):
                with session(ws) as db:
                    record = dict(db.get(Render, rid).exports_json[platform])
                if record.get("drive_file_id"):
                    continue
                folder = "Etsy" if platform == "etsy" else "Shopify"
                data = (out / folder / record["name"]).read_bytes()
                mime = FORMATS[Path(record["name"]).suffix[1:]]
                record["drive_file_id"] = writer.upload(record["name"], drive[platform], data, mime)
                with session(ws) as db:
                    r = db.get(Render, rid)
                    r.exports_json = r.exports_json | {platform: record}
    except (DriveWriteError, ProductError, OSError) as e:
        log.warning("save of product %s failed: %s", product_id, e)
        with session(ws) as db:
            p = db.get(Product, product_id)
            p.status, p.error = "review", f"Save failed: {e}"[:2000]
            audit(db, p.saved_by or "admin", "product.save_failed", "product", product_id, error=str(e)[:500])
        return "failed"
    with session(ws) as db:
        db.get(Product, product_id).saved_at = now()  # in Drive: Shopify's step can't undo that
    note = None
    if shopify_for:
        note = shopify_draft.run(ws, product_id, data_dir, shopify_for, copy_writer(copy_ai, design))
    with session(ws) as db:
        p = db.get(Product, product_id)
        p.status = "saved"
        said = [f"Saved the others, but {_cant_finish(left)}." if left else None, note]  # those stay "Partly saved"
        p.error = " ".join(x for x in said if x) or None
        files = 2 * len(work) + len(guides) + alone
        audit(
            db,
            p.saved_by or "admin",
            "product.saved",
            "product",
            product_id,
            folder=drive["folder_name"],
            files=files,
            images=len(work),  # without the guides and the design on its own (api/costs.py)
            shopify=(p.shopify_json or {}).get("product_id"),
        )
    return "saved"


def design_alone(design: np.ndarray) -> np.ndarray:
    """The design on its own for Shopify and Drive (owner, 19 Dec 2026): a mural's whole design, a pattern's one repeat
    (the design file is one repeat: never tiled), turned as chosen on New product, and only resized, to 2048 px on
    the long side, never enlarged (non-negotiable 1)."""
    return resize_long_side(design, DESIGN_SIDE)


def drive_done(renders: list[Render]) -> bool:
    """Images in Drive, and every approved one as both files: a Save that stops after this stopped in its Shopify
    step."""
    return any(map(in_drive, renders)) and not any(map(to_save, renders))


def preview_path(db: Session, data_dir: Path, product_id: int, name: str) -> Path | None:
    """A product's preview by the name the browser knows it by (render_view, swap_choices). The slot, and in Swap the
    room, are looked up by the numbers in it and must be the product's and the workspace's: the file on disk goes by
    their internal ids."""
    named = PREVIEW_NAME.match(name)
    if not named:
        return None
    slot, version, try_slot, room, rest = named.groups()
    r = by_number(db, Render, int(slot or try_slot))
    if r is None or r.product_id != product_id:
        return None
    if slot:
        on_disk = f"{r.id}-{version}.jpg"
    elif m := by_number(db, Mockup, int(room)):
        on_disk = f"try-{r.id}-{m.id}-{rest}.jpg"
    else:
        return None
    path = render_dir(data_dir, product_id) / on_disk
    return path if path.is_file() else None
