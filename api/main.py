"""REST API (HANDOVER §4.5). Phase 2: the mockup library (list, previews, approve, exclude, prepare, fix, sync).
Phase 3: choosing the 10 for a design, and the library-gaps report. Phase 4: products (new product, review actions,
Save to Drive), the Drive connection and the audit log. Then (10 Dec 2026): what the app spends on AI, and the
errors under the bell (api/alerts.py), including this API's own unhandled ones.

Every route but /health needs `Authorization: Bearer <INTERNAL_API_TOKEN>`: only the web app's server calls the API.
The web app passes the acting user in `X-User-Email`; it's recorded on approvals, exclusions, fixes and in the audit
log: the signed-in account with Google sign-in (one account, no roles; owner, 10 Dec 2026), or the first ADMIN_EMAILS
address behind the web app's password.
"""

import base64
import binascii
import hmac
import json
import logging
import traceback
from collections import Counter
from collections.abc import Iterator
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from api import about, alerts, choose, costs, library, products, queue, shopify_connection, shopify_draft
from api.costs import meter
from api.db import session
from api.drive_write import SCOPES, DriveWriteError, encrypt, exchange_code
from api.models import DEFAULT_SETTINGS, DriveConnection, Mockup, Render, Setting, ShopifyConnection, now
from api.settings import get_settings
from api.shopify import ShopifyError
from api.storage import PREVIEWS, mockup_dir, thumb_name
from engine.ai import AIError
from engine.imaging import decode
from engine.prep.fix import validate

log = logging.getLogger(__name__)
app = FastAPI(title="Mockup Generator API")


@app.exception_handler(Exception)
def server_error(request: Request, exc: Exception) -> JSONResponse:
    """An unhandled error: shown under the bell (one row per route and error type, counted up), then a plain 500."""
    route = getattr(request.scope.get("route"), "path", request.url.path)
    try:
        with session() as db:
            alerts.record(
                db,
                "api",
                f"api:{request.method} {route}:{type(exc).__name__}",
                f"Server error on {request.method} {route}",
                f"{type(exc).__name__}: {exc}",
                "".join(traceback.format_exception(exc)),
            )
    except Exception:  # noqa: BLE001 - recording must never hide the error itself
        log.exception("couldn't record the alert")
    return JSONResponse({"detail": "Internal Server Error"}, status_code=500)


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


# committed when the route returns, before the answer is sent (scope="function"): by default FastAPI ran the commit
# after the client had its 200, so a page refreshed straight after a change could read the old state, and a commit
# that failed was never reported (codebase review A1, 11 Dec 2026)
Db = Annotated[Session, Depends(get_db, scope="function")]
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
        "fixed": bool(set(m.fix_json or {}) - {"accept"}),  # changed by hand, not only judged fine
        "size_only": library.size_only(m),
        "room_check": library.room_check(m),
        "excluded_by_admin": m.excluded_by is not None,
        "error": m.error,
        "template_version": m.template_version,
        "prepared_at": m.prepared_at.isoformat() if m.prepared_at else None,
        "thumb": card_thumb(m),
        "room": (m.descriptor_json or {}).get("room_type"),  # the vision model's room type, for the library cards
        "exclude_reason": m.exclude_reason,
        **preparing(m),
    }


def card_thumb(m: Mockup) -> str | None:
    """The library card's picture: the room with its folder's review design on it (a mural for "For murals", a
    pattern for "For patterns" and "Universal"), so the admin approves real wallpaper (owner, 10 Dec 2026); else the
    checkerboard, else the Drive photo."""
    directory = mockup_dir(get_settings().data_dir, m.id)
    for kind in choose.kinds_of(m.name):
        if (directory / f"preview_{kind}.jpg").is_file():
            return f"thumb_{kind}.jpg"
    return thumb_name(directory)


def preparing(m: Mockup) -> dict[str, Any]:
    """A preparation's job, for the library card: queued, started (and since when), or scheduled, waiting for the AI
    service to come back (and when it's tried again)."""
    if m.state != "preparing":
        return {"job": None, "started_at": None, "retry_at": None}
    job_id = queue.prepare_job_id(m.id)
    status = queue.job_status(job_id)
    started = queue.job_started_at(job_id) if status == "started" else None
    retry = queue.prepare_retry_at(m.id) if status == "scheduled" else None
    return {
        "job": status,
        "started_at": started.isoformat() if started else None,
        "retry_at": retry.isoformat() if retry else None,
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
        "plate_size": size,
        "corners": corners,
        "ceiling_in": (m.fix_json or {}).get("ceiling_in") or metrics.get("ceiling_in"),
        "files": [f for f in PREVIEWS if (folder / f).is_file()],
    }


@router.get("/mockups/{mockup_id}/files/{name}")
def mockup_file(mockup_id: int, name: str, db: Db) -> FileResponse:
    _mockup(db, mockup_id)
    if name not in PREVIEWS:
        raise HTTPException(404, "no such file")
    if name in library.LAZY_THUMBS:
        library.lazy_thumb(mockup_dir(get_settings().data_dir, mockup_id), name)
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
    products.audit(db, user, "mockup.approve", "mockup", m.id)
    return summary(m)


@router.post("/mockups/{mockup_id}/size-ok")
def size_ok(mockup_id: int, db: Db, user: User) -> dict:
    """ "Size looks right": the estimated size, judged on the renders. The mockup becomes Ready; approving is next."""
    m = _mockup(db, mockup_id)
    if not library.size_only(m):
        raise HTTPException(409, "this room has something else to fix")
    library.accept(m, library.SIZE_NOTES)
    m.fixed_by, m.fixed_at = user, now()
    products.audit(db, user, "mockup.size_ok", "mockup", m.id)
    return summary(m)


@router.post("/mockups/{mockup_id}/room-ok")
def room_ok(mockup_id: int, db: Db, user: User) -> dict:
    """ "Room looks right": the blank wall compared with the photo, a false alarm of the plate check. Whatever else is
    wrong stays; without anything, the mockup becomes Ready and approving is next."""
    m = _mockup(db, mockup_id)
    if not library.room_check(m):
        raise HTTPException(409, "this room isn't waiting for that check")
    library.accept(m, {"plate_changed_room"})
    m.fixed_by, m.fixed_at = user, now()
    products.audit(db, user, "mockup.room_ok", "mockup", m.id)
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
    products.audit(db, user, "mockup.exclude", "mockup", m.id, reason=body.reason)
    return summary(m)


def _queue_prepare(db: Session, mockups: list[Mockup], new_plate: bool = False) -> list[int]:
    """Queue preparation by the admin's hand: their earlier exclusion and approval no longer stand."""
    queued = set(queue.enqueue_prepare([m.id for m in mockups], new_plate))
    for m in mockups:
        if m.id in queued:
            m.state, m.error = "preparing", None
            m.excluded_by = m.excluded_at = m.exclude_reason = None
            m.approved_by = m.approved_at = None
    return sorted(queued)


class Prepare(BaseModel):
    new_plate: bool = False  # have the image model clean the photo again (paid), instead of replaying the record


@router.post("/mockups/{mockup_id}/prepare")
def prepare(mockup_id: int, db: Db, body: Prepare | None = None) -> dict:
    m = _mockup(db, mockup_id)
    if m.state == "preparing":
        raise HTTPException(409, "already preparing")
    new_plate = body is not None and body.new_plate
    if new_plate and m.fix_json:  # what the owner accepted, they judged on the old plate's renders
        m.fix_json = {k: v for k, v in m.fix_json.items() if k != "accept"} or None
        if m.fix_json is None:
            m.fixed_by = m.fixed_at = None
    _queue_prepare(db, [m], new_plate)
    return summary(m)


class Fix(BaseModel):
    corners: list[list[float]] | None = None
    ceiling_in: float | None = None
    strokes: list[dict[str, Any]] = []
    accept: list[str] = []  # issues the owner has judged fine on the renders (engine/prep/fix.py)
    surfaces: dict[str, Any] | None = None  # where the paper goes, in the owner's words
    soft_edges: bool | None = None  # the paper's edge soft, not crisp (engine/prep/fix.py); None leaves it as it is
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
        "soft_edges": old.get("soft_edges", False) if body.soft_edges is None else body.soft_edges,
    }
    try:
        m.fix_json = validate(merged) or None
    except (ValueError, TypeError, KeyError) as e:
        raise HTTPException(422, str(e)) from e
    m.fixed_by, m.fixed_at = (user, now()) if m.fix_json else (None, None)
    products.audit(db, user, "mockup.fix", "mockup", m.id, fix=m.fix_json)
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
    """Check Drive now, waiting briefly so the library can say what changed (HANDOVER §7.2)."""
    status, result = queue.sync_drive(wait=20)
    return {"status": status, "result": result}


@router.get("/settings")
def get_settings_(db: Db) -> dict:
    stored = {s.key: s.value_json for s in db.scalars(select(Setting))}
    return DEFAULT_SETTINGS | {k: v for k, v in stored.items() if k in DEFAULT_SETTINGS}


class SettingsUpdate(BaseModel):
    auto_prepare: bool | None = None
    # the repeat a new pattern starts with, and what a pattern without one uses (the same range as a product's)
    pattern_repeat_in: float | None = Field(None, ge=2, le=200)
    export_format: Literal["webp", "jpg"] | None = None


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
        return choose.choose_for(db, image, body.kind, choose.ai_provider(meter("other")), get_settings().data_dir)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    except AIError as e:
        raise HTTPException(502, f"the vision model failed: {e}") from e


@router.get("/about")
def about_() -> dict:
    """How the app is set up, for Settings: the live version, AI models, disk space, slot plan and export sizes."""
    return about.about()


@router.get("/library/gaps")
def library_gaps(db: Db) -> dict:
    return choose.gaps(db)


@router.get("/costs")
def costs_(db: Db, period: Literal["month", "last_month", "30d", "all"] = "month") -> dict:
    """What the app spent on kie.ai and fal.ai in a period (HANDOVER §7.2, Costs), and kie.ai's balance."""
    return costs.summary(db, period)


class WebError(BaseModel):
    key: str = Field(max_length=200)
    title: str = Field(max_length=300)
    message: str = Field("", max_length=1000)
    detail: str = Field("", max_length=8000)
    link: str | None = Field(None, max_length=200)


@router.get("/alerts")
def alerts_(db: Db, limit: int = Query(50, ge=0, le=200)) -> dict:
    """The errors under the bell, newest first, and how many are unread (limit=0 for the count alone)."""
    return alerts.listing(db, limit)


class Seen(BaseModel):
    ids: list[int] = Field(max_length=200)


@router.post("/alerts/seen")
def alerts_seen(body: Seen, db: Db) -> dict:
    """Mark read the alerts the bell's panel showed."""
    return {"seen": alerts.mark_seen(db, body.ids)}


@router.post("/alerts")
def alerts_add(body: WebError, db: Db) -> dict:
    """A server error in the web app (web/instrumentation.ts)."""
    a = alerts.record(db, "web", f"web:{body.key}", body.title, body.message, body.detail, body.link)
    return {"id": a.id if a else None}


# --- Products (Phase 4) ------------------------------------------------------------------------------------------


def _call(fn, *args, **kwargs):
    """Run a products call, mapping its errors to HTTP answers."""
    try:
        return fn(*args, **kwargs)
    except LookupError as e:
        raise HTTPException(404, str(e)) from e
    except products.ProductError as e:
        raise HTTPException(409, str(e)) from e
    except DriveWriteError as e:
        raise HTTPException(502, str(e)) from e


@router.post("/products")
async def create_product(
    request: Request,
    user: User,
    kind: str,
    sku: str,
    name: str,
    filename: str,
    repeat_in: float | None = None,
    rotation: int = 0,
) -> dict:
    """New product: the design file as the raw request body, the rest in the query (rotation: degrees clockwise).
    Queues the picks and renders."""
    data = await request.body()
    with session() as db:
        p = _call(
            products.create_product,
            db,
            data,
            filename,
            kind,
            sku,
            name,
            repeat_in,
            user,
            get_settings().data_dir,
            rotation=rotation,
        )
        db.commit()
        pid = p.id
    queue.enqueue_select(pid)
    with session() as db:
        return products.product_view(db, pid)


@router.get("/products")
def list_products(db: Db, q: str = "") -> dict:
    return {"products": products.list_products(db, q)}


@router.get("/products/{product_id}")
def get_product(product_id: int, db: Db) -> dict:
    return _call(products.product_view, db, product_id)


@router.get("/products/{product_id}/files/{name}")
def product_file(product_id: int, name: str) -> FileResponse:
    path = products.preview_path(get_settings().data_dir, product_id, name)
    if path is None:
        raise HTTPException(404, "no such file")
    return FileResponse(path, headers={"Cache-Control": "private, max-age=31536000, immutable"})


@router.get("/products/{product_id}/design")
def product_design(product_id: int, db: Db) -> FileResponse:
    """The design at most 1024 px, for the product page's thumbnail; the file as uploaded is never served."""
    path = _call(products.design_preview, db, get_settings().data_dir, product_id)
    return FileResponse(path, headers={"Cache-Control": "private, max-age=31536000, immutable"})


@router.get("/products/{product_id}/thumb")
def product_thumb(product_id: int, db: Db) -> FileResponse:
    """The design at most 640 px, for the Products list and grid."""
    path = _call(products.design_thumb, db, get_settings().data_dir, product_id)
    return FileResponse(path, headers={"Cache-Control": "private, max-age=31536000, immutable"})


@router.get("/products/{product_id}/guide/{platform}")
def product_guide(product_id: int, platform: Literal["etsy", "shopify"], db: Db) -> FileResponse:
    """The shop's "How to measure your wall" image with this design, at 1200 px, for the product page."""
    path = _call(products.guide_preview, db, get_settings().data_dir, product_id, platform)
    return FileResponse(path, headers={"Cache-Control": "private, max-age=31536000, immutable"})


@router.post("/products/{product_id}/approve-all")
def approve_all(product_id: int, db: Db, user: User) -> dict:
    _call(products.approve_all, db, product_id, user)
    return products.product_view(db, product_id)


class Rename(BaseModel):
    sku: str
    name: str


@router.post("/products/{product_id}/rename")
def rename_product(product_id: int, body: Rename, db: Db, user: User) -> dict:
    _call(products.rename, db, product_id, body.sku, body.name, user)
    return products.product_view(db, product_id)


@router.post("/products/{product_id}/retry")
def retry_product(product_id: int, db: Db, user: User) -> dict:
    """Pick the rooms again after picking failed."""
    _call(products.retry_select, db, product_id, user)
    db.commit()
    queue.enqueue_select(product_id)
    return products.product_view(db, product_id)


@router.post("/products/{product_id}/save")
def save_product(product_id: int, db: Db, user: User) -> dict:
    """Save to Drive: only now does anything reach Drive (CLAUDE.md non-negotiable 3). An approved image whose room
    changed in the library since goes back to review instead, and nothing is saved (products.start_save)."""
    saving, renders = _call(products.start_save, db, product_id, user)
    db.commit()
    for job in renders:
        queue.enqueue_render(*job)
    if saving:
        queue.enqueue_save(product_id)
    return products.product_view(db, product_id)


@router.post("/products/{product_id}/shopify/look")
def look_at_draft(product_id: int, db: Db) -> dict:
    """Ask Shopify whether the product's finished draft is still there (a read), as its page opens: one deleted there
    can be made again with Save. Returns whether anything changed, so the page knows to load again."""
    return {"changed": _call(shopify_draft.look, db, product_id, shopify_connection.client_for)}


class Decision(BaseModel):
    decision: Literal["approved", "rejected", "pending"]


def _render_product(db: Session, render_id: int) -> int:
    r = db.get(Render, render_id)
    if r is None:
        raise HTTPException(404, "render not found")
    return r.product_id


@router.post("/renders/{render_id}/decision")
def decide(render_id: int, body: Decision, db: Db, user: User) -> dict:
    _call(products.decide, db, render_id, body.decision, user)
    return products.product_view(db, _render_product(db, render_id))


class Swap(BaseModel):
    mockup_id: int


@router.post("/renders/{render_id}/swap")
def swap(render_id: int, body: Swap, db: Db, user: User) -> dict:
    job = _call(products.swap, db, render_id, body.mockup_id, user)
    db.commit()
    queue.enqueue_render(*job)
    return products.product_view(db, _render_product(db, render_id))


@router.get("/renders/{render_id}/choices")
def render_choices(render_id: int, db: Db, all: bool = False) -> dict:  # noqa: A002 - the query parameter's name
    """Swap's candidate rooms for a slot, best first: the best 5, or with `all` every one (Show more)."""
    return _call(products.slot_choices, db, render_id, all)


class Tries(BaseModel):
    mockup_ids: list[int] = Field(max_length=300)


@router.post("/renders/{render_id}/try")
def try_rooms(render_id: int, body: Tries, db: Db) -> dict:
    """Make the previews of candidate rooms in Swap (this product's design on each; the slot doesn't change)."""
    todo = _call(products.request_tries, db, render_id, body.mockup_ids)
    for mid in todo:
        queue.enqueue_try(render_id, mid)
    return {"queued": todo}


class CropMove(BaseModel):
    platform: Literal["etsy", "shopify"]
    x: float
    y: float


class Adjust(BaseModel):
    offset: tuple[float, float] | None = None  # mural: inches from the wallpaper area's top-left
    repeat_in: float | None = None  # pattern
    etsy_shape: Literal["landscape", "portrait", "square"] | None = None
    crop: CropMove | None = None  # the crop box's new top-left, as shares of the photo


@router.post("/renders/{render_id}/adjust")
def adjust(render_id: int, body: Adjust, db: Db, user: User) -> dict:
    job = _call(products.adjust, db, render_id, body.model_dump(exclude_none=True), user)
    db.commit()
    if job:
        queue.enqueue_render(*job)
    if body.crop and body.crop.platform == "shopify" and products.square_to_describe(db, render_id):
        queue.enqueue_squares(_render_product(db, render_id))
    return products.product_view(db, _render_product(db, render_id))


@router.post("/renders/{render_id}/full")
def full_size(render_id: int, db: Db) -> dict:
    job = _call(products.request_full, db, render_id)
    if job:
        queue.enqueue_render(*job, full=True)
    return products.product_view(db, _render_product(db, render_id))


# --- Drive connection (HANDOVER §9) ------------------------------------------------------------------------------


def _drive_view(db: Session) -> dict:
    s = get_settings()
    conn = products.drive_connection(db)
    ready = bool(
        s.auth_google_id and s.auth_google_secret.get_secret_value() and s.app_encryption_key.get_secret_value()
    )
    if conn is None:
        return {"configured": ready, "connected": False, "scopes": SCOPES}
    return {
        "configured": ready,
        "connected": True,
        "scopes": SCOPES,
        "email": conn.google_email,
        "folder_id": conn.output_folder_id,
        "folder_name": conn.output_folder_name,
        "connected_by": conn.connected_by,
        "connected_at": conn.connected_at.isoformat() if conn.connected_at else None,
    }


@router.get("/drive")
def drive_status(db: Db) -> dict:
    return _drive_view(db)


class OAuthCode(BaseModel):
    code: str
    redirect_uri: str


@router.post("/drive/oauth")
def drive_oauth(body: OAuthCode, db: Db, user: User) -> dict:
    """Finish Connect Drive: swap Google's code for a refresh token (stored encrypted). The folder is picked next."""
    s = get_settings()
    got = _call(exchange_code, s.auth_google_id, s.auth_google_secret.get_secret_value(), body.code, body.redirect_uri)
    token_enc = _call(encrypt, s.app_encryption_key.get_secret_value(), got["refresh_token"])
    for old in db.scalars(select(DriveConnection)):
        db.delete(old)  # one connection; the old token is simply forgotten here (nothing changes in Drive)
    db.add(DriveConnection(google_email=got["email"], refresh_token_enc=token_enc, connected_by=user))
    products.audit(db, user, "drive.connect", "drive", None, email=got["email"])
    db.flush()
    return _drive_view(db)


@router.post("/drive/token")
def drive_token(db: Db) -> dict:
    """A short-lived access token for Google Picker in the admin's browser (drive.file scope only)."""
    conn = products.drive_connection(db)
    if conn is None:
        raise HTTPException(409, "connect Drive first")
    token, expires = _call(lambda: products.writer_for(conn).access_token())
    return {"access_token": token, "expires_in": expires}


class Folder(BaseModel):
    folder_id: str = Field(min_length=5, max_length=128)


@router.post("/drive/folder")
def drive_folder(body: Folder, db: Db, user: User) -> dict:
    """The output folder picked in Google Picker; checked that this connection can add files to it."""
    conn = products.drive_connection(db)
    if conn is None:
        raise HTTPException(409, "connect Drive first")
    info = _call(lambda: products.writer_for(conn).folder(body.folder_id))
    if info.get("mimeType") != "application/vnd.google-apps.folder":
        raise HTTPException(422, "pick a folder")
    if not info.get("capabilities", {}).get("canAddChildren"):
        raise HTTPException(409, "this connection can't add files to that folder: pick another, or reconnect")
    conn.output_folder_id, conn.output_folder_name = info["id"], info["name"]
    products.audit(db, user, "drive.folder", "drive", None, folder_id=info["id"], folder_name=info["name"])
    db.flush()
    return _drive_view(db)


@router.delete("/drive")
def drive_disconnect(db: Db, user: User) -> dict:
    """Forget the stored connection (nothing changes in Drive)."""
    for old in db.scalars(select(DriveConnection)):
        db.delete(old)
    products.audit(db, user, "drive.disconnect", "drive", None)
    db.flush()
    return _drive_view(db)


# --- Shopify connection (SHOPIFY_PLAN.md) --------------------------------------------------------------------------


@router.get("/shopify")
def shopify_status(db: Db) -> dict:
    """Settings › Shopify: the store, the app's client ID, the model products, the materials guide, the last Check.
    Never the secret."""
    return shopify_connection.view(db)


class ShopifySetup(BaseModel):
    store: str = Field(max_length=300)
    client_id: str = Field(max_length=128)
    client_secret: str = Field("", max_length=300)  # empty: keep the stored one
    mural_model: str = Field(max_length=500)  # a link, an ID, a handle or a SKU
    pattern_model: str = Field(max_length=500)
    materials: str = Field(max_length=500)  # a link, an ID or a file name in the shop's Files


@router.put("/shopify")
def shopify_save(body: ShopifySetup, db: Db, user: User) -> dict:
    """Connect Shopify, or change the connection: saved only when Check reaches the store and finds both model
    products and the materials guide (nothing changes in Shopify)."""
    try:
        conn = shopify_connection.save(db, body.model_dump(), user)
    except shopify_connection.ShopifySettingsError as e:
        raise HTTPException(409, str(e)) from e
    except ShopifyError as e:
        raise HTTPException(502, f"Not saved: {e}") from e
    products.audit(db, user, "shopify.connect", "shopify", None, store=conn.store, models=conn.models_json)
    return shopify_connection.view(db)


@router.post("/shopify/check")
def shopify_check(db: Db) -> dict:
    """Check the stored connection again: its access, both model products and the materials guide (reads only)."""
    try:
        shopify_connection.recheck(db)
    except shopify_connection.ShopifySettingsError as e:
        raise HTTPException(409, str(e)) from e
    db.flush()
    return shopify_connection.view(db)


@router.delete("/shopify")
def shopify_disconnect(db: Db, user: User) -> dict:
    """Forget the connection (nothing changes in Shopify; drafts already made stay there)."""
    for old in db.scalars(select(ShopifyConnection)):
        db.delete(old)
    products.audit(db, user, "shopify.disconnect", "shopify", None)
    db.flush()
    return shopify_connection.view(db)


app.include_router(router)
