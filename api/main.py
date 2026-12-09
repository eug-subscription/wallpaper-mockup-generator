"""REST API (HANDOVER §4.5). Phase 2: the mockup library (list, previews, approve, exclude, prepare, fix, sync).
Phase 3: choosing the 10 for a design, and the library-gaps report.

Every route but /health needs `Authorization: Bearer <INTERNAL_API_TOKEN>`: only the web app's server calls the API.
The web app passes the acting user in `X-User-Email`; it's recorded on approvals, exclusions and fixes. Roles are
checked from Phase 4, when sign-in arrives.
"""

import base64
import binascii
import hmac
import json
from collections import Counter
from collections.abc import Iterator
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from api import choose, queue
from api.db import session
from api.models import DEFAULT_SETTINGS, Mockup, Setting, now
from api.settings import get_settings
from api.storage import PREVIEWS, mockup_dir, thumb_name
from engine.ai import AIError
from engine.imaging import decode
from engine.prep.fix import validate

app = FastAPI(title="Mockup Generator API")


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


def require_token(authorization: Annotated[str, Header()] = "") -> None:
    token = get_settings().internal_api_token.get_secret_value()
    if not token:
        raise HTTPException(503, "INTERNAL_API_TOKEN is not set")
    if not hmac.compare_digest(authorization.encode(), f"Bearer {token}".encode()):
        raise HTTPException(401, "missing or wrong token")


def acting_user(x_user_email: Annotated[str, Header()] = "") -> str:
    return x_user_email.strip().lower() or "admin"


def get_db() -> Iterator[Session]:
    with session() as s:
        yield s


Db = Annotated[Session, Depends(get_db)]
User = Annotated[str, Depends(acting_user)]
router = APIRouter(dependencies=[Depends(require_token)])


def _mockup(db: Session, mockup_id: int) -> Mockup:
    m = db.get(Mockup, mockup_id)
    if m is None:
        raise HTTPException(404, "mockup not found")
    return m


def summary(m: Mockup) -> dict[str, Any]:
    return {
        "id": m.id,
        "name": m.name,
        "state": m.state,
        "confidence": m.confidence,
        "issues": m.issues_json,
        "plate_kind": m.plate_kind,
        "approved": m.approved_at is not None,
        "selectable": m.selectable,
        "in_drive": m.in_drive,
        "fixed": bool(m.fix_json),
        "excluded_by_admin": m.excluded_by is not None,
        "error": m.error,
        "template_version": m.template_version,
        "prepared_at": m.prepared_at.isoformat() if m.prepared_at else None,
        "thumb": thumb_name(mockup_dir(get_settings().data_dir, m.id)),
        "room": (m.descriptor_json or {}).get("room_type"),  # the vision model's room type, for the library cards
    }


def _plate_corners(m: Mockup) -> tuple[list[int] | None, list[list[float]] | None]:
    """Plate size and the main wall's corners as shares of it (ceiling to floor), for the fixer."""
    s = get_settings()
    meta_path = s.data_dir / (m.template_dir or "-") / "meta.json"
    if not m.template_dir or not meta_path.is_file():
        return None, None
    meta = json.loads(meta_path.read_text())
    w, h = meta["size"]
    corners = (m.metrics_json or {}).get("wall_corners") or meta["corners_px"]
    return [w, h], [[round(x / w, 5), round(y / h, 5)] for x, y in corners]


@router.get("/mockups")
def list_mockups(db: Db, state: str | None = None) -> dict:
    rows = list(db.scalars(select(Mockup).order_by(Mockup.name)))
    counts = Counter(m.state for m in rows)
    counts["approved"] = sum(m.approved_at is not None and m.state == "ready" for m in rows)
    counts["all"] = len(rows)
    if state:
        rows = [m for m in rows if m.state == state]
    return {"counts": dict(counts), "mockups": [summary(m) for m in rows]}


@router.get("/mockups/{mockup_id}")
def get_mockup(mockup_id: int, db: Db) -> dict:
    m = _mockup(db, mockup_id)
    size, corners = _plate_corners(m)
    folder = mockup_dir(get_settings().data_dir, m.id)
    metrics = m.metrics_json or {}
    return summary(m) | {
        "drive_file_id": m.drive_file_id,
        "width": m.width,
        "height": m.height,
        "descriptor": m.descriptor_json,
        "metrics": metrics,
        "fix": m.fix_json,
        "fixed_by": m.fixed_by,
        "fixed_at": m.fixed_at.isoformat() if m.fixed_at else None,
        "approved_by": m.approved_by,
        "approved_at": m.approved_at.isoformat() if m.approved_at else None,
        "excluded_by": m.excluded_by,
        "exclude_reason": m.exclude_reason,
        "plate_size": size,
        "corners": corners,
        "ceiling_in": (m.fix_json or {}).get("ceiling_in") or metrics.get("ceiling_in"),
        "files": [f for f in PREVIEWS if (folder / f).is_file()],
        "job": queue.job_status(queue.prepare_job_id(m.id)) if m.state == "preparing" else None,
    }


@router.get("/mockups/{mockup_id}/files/{name}")
def mockup_file(mockup_id: int, name: str, db: Db) -> FileResponse:
    _mockup(db, mockup_id)
    if name not in PREVIEWS:
        raise HTTPException(404, "no such file")
    path = mockup_dir(get_settings().data_dir, mockup_id) / name
    if not path.is_file():
        raise HTTPException(404, "no such file")
    return FileResponse(path, headers={"Cache-Control": "private, max-age=31536000, immutable"})


@router.post("/mockups/{mockup_id}/approve")
def approve(mockup_id: int, db: Db, user: User) -> dict:
    m = _mockup(db, mockup_id)
    if m.state != "ready":
        raise HTTPException(409, "only Ready mockups can be approved")
    m.approved_by, m.approved_at = user, now()
    return summary(m)


class Exclude(BaseModel):
    reason: str = Field("", max_length=500)


@router.post("/mockups/{mockup_id}/exclude")
def exclude(mockup_id: int, body: Exclude, db: Db, user: User) -> dict:
    m = _mockup(db, mockup_id)
    if m.state == "preparing":
        raise HTTPException(409, "wait until preparation has finished")
    m.state = "excluded"
    m.excluded_by, m.excluded_at, m.exclude_reason = user, now(), body.reason or None
    m.approved_by = m.approved_at = None
    return summary(m)


def _queue_prepare(db: Session, mockups: list[Mockup]) -> list[int]:
    """Queue preparation by the admin's hand: their earlier exclusion and approval no longer stand."""
    queued = set(queue.enqueue_prepare([m.id for m in mockups]))
    for m in mockups:
        if m.id in queued:
            m.state, m.error = "preparing", None
            m.excluded_by = m.excluded_at = m.exclude_reason = None
            m.approved_by = m.approved_at = None
    return sorted(queued)


@router.post("/mockups/{mockup_id}/prepare")
def prepare(mockup_id: int, db: Db) -> dict:
    m = _mockup(db, mockup_id)
    if m.state == "preparing":
        raise HTTPException(409, "already preparing")
    _queue_prepare(db, [m])
    return summary(m)


class Fix(BaseModel):
    corners: list[list[float]] | None = None
    ceiling_in: float | None = None
    strokes: list[dict[str, Any]] = []
    accept: list[str] = []  # issues the owner has judged fine on the renders (engine/prep/fix.py)
    surfaces: dict[str, Any] | None = None  # where the paper goes, in the owner's words
    sharp_edges: bool = False  # the key's own edge where the photo has none to snap to (engine/prep/fix.py)
    reset: bool = False  # drop every earlier fix first


@router.post("/mockups/{mockup_id}/fix")
def fix(mockup_id: int, body: Fix, db: Db, user: User) -> dict:
    """The fixer's inputs: corners and ceiling height replace earlier ones, strokes add to them; then re-prepare
    (cached calls, so no new AI cost unless the inputs changed)."""
    m = _mockup(db, mockup_id)
    if m.state == "preparing":
        raise HTTPException(409, "wait until preparation has finished")
    if m.template_dir is None:
        raise HTTPException(409, "prepare the mockup before fixing it")
    old = {} if body.reset else dict(m.fix_json or {})
    merged = {
        "corners": body.corners or old.get("corners"),
        "ceiling_in": body.ceiling_in or old.get("ceiling_in"),
        "strokes": list(old.get("strokes") or []) + body.strokes,
        "accept": sorted(set(old.get("accept") or []) | set(body.accept)),
        "surfaces": body.surfaces or old.get("surfaces"),
        "sharp_edges": body.sharp_edges or old.get("sharp_edges", False),
    }
    try:
        m.fix_json = validate(merged) or None
    except (ValueError, TypeError, KeyError) as e:
        raise HTTPException(422, str(e)) from e
    m.fixed_by, m.fixed_at = (user, now()) if m.fix_json else (None, None)
    _queue_prepare(db, [m])
    return summary(m)


class PrepareMany(BaseModel):
    ids: list[int] = []
    limit: int = Field(0, ge=0, le=500)  # else: the next `limit` new mockups, by name


@router.post("/mockups/prepare")
def prepare_many(body: PrepareMany, db: Db) -> dict:
    if body.ids:
        rows = list(db.scalars(select(Mockup).where(Mockup.id.in_(body.ids), Mockup.state != "preparing")))
    else:
        q = select(Mockup).where(Mockup.state == "new", Mockup.in_drive).order_by(Mockup.name).limit(body.limit)
        rows = list(db.scalars(q))
    return {"queued": _queue_prepare(db, rows)}


@router.post("/mockups/sync")
def sync() -> dict:
    return {"job": queue.enqueue_sync()}


@router.get("/settings")
def get_settings_(db: Db) -> dict:
    stored = {s.key: s.value_json for s in db.scalars(select(Setting))}
    return DEFAULT_SETTINGS | {k: v for k, v in stored.items() if k in DEFAULT_SETTINGS}


class SettingsUpdate(BaseModel):
    # pattern_repeat_in and ceiling_ft become editable when renders and preparation read them (Phase 3-4)
    auto_prepare: bool | None = None


@router.put("/settings")
def put_settings(body: SettingsUpdate, db: Db) -> dict:
    for key, value in body.model_dump(exclude_none=True).items():
        row = db.get(Setting, key)
        if row is None:
            db.add(Setting(key=key, value_json=value))
        else:
            row.value_json = value
    db.flush()
    return get_settings_(db)


class Choose(BaseModel):
    kind: Literal["mural", "pattern"]
    image: str = Field(description="the design as a base64 JPEG or PNG, at most 1024 px on the long side")


@router.post("/choose")
def choose_(body: Choose, db: Db) -> dict:
    """The 10 picks for a design, in listing order (HANDOVER §6). Describes rooms not described yet (paid, once)."""
    try:
        image = decode(base64.b64decode(body.image, validate=True))
    except (binascii.Error, ValueError) as e:
        raise HTTPException(422, "image is not a base64 JPEG or PNG") from e
    try:
        return choose.choose_for(db, image, body.kind, choose.ai_provider(), get_settings().data_dir)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    except AIError as e:
        raise HTTPException(502, f"the vision model failed: {e}") from e


@router.get("/library/gaps")
def library_gaps(db: Db) -> dict:
    return choose.gaps(db)


app.include_router(router)
