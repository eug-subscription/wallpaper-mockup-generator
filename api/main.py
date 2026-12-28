"""REST API (HANDOVER §4.5). Phase 2: the mockup library (list, previews, approve, exclude, prepare, fix, sync).
Phase 3: choosing the 10 for a design, and the library-gaps report. Phase 4: products (new product, review actions,
Save to Drive), the Drive connection and the audit log. Then (10 Dec 2026): what the app spends on AI, and the
errors under the bell (api/alerts.py), including this API's own unhandled ones; the platform admin's page, and what its
spending cap and pause refuse (api/limits.py).

Every route but /health needs `Authorization: Bearer <INTERNAL_API_TOKEN>`: only the web app's server calls the API.
The web app passes the acting user in `X-User-Email`: the signed-in account with Google sign-in, or the first
ADMIN_EMAILS address behind the web app's password. It's recorded on approvals, exclusions, fixes and in the audit log,
and it decides the workspace (`caller`): a member's own, or the one a platform admin has open (`X-Workspace`, its tag).
An address with none is refused, and `X-Refused` says why. Every route works in that workspace's session (`Db`), so
another's record is "not found", never "forbidden". The browser knows records by their number in the workspace
(`{number}` in the routes, `id` in the answers); internal ids never leave the server.

Whatever changes something also names the workspace its page was opened in (`X-Tab`), and is refused when that's not
the one open now: a tab left open on another workspace never acts on this one. A new route needs a two-workspace test
(CLAUDE.md; tests/test_workspaces.py).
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

from api import (
    about,
    admin,
    alerts,
    choose,
    costs,
    library,
    library_folder,
    limits,
    products,
    queue,
    review_designs,
    shopify_claims,
    shopify_connection,
    shopify_draft,
    workspaces,
)
from api.costs import meter
from api.db import by_number, every_workspace, session, setting_row, tag_of, workspace_of
from api.drive import DriveReader, load_service_account
from api.drive_write import SCOPES, DriveWriteError, encrypt, exchange_code
from api.models import (
    DEFAULT_SETTINGS,
    FUNKY,
    DriveConnection,
    Mockup,
    Product,
    Render,
    Setting,
    ShopifyConnection,
    Workspace,
    now,
)
from api.settings import get_settings
from api.shopify import ShopifyError
from api.storage import PREVIEWS, mockup_dir, thumb_name, without_folders
from engine.ai import AIError
from engine.imaging import decode
from engine.prep.fix import validate

log = logging.getLogger(__name__)
app = FastAPI(title="Mockup Generator API")


@app.exception_handler(Exception)
def server_error(request: Request, exc: Exception) -> JSONResponse:
    """An unhandled error: shown under the bell of the workspace it happened in, or on /admin alone when it was before
    that was known (one row per route and error type, counted up), then a plain 500."""
    route = getattr(request.scope.get("route"), "path", request.url.path)
    ws = getattr(request.state, "workspace", None)
    page = {"/mockups/{number}": "/library", "/products/{number}": "/products"}.get("/".join(route.split("/")[:3]))
    number = request.path_params.get("number")
    try:
        with session(ws) if ws else every_workspace("admin") as db:
            alerts.record(
                db,
                ws,
                "api",
                f"api:{request.method} {route}:{type(exc).__name__}",
                f"Server error on {request.method} {route}",
                f"{type(exc).__name__}: {exc}",
                "".join(traceback.format_exception(exc)),
                f"{page}/{number}" if page and str(number).isdigit() else None,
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


def refusal(reason: str) -> HTTPException:
    """Why the caller may not come in, or not do this: in words, and as a code for the web app."""
    status, said = workspaces.REFUSALS[reason]
    return HTTPException(status, said, headers={"X-Refused": reason})


def signed_in(
    _: Annotated[None, Depends(require_token)],
    x_user_email: Annotated[str, Header()] = "",
    x_workspace: Annotated[str, Header()] = "",
) -> workspaces.Caller:
    """Who's asking, and in which workspace, if any; an address with no access is refused, on every request."""
    try:
        return workspaces.caller(x_user_email, x_workspace)
    except workspaces.Refused as e:
        if not workspaces.admin_emails():
            raise HTTPException(503, "ADMIN_EMAILS is not set") from e
        raise refusal(e.reason) from e


SignedIn = Annotated[workspaces.Caller, Depends(signed_in)]


def caller(request: Request, who: SignedIn, x_tab: Annotated[str, Header()] = "") -> workspaces.Caller:
    """The caller in their workspace, which there must be; and in the one their page was opened in, for whatever changes
    something, and for a page that asks whether it still is."""
    if who.workspace is None:
        raise refusal(workspaces.NONE_OPEN)
    if x_tab != who.tag and (x_tab or request.method not in ("GET", "HEAD")):
        raise refusal(workspaces.OTHER_OPEN)
    request.state.workspace = who.workspace  # for server_error
    return who


def platform_admin(who: SignedIn) -> workspaces.Caller:
    """The platform admin, with or without a workspace open. For anyone else these routes don't exist: the answer is
    the one an address no route has gets."""
    if not who.admin:
        raise HTTPException(404, "Not Found")
    return who


Who = Annotated[workspaces.Caller, Depends(caller)]
Admin = Annotated[workspaces.Caller, Depends(platform_admin)]


def acting_user(who: Who) -> str:
    return who.email


def get_db(who: Who) -> Iterator[Session]:
    with session(who.workspace) as s:
        yield s


def image_address(who: Who, w: str = "") -> None:
    """An image's address carries its workspace's tag (`w`), as the browser keeps the image for a year and two
    workspaces each have a product 1. One of another workspace, in a tab left open, is not found, and not kept. One
    without a tag is from before workspaces: Funky's."""
    if w != who.tag if w else who.workspace != FUNKY:
        raise HTTPException(404, "no such file", headers={"Cache-Control": "no-store"})


# committed when the route returns, before the answer is sent (scope="function"): by default FastAPI ran the commit
# after the client had its 200, so a page refreshed straight after a change could read the old state, and a commit
# that failed was never reported (codebase review A1, 11 Dec 2026)
Db = Annotated[Session, Depends(get_db, scope="function")]
User = Annotated[str, Depends(acting_user)]
router = APIRouter(dependencies=[Depends(require_token), Depends(caller)])
# those that work without a workspace open: who's signed in, and the platform admin's
anywhere = APIRouter(dependencies=[Depends(require_token), Depends(signed_in)])
# the one route without a signed-in address: the web app's own errors
no_one = APIRouter(dependencies=[Depends(require_token)])
KEPT = {"Cache-Control": "private, max-age=31536000, immutable"}


def robot() -> DriveReader:
    """The account that reads library folders."""
    try:
        return DriveReader(load_service_account(get_settings()))
    except (OSError, ValueError) as e:
        raise HTTPException(503, "library folders can't be read: the app's Google account isn't set up") from e


@anywhere.get("/me")
def me(who: SignedIn, x_tab: Annotated[str, Header()] = "") -> dict:
    """The signed-in account and the workspace it works in; for a platform admin, every one it can open, and how many
    errors no workspace caused are unread. The web app asks as someone signs in, for its top bar, and, from a page that
    refreshes itself, whether the workspace it was opened in is still the one open."""
    if x_tab and x_tab != who.tag:
        raise refusal(workspaces.OTHER_OPEN)
    out = {"email": who.email, "admin": who.admin, "workspace": None}
    if who.workspace is not None:
        out["workspace"] = {"tag": who.tag, "name": who.name}
    return out | ({"workspaces": admin.names(), "errors": admin.unread()} if who.admin else {})


def _allowed(db: Session, paid: bool = True) -> None:
    """Refuses what the workspace's spending cap or a pause doesn't allow, in words."""
    try:
        limits.check(db, paid)
    except limits.Stopped as e:
        raise HTTPException(409, str(e)) from e


@router.get("/setup")
def setup(db: Db) -> dict:
    """How far the workspace's setting up has got, for the pages that need it."""
    return workspaces.setup(db)


def _mockup(db: Session, number: int) -> Mockup:
    m = by_number(db, Mockup, number)
    if m is None:
        raise HTTPException(404, "mockup not found")
    return m


def _product(db: Session, number: int) -> Product:
    p = by_number(db, Product, number)
    if p is None:
        raise HTTPException(404, "product not found")
    return p


def _render(db: Session, number: int) -> Render:
    r = by_number(db, Render, number)
    if r is None:
        raise HTTPException(404, "render not found")
    return r


def summary(db: Session, m: Mockup) -> dict[str, Any]:
    return {
        "id": m.number,
        "tag": tag_of(db),  # its workspace's, in its images' addresses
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
        "error": without_folders(get_settings().data_dir, m.error),
        # why the last preparation was stopped before it changed anything
        "stopped": limits.WHY[m.stopped] if m.stopped else None,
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
    return {"counts": dict(counts), "mockups": [summary(db, m) for m in rows]}


@router.get("/mockups/{number}")
def get_mockup(number: int, db: Db) -> dict:
    m = _mockup(db, number)
    size, corners = _plate_corners(m)
    folder = mockup_dir(get_settings().data_dir, m.id)
    metrics = m.metrics_json or {}
    return summary(db, m) | {
        "drive_file_id": m.drive_file_id,
        "width": m.width,
        "height": m.height,
        "descriptor": m.descriptor_json,
        "metrics": metrics,
        "fix": m.fix_json,
        "fixed_by": workspaces.shown_as(db, m.fixed_by),
        "fixed_at": m.fixed_at.isoformat() if m.fixed_at else None,
        "approved_by": workspaces.shown_as(db, m.approved_by),
        "approved_at": m.approved_at.isoformat() if m.approved_at else None,
        "excluded_by": workspaces.shown_as(db, m.excluded_by),
        "plate_size": size,
        "corners": corners,
        "ceiling_in": (m.fix_json or {}).get("ceiling_in") or metrics.get("ceiling_in"),
        "files": [f for f in PREVIEWS if (folder / f).is_file()],
    }


@router.get("/mockups/{number}/files/{name}", dependencies=[Depends(image_address)])
def mockup_file(number: int, name: str, db: Db) -> FileResponse:
    directory = mockup_dir(get_settings().data_dir, _mockup(db, number).id)
    if name not in PREVIEWS:
        raise HTTPException(404, "no such file")
    if name in library.LAZY_THUMBS:
        library.lazy_thumb(directory, name)
    path = directory / name
    if not path.is_file():
        raise HTTPException(404, "no such file")
    return FileResponse(path, headers=KEPT)


@router.post("/mockups/{number}/approve")
def approve(number: int, db: Db, user: User) -> dict:
    m = _mockup(db, number)
    if m.state != "ready":
        raise HTTPException(409, "only Ready mockups can be approved")
    m.approved_by, m.approved_at = user, now()
    products.audit(db, user, "mockup.approve", "mockup", m.id)
    return summary(db, m)


@router.post("/mockups/{number}/size-ok")
def size_ok(number: int, db: Db, user: User) -> dict:
    """ "Size looks right": the estimated size, judged on the renders. The mockup becomes Ready; approving is next."""
    m = _mockup(db, number)
    if not library.size_only(m):
        raise HTTPException(409, "this room has something else to fix")
    library.accept(m, library.SIZE_NOTES)
    m.fixed_by, m.fixed_at = user, now()
    products.audit(db, user, "mockup.size_ok", "mockup", m.id)
    return summary(db, m)


@router.post("/mockups/{number}/room-ok")
def room_ok(number: int, db: Db, user: User) -> dict:
    """ "Room looks right": the blank wall compared with the photo, a false alarm of the plate check. Whatever else is
    wrong stays; without anything, the mockup becomes Ready and approving is next."""
    m = _mockup(db, number)
    if not library.room_check(m):
        raise HTTPException(409, "this room isn't waiting for that check")
    library.accept(m, {"plate_changed_room"})
    m.fixed_by, m.fixed_at = user, now()
    products.audit(db, user, "mockup.room_ok", "mockup", m.id)
    return summary(db, m)


class Exclude(BaseModel):
    reason: str = Field("", max_length=500)


@router.post("/mockups/{number}/exclude")
def exclude(number: int, body: Exclude, db: Db, user: User) -> dict:
    m = _mockup(db, number)
    if m.state == "preparing":
        raise HTTPException(409, "wait until preparation has finished")
    m.state = "excluded"
    m.excluded_by, m.excluded_at, m.exclude_reason = user, now(), body.reason or None
    m.approved_by = m.approved_at = None
    products.audit(db, user, "mockup.exclude", "mockup", m.id, reason=body.reason)
    return summary(db, m)


class Prepare(BaseModel):
    new_plate: bool = False  # have the image model clean the photo again (paid), instead of replaying the record


@router.post("/mockups/{number}/prepare")
def prepare(number: int, db: Db, body: Prepare | None = None) -> dict:
    m = _mockup(db, number)
    if m.state == "preparing":
        raise HTTPException(409, "already preparing")
    new_plate = body is not None and body.new_plate
    paid, was = new_plate or not library.replays(m), library.as_it_is(m)
    _allowed(db, paid)
    if new_plate and m.fix_json:  # what the owner accepted, they judged on the old plate's renders
        m.fix_json = {k: v for k, v in m.fix_json.items() if k != "accept"} or None
        if m.fix_json is None:
            m.fixed_by = m.fixed_at = None
    library.queue_up(db, [m], by_hand=True, was=was, paid=paid, new_plate=new_plate)
    return summary(db, m)


class Fix(BaseModel):
    corners: list[list[float]] | None = None
    ceiling_in: float | None = None
    strokes: list[dict[str, Any]] = []
    accept: list[str] = []  # issues the owner has judged fine on the renders (engine/prep/fix.py)
    surfaces: dict[str, Any] | None = None  # where the paper goes, in the owner's words
    soft_edges: bool | None = None  # the paper's edge soft, not crisp (engine/prep/fix.py); None leaves it as it is
    reset: bool = False  # drop every earlier fix first


@router.post("/mockups/{number}/fix")
def fix(number: int, body: Fix, db: Db, user: User) -> dict:
    """The fixer's inputs: corners and ceiling height replace earlier ones, strokes add to them; then re-prepare
    (its saved AI answers, so it's free, unless the fix changes where the paper goes)."""
    m = _mockup(db, number)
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
        new = validate(merged) or None
    except (ValueError, TypeError, KeyError) as e:
        raise HTTPException(422, str(e)) from e
    where = (new or {}).get("surfaces")  # the paper goes somewhere else: a new key, and maybe a new plate
    paid, was = where is not None and where != (m.fix_json or {}).get("surfaces"), library.as_it_is(m)
    _allowed(db, paid)
    m.fix_json = new
    m.fixed_by, m.fixed_at = (user, now()) if m.fix_json else (None, None)
    products.audit(db, user, "mockup.fix", "mockup", m.id, fix=m.fix_json)
    library.queue_up(db, [m], by_hand=True, was=was, paid=paid)
    return summary(db, m)


class PrepareMany(BaseModel):
    ids: list[int] = []
    limit: int = Field(0, ge=0, le=500)  # else: the next `limit` new mockups, by name


@router.post("/mockups/prepare")
def prepare_many(body: PrepareMany, db: Db) -> dict:
    if body.ids:
        rows = list(db.scalars(select(Mockup).where(Mockup.number.in_(body.ids), Mockup.state != "preparing")))
    else:
        q = select(Mockup).where(Mockup.state == "new", Mockup.in_drive).order_by(Mockup.name).limit(body.limit)
        rows = list(db.scalars(q))
    _allowed(db, paid=not all(map(library.replays, rows)))
    return {"queued": sorted(m.number for m in library.queue_up(db, rows, by_hand=True))}


@router.post("/mockups/sync")
def sync(db: Db) -> dict:
    """Check the workspace's library folder in Drive now, waiting briefly so the library can say what changed
    (HANDOVER §7.2)."""
    ws = workspace_of(db)
    if not db.get(Workspace, ws).library_folder_id:
        raise HTTPException(409, "no library folder is set yet")
    _allowed(db, paid=False)
    db.commit()  # nothing held in the database while the sync runs
    status, result = queue.sync_drive(ws, wait=20)
    return {"status": status, "result": result}


@router.get("/settings")
def get_settings_(db: Db) -> dict:
    stored = {s.key: s.value_json for s in db.scalars(select(Setting))}
    ws = db.get(Workspace, workspace_of(db))
    shops = {"etsy_shop_name": ws.etsy_shop_name, "shopify_shop_name": ws.shopify_shop_name}
    return DEFAULT_SETTINGS | {k: v for k, v in stored.items() if k in DEFAULT_SETTINGS} | shops


class SettingsUpdate(BaseModel):
    auto_prepare: bool | None = None
    # the repeat a new pattern starts with, and what a pattern without one uses (the same range as a product's)
    pattern_repeat_in: float | None = Field(None, ge=2, le=200)
    export_format: Literal["webp", "jpg"] | None = None
    # the names it sells under, shown on the review screen; empty: none
    etsy_shop_name: str | None = Field(None, max_length=200)
    shopify_shop_name: str | None = Field(None, max_length=200)


@router.put("/settings")
def put_settings(body: SettingsUpdate, db: Db) -> dict:
    for key, value in body.model_dump(exclude_none=True).items():
        if key.endswith("_shop_name"):
            setattr(db.get(Workspace, workspace_of(db)), key, " ".join(value.split()))
            continue
        row = setting_row(db, key)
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
    _allowed(db)
    try:
        image = decode(base64.b64decode(body.image, validate=True))
    except (binascii.Error, ValueError) as e:
        raise HTTPException(422, "image is not a base64 JPEG or PNG") from e
    try:
        ai = choose.ai_provider(workspace_of(db), meter(workspace_of(db), "other"))
        return choose.choose_for(db, image, body.kind, ai, get_settings().data_dir)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    except AIError as e:
        raise HTTPException(502, f"the vision model failed: {e}") from e


@router.get("/about")
def about_() -> dict:
    """How the app makes its products, for Settings: slot plan, export sizes, ceiling, clean-up. The server's own
    figures are the platform admin's (/admin/server)."""
    return about.about()


@router.get("/library/gaps")
def library_gaps(db: Db) -> dict:
    return choose.gaps(db)


@router.get("/costs")
def costs_(db: Db, period: Literal["month", "last_month", "30d", "all"] = "month") -> dict:
    """What the workspace spent on kie.ai and fal.ai in a period (HANDOVER §7.2, Costs)."""
    return costs.summary(db, period)


class WebError(BaseModel):
    key: str = Field(max_length=200)
    title: str = Field(max_length=300)
    message: str = Field("", max_length=1000)
    detail: str = Field("", max_length=8000)
    link: str | None = Field(None, max_length=200)


@router.get("/alerts")
def alerts_(db: Db, limit: int = Query(50, ge=0, le=200)) -> dict:
    """The errors under the bell, newest first, and how many are unread (limit=0 for the count alone): the workspace's
    own, whoever looks. /admin/errors has them all, in full."""
    return alerts.listing(db, limit)


class Seen(BaseModel):
    ids: list[int] = Field(max_length=200)


@router.post("/alerts/seen")
def alerts_seen(body: Seen, db: Db, who: Who) -> dict:
    """Mark read the alerts the bell's panel showed. A platform admin looking at a workspace leaves them unread for its
    members."""
    return {"seen": alerts.mark_seen(db, body.ids) if who.member else 0}


@no_one.post("/alerts")
def alerts_add(body: WebError) -> dict:
    """A server error in the web app (web/instrumentation.ts): it arrives without the signed-in address, so it's for
    /admin."""
    with every_workspace("admin") as db:
        alerts.record(db, None, "web", f"web:{body.key}", body.title, body.message, body.detail, body.link)
    return {"recorded": True}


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
    who: Who,
    kind: str,
    sku: str,
    name: str,
    filename: str,
    repeat_in: float | None = None,
    rotation: int = 0,
) -> dict:
    """New product: the design file as the raw request body, the rest in the query (rotation: degrees clockwise).
    Queues the picks and renders."""
    with session(who.workspace) as db:
        _allowed(db)
    data = await request.body()
    with session(who.workspace) as db:
        p = _call(
            products.create_product,
            db,
            data,
            filename,
            kind,
            sku,
            name,
            repeat_in,
            who.email,
            get_settings().data_dir,
            rotation=rotation,
        )
        db.commit()
        pid, number = p.id, p.number
    queue.enqueue_select(who.workspace, pid, number)
    with session(who.workspace) as db:
        return products.product_view(db, pid)


@router.get("/products")
def list_products(db: Db, q: str = "") -> dict:
    return {"products": products.list_products(db, q)}


@router.get("/products/{number}")
def get_product(number: int, db: Db) -> dict:
    return products.product_view(db, _product(db, number).id)


@router.get("/products/{number}/files/{name}", dependencies=[Depends(image_address)])
def product_file(number: int, name: str, db: Db) -> FileResponse:
    path = products.preview_path(db, get_settings().data_dir, _product(db, number).id, name)
    if path is None:
        raise HTTPException(404, "no such file")
    return FileResponse(path, headers=KEPT)


@router.get("/products/{number}/design", dependencies=[Depends(image_address)])
def product_design(number: int, db: Db) -> FileResponse:
    """The design at most 1024 px, for the product page's thumbnail; the file as uploaded is never served."""
    path = _call(products.design_preview, db, get_settings().data_dir, _product(db, number).id)
    return FileResponse(path, headers=KEPT)


@router.get("/products/{number}/thumb", dependencies=[Depends(image_address)])
def product_thumb(number: int, db: Db) -> FileResponse:
    """The design at most 640 px, for the Products list and grid."""
    path = _call(products.design_thumb, db, get_settings().data_dir, _product(db, number).id)
    return FileResponse(path, headers=KEPT)


@router.get("/products/{number}/guide/{platform}", dependencies=[Depends(image_address)])
def product_guide(number: int, platform: Literal["etsy", "shopify"], db: Db) -> FileResponse:
    """The shop's "How to measure your wall" image with this design, at 1200 px, for the product page."""
    path = _call(products.guide_preview, db, get_settings().data_dir, _product(db, number).id, platform)
    return FileResponse(path, headers=KEPT)


@router.post("/products/{number}/approve-all")
def approve_all(number: int, db: Db, user: User) -> dict:
    product_id = _product(db, number).id
    _call(products.approve_all, db, product_id, user)
    return products.product_view(db, product_id)


class Rename(BaseModel):
    sku: str
    name: str


@router.post("/products/{number}/rename")
def rename_product(number: int, body: Rename, db: Db, user: User) -> dict:
    product_id = _product(db, number).id
    _call(products.rename, db, product_id, body.sku, body.name, user)
    return products.product_view(db, product_id)


@router.post("/products/{number}/retry")
def retry_product(number: int, db: Db, user: User) -> dict:
    """Pick the rooms again after picking failed."""
    product_id = _product(db, number).id
    _allowed(db)
    _call(products.retry_select, db, product_id, user)
    db.commit()
    queue.enqueue_select(workspace_of(db), product_id, number)
    return products.product_view(db, product_id)


@router.post("/products/{number}/save")
def save_product(number: int, db: Db, user: User) -> dict:
    """Save to Drive: only now does anything reach Drive (CLAUDE.md non-negotiable 3). An approved image whose room
    changed in the library since goes back to review instead, and nothing is saved (products.start_save)."""
    product_id = _product(db, number).id
    _allowed(db, paid=False)
    saving, renders = _call(products.start_save, db, product_id, user)
    db.commit()
    for job in renders:
        queue.enqueue_render(workspace_of(db), *job, number)
    if saving:
        queue.enqueue_save(workspace_of(db), product_id, number)
    return products.product_view(db, product_id)


@router.post("/products/{number}/shopify/look")
def look_at_draft(number: int, db: Db) -> dict:
    """Ask Shopify whether the product's finished draft is still there (a read), as its page opens: one deleted there
    can be made again with Save. Returns whether anything changed, so the page knows to load again."""
    return {"changed": _call(shopify_draft.look, db, _product(db, number).id, shopify_connection.client_for)}


class Decision(BaseModel):
    decision: Literal["approved", "rejected", "pending"]


def _queue_render(db: Session, job: tuple[int, int], r: Render, full: bool = False) -> None:
    number = db.get(Product, r.product_id).number
    queue.enqueue_render(workspace_of(db), *job, number, full=full)


@router.post("/renders/{number}/decision")
def decide(number: int, body: Decision, db: Db, user: User) -> dict:
    r = _render(db, number)
    _call(products.decide, db, r.id, body.decision, user)
    return products.product_view(db, r.product_id)


class Swap(BaseModel):
    mockup_id: int


@router.post("/renders/{number}/swap")
def swap(number: int, body: Swap, db: Db, user: User) -> dict:
    r = _render(db, number)
    job = _call(products.swap, db, r.id, body.mockup_id, user)
    db.commit()
    _queue_render(db, job, r)
    return products.product_view(db, r.product_id)


@router.get("/renders/{number}/choices")
def render_choices(number: int, db: Db, all: bool = False) -> dict:  # noqa: A002 - the query parameter's name
    """Swap's candidate rooms for a slot, best first: the best 5, or with `all` every one (Show more)."""
    return _call(products.slot_choices, db, _render(db, number).id, all)


class Tries(BaseModel):
    mockup_ids: list[int] = Field(max_length=300)


@router.post("/renders/{number}/try")
def try_rooms(number: int, body: Tries, db: Db) -> dict:
    """Make the previews of candidate rooms in Swap (this product's design on each; the slot doesn't change)."""
    r = _render(db, number)
    todo = _call(products.request_tries, db, r.id, body.mockup_ids)
    for mid in todo.values():
        queue.enqueue_try(workspace_of(db), r.id, mid, db.get(Product, r.product_id).number)
    return {"queued": list(todo)}


class CropMove(BaseModel):
    platform: Literal["etsy", "shopify"]
    x: float
    y: float


class Adjust(BaseModel):
    offset: tuple[float, float] | None = None  # mural: inches from the wallpaper area's top-left
    repeat_in: float | None = None  # pattern
    etsy_shape: Literal["landscape", "portrait", "square"] | None = None
    crop: CropMove | None = None  # the crop box's new top-left, as shares of the photo


@router.post("/renders/{number}/adjust")
def adjust(number: int, body: Adjust, db: Db, user: User) -> dict:
    r = _render(db, number)
    job = _call(products.adjust, db, r.id, body.model_dump(exclude_none=True), user)
    db.commit()
    if job:
        _queue_render(db, job, r)
    if body.crop and body.crop.platform == "shopify" and products.square_to_describe(db, r.id):
        queue.enqueue_squares(workspace_of(db), r.product_id, db.get(Product, r.product_id).number)
    return products.product_view(db, r.product_id)


@router.post("/renders/{number}/full")
def full_size(number: int, db: Db) -> dict:
    r = _render(db, number)
    job = _call(products.request_full, db, r.id)
    if job:
        _queue_render(db, job, r, full=True)
    return products.product_view(db, r.product_id)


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
        "connected_by": workspaces.shown_as(db, conn.connected_by),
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
        db.delete(old)  # one a workspace; the old token is simply forgotten here (nothing changes in Drive)
    db.flush()  # before the new one: the database holds a workspace to one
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
    ws = db.get(Workspace, workspace_of(db))
    if body.folder_id in (ws.library_folder_id, ws.new_folder_id):  # saved images would be taken for room photos
        raise HTTPException(409, "that's the library folder: finished products need a folder of their own")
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


# --- Library folder ------------------------------------------------------------------------------------------------


def _folder_call(fn, *args):
    try:
        return fn(*args)
    except library_folder.LibraryFolderError as e:
        raise HTTPException(409, str(e)) from e
    except DriveWriteError as e:
        raise HTTPException(502, str(e)) from e


@router.get("/library/folder")
def library_folder_(db: Db) -> dict:
    """Settings › Library: the folder rooms come from, one picked to replace it, and the address to share it with."""
    return library_folder.view(db)


@router.post("/library/folder")
def library_folder_pick(body: Folder, db: Db, user: User) -> dict:
    """The folder picked in Google Picker. Nothing uses it until it's checked, and confirmed if it replaces one."""
    conn = products.drive_connection(db)
    if conn is None:
        raise HTTPException(409, "connect Drive first")
    picked = _folder_call(library_folder.pick, db, body.folder_id, _call(products.writer_for, conn))
    products.audit(db, user, "library.pick", "library", None, folder_id=picked["id"], folder_name=picked["name"])
    return library_folder.view(db)


@router.delete("/library/folder")
def library_folder_cancel(db: Db, user: User) -> dict:
    """Forget the picked folder; the library stays as it is."""
    library_folder.cancel(db)
    products.audit(db, user, "library.cancel", "library", None)
    return library_folder.view(db)


def _switched(db: Session, user: str, result: dict) -> dict:
    """The library is another folder now: its first sync starts straight away."""
    if result["switched"]:
        said = {"folder_id": result["folder"]["id"], "leaving": result["leaving"]}
        products.audit(db, user, "library.switch", "library", None, **said)
        db.commit()
        queue.enqueue_sync(workspace_of(db))
    return result


@router.post("/library/check")
def library_check(db: Db, user: User) -> dict:
    """What the picked folder has in it, and what would go if it became the library; the first one becomes it now."""
    return _switched(db, user, _folder_call(library_folder.check, db, robot()))


class Confirm(BaseModel):
    folder_id: str = Field(min_length=5, max_length=128)
    leaving: int = Field(ge=0)  # how many prepared mockups the shop was told would be deleted


@router.post("/library/confirm")
def library_confirm(body: Confirm, db: Db, user: User) -> dict:
    """The checked folder becomes the library; mockups whose photo isn't in it go at the sync that follows."""
    return _switched(db, user, _folder_call(library_folder.confirm, db, robot(), body.folder_id, body.leaving))


# --- Review designs --------------------------------------------------------------------------------------------------

Kind = Literal["pattern", "mural"]


def _review_call(fn, *args):
    try:
        return fn(*args)
    except LookupError as e:
        raise HTTPException(404, str(e)) from e
    except review_designs.ReviewDesignError as e:
        raise HTTPException(409, str(e)) from e


@router.get("/review-designs")
def review_designs_(db: Db) -> dict:
    """The designs the library's rooms are shown with, by kind."""
    return review_designs.view(db, get_settings().data_dir)


@router.post("/review-designs/{kind}")
async def review_design_add(kind: Kind, filename: str, request: Request, who: Who) -> dict:
    """Add one: the file as the raw request body."""
    data = await request.body()
    with session(who.workspace) as db:
        _review_call(review_designs.add, db, get_settings().data_dir, kind, filename, data)
        products.audit(db, who.email, "review_design.add", "review_design", None, kind=kind, name=filename[:300])
        return review_designs.view(db, get_settings().data_dir)


@router.get("/review-designs/{kind}/{name}", dependencies=[Depends(image_address)])
def review_design_file(kind: Kind, name: str, db: Db) -> FileResponse:
    """One at most 640 px, for Settings."""
    path = _review_call(review_designs.thumb, db, get_settings().data_dir, kind, name)
    return FileResponse(path, headers=KEPT, media_type="image/jpeg")


@router.delete("/review-designs/{kind}/{name}")
def review_design_remove(kind: Kind, name: str, db: Db, user: User) -> dict:
    _review_call(review_designs.remove, db, get_settings().data_dir, kind, name)
    products.audit(db, user, "review_design.remove", "review_design", None, kind=kind, name=name)
    return review_designs.view(db, get_settings().data_dir)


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


@router.get("/shopify/claims")
def shopify_claims_(db: Db) -> dict:
    """Settings › On every Shopify draft: what the shop says on each, and whether it has set that at all."""
    return shopify_claims.view(db)


@router.get("/shopify/lists")
def shopify_lists(db: Db) -> dict:
    """What the shop can choose from for them, read from its store: its tags, and its category fields' entries."""
    conn = shopify_draft.connection(db)
    if conn is None:
        raise HTTPException(409, "connect Shopify first")
    try:
        lists = shopify_draft.shop_lists(shopify_connection.client_for(conn))
    except ShopifyError as e:
        raise HTTPException(502, str(e)) from e
    return {k: sorted(lists[k], key=str.casefold) for k in ("methods", "materials", "sustainability", "tags")}


class ShopifyClaims(BaseModel):
    methods: list[str] = []
    materials: list[str] = []
    sustainability: list[str] = []
    meta_ending: str = Field("", max_length=300)
    stock: int | None = None
    tags: list[str] = []
    tags_not_kids: list[str] = []
    guide_alt: str = Field("", max_length=500)
    spelling: Literal["us", "uk"]


@router.put("/shopify/claims")
def shopify_claims_save(body: ShopifyClaims, db: Db, user: User) -> dict:
    """Set them, all at once, for the drafts made from now on (nothing changes in Shopify)."""
    try:
        shopify_claims.save(db, body.model_dump())
    except shopify_claims.ClaimsError as e:
        raise HTTPException(409, str(e)) from e
    view = shopify_claims.view(db)
    products.audit(db, user, "shopify.claims", "shopify", None, claims=view)
    return view


# --- The platform admin's page (WORKSPACES_PLAN.md) ------------------------------------------------------------------


def _admin_call(fn, *args) -> dict:
    """Do it, then every workspace as it is now."""
    try:
        fn(*args)
    except LookupError as e:
        raise HTTPException(404, str(e)) from e
    except admin.AdminError as e:
        raise HTTPException(409, str(e)) from e
    return {"workspaces": admin.listing()}


@anywhere.get("/admin/workspaces")
def admin_workspaces(_: Admin) -> dict:
    """Every workspace: its members, and how far its setting up has got."""
    return {"workspaces": admin.listing()}


class WorkspaceName(BaseModel):
    name: str = Field(max_length=200)


@anywhere.post("/admin/workspaces")
def admin_create(body: WorkspaceName, who: Admin) -> dict:
    return _admin_call(admin.create, body.name, who.email)


@anywhere.put("/admin/workspaces/{tag}")
def admin_rename(tag: str, body: WorkspaceName, who: Admin) -> dict:
    return _admin_call(admin.rename, tag, body.name, who.email)


class Cap(BaseModel):
    usd: float | None = Field(ge=0, le=100_000, allow_inf_nan=False)  # a month; None: no limit


@anywhere.put("/admin/workspaces/{tag}/cap")
def admin_cap(tag: str, body: Cap, who: Admin) -> dict:
    """Its spending cap, from now on: at one it has passed already, preparations and picks stop at once."""
    return _admin_call(admin.set_cap, tag, body.usd, who.email)


class Pause(BaseModel):
    paused: bool


@anywhere.put("/admin/workspaces/{tag}/pause")
def admin_pause(tag: str, body: Pause, who: Admin) -> dict:
    """Keep its members out and stop its work, or let them in again."""
    return _admin_call(admin.set_paused, tag, body.paused, who.email)


Platform = Literal["etsy", "shopify"]


@anywhere.put("/admin/workspaces/{tag}/guides/{platform}")
async def admin_guide(tag: str, platform: Platform, request: Request, who: Admin) -> dict:
    """The template of its "How to measure your wall" image for a shop: the file as the raw request body."""
    return _admin_call(admin.set_guide, get_settings().data_dir, tag, platform, await request.body(), who.email)


@anywhere.delete("/admin/workspaces/{tag}/guides/{platform}")
def admin_remove_guide(tag: str, platform: Platform, who: Admin) -> dict:
    return _admin_call(admin.remove_guide, get_settings().data_dir, tag, platform, who.email)


@anywhere.get("/admin/costs")
def admin_costs(_: Admin, period: Literal["month", "last_month", "30d", "all"] = "month") -> dict:
    """Every workspace's spending side by side, the total, and kie.ai's balance."""
    return admin.spending(period)


@anywhere.get("/admin/errors")
def admin_errors(_: Admin, of: str = "", limit: int = Query(100, ge=1, le=200)) -> dict:
    """Errors in full, newest first: everyone's, one workspace's (`of`, its tag) or the server's own (`of=server`)."""
    try:
        return admin.errors(of, limit)
    except LookupError as e:
        raise HTTPException(404, str(e)) from e


@anywhere.post("/admin/errors/seen")
def admin_errors_seen(body: Seen, _: Admin) -> dict:
    """Mark read those of the server's own that were shown. A workspace's are its members' to read."""
    return {"seen": admin.mark_seen(body.ids)}


@anywhere.get("/admin/server")
def admin_server(_: Admin) -> dict:
    """The live version, the AI models, the disk space, and how clearing the cache goes."""
    return about.server()


@anywhere.post("/admin/cache/clear")
def admin_clear_cache(_: Admin) -> dict:
    """Queue the clearing of cached photos that rooms have too (api/saved_twice.py). Nothing while one is under way."""
    queue.enqueue_clear_cache()
    return {"clearing": queue.cache_clearing()}


class Member(BaseModel):
    email: str = Field(max_length=320)


@anywhere.post("/admin/workspaces/{tag}/members")
def admin_add_member(tag: str, body: Member, who: Admin) -> dict:
    return _admin_call(admin.add_member, tag, body.email, who.email)


@anywhere.delete("/admin/workspaces/{tag}/members/{email}")
def admin_remove_member(tag: str, email: str, who: Admin) -> dict:
    return _admin_call(admin.remove_member, tag, email, who.email)


app.include_router(router)
app.include_router(anywhere)
app.include_router(no_one)
