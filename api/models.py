"""Database model (HANDOVER §4.4): users, settings and mockups (Phase 2); products, their renders, the Drive
connection and the audit log (Phase 4); the paid AI calls and the errors under the bell (10 Dec 2026); workspaces, which
own all of these (WORKSPACES_PLAN.md, step 1). Change it only together with an Alembic migration (api/migrations)."""

import secrets
from datetime import UTC, datetime
from typing import Any, ClassVar

from sqlalchemy import JSON, DateTime, ForeignKey, String, Text, UniqueConstraint, func
from sqlalchemy.orm import DeclarativeBase, Mapped, declared_attr, mapped_column

# Funky Designs' workspace, made by migration 0009: everything from before workspaces is its, a job queued or an image
# address made then included
FUNKY = 1

MOCKUP_STATES = ("new", "preparing", "ready", "needs_fix", "excluded", "failed")
PRODUCT_STATES = ("selecting", "rendering", "review", "saving", "saved", "failed")  # HANDOVER §7.3
RENDER_STATES = ("queued", "rendering", "done", "failed", "qa_failed", "empty")  # empty: no room left for the slot
DECISIONS = ("pending", "approved", "rejected")

# Defaults seeded by the first migration (HANDOVER §4.4); changed later on the settings page.
DEFAULT_SETTINGS: dict[str, Any] = {
    "pattern_repeat_in": 28.0,
    # prepare new Drive files on each sync; off until the whole library is prepared (owner, 8 Dec 2026)
    "auto_prepare": False,
    # the Drive files' format: webp, or jpg to switch back (owner, 10 Dec 2026)
    "export_format": "webp",
}


def now() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    type_annotation_map = {dict[str, Any]: JSON, list[str]: JSON, datetime: DateTime(timezone=True)}


class Workspace(Base):
    """One business using the app (WORKSPACES_PLAN.md). It owns every record below, and never learns of another's."""

    __tablename__ = "workspaces"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    # in its images' addresses, which the browser keeps for a year: random, so it says nothing of other workspaces
    tag: Mapped[str] = mapped_column(String(32), unique=True, default=lambda: secrets.token_hex(8))
    library_folder_id: Mapped[str | None] = mapped_column(String(128))  # its room photos in Drive; None: not picked
    library_folder_name: Mapped[str | None] = mapped_column(String(400))  # None for Funky's until it's checked
    # the folder picked to be the library next: nothing uses it until it's checked and confirmed (api/library_folder.py)
    new_folder_id: Mapped[str | None] = mapped_column(String(128))
    new_folder_name: Mapped[str | None] = mapped_column(String(400))
    etsy_shop_name: Mapped[str] = mapped_column(String(200), default="")
    shopify_shop_name: Mapped[str] = mapped_column(String(200), default="")
    spending_cap_usd: Mapped[float | None]  # a month, on AI; None: no limit (api/limits.py)
    paused: Mapped[bool] = mapped_column(default=False)  # its members are kept out, and nothing is synced or prepared
    # the last number given to a record of each kind (Numbered): only ever goes up, so no number is used twice
    last_mockup: Mapped[int] = mapped_column(default=0)
    last_product: Mapped[int] = mapped_column(default=0)
    last_render: Mapped[int] = mapped_column(default=0)
    last_alert: Mapped[int] = mapped_column(default=0)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Owned:
    """A record of one workspace. api/db.py fills in `workspace_id` from the session and hides every other
    workspace's records from it."""

    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id"))


class Numbered(Owned):
    """A record the browser knows by its `number`, counted per workspace from 1 (api/db.py gives it out). The internal
    `id`, used on disk and by jobs, never leaves the server."""

    counter: ClassVar[str]  # the Workspace column that counts them
    number: Mapped[int]

    @declared_attr.directive
    def __table_args__(cls) -> tuple:
        return (UniqueConstraint("workspace_id", "number", name=f"uq_{cls.__tablename__}_number"),)


class User(Owned, Base):
    """A member: a Google account that signs in to one workspace, added by the platform admin on /admin, its address in
    lower case. One taken out stays with `active` off, so what they did still shows their name (api/workspaces.py
    `shown_as`). ADMIN_EMAILS' accounts are here only when they're members too."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(320), unique=True)
    name: Mapped[str] = mapped_column(String(200), default="")
    role: Mapped[str] = mapped_column(String(16), default="operator")  # admin | operator
    active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Setting(Owned, Base):
    __tablename__ = "settings"

    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id"), primary_key=True)
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value_json: Mapped[Any] = mapped_column(JSON)


class Mockup(Numbered, Base):
    """One room photo from the Drive library. Files live in DATA_DIR/mockups/<id>/ (api/storage.py)."""

    __tablename__ = "mockups"
    counter = "last_mockup"

    @declared_attr.directive
    def __table_args__(cls) -> tuple:  # two workspaces may each have the same Drive file
        return (
            *super().__table_args__,
            UniqueConstraint("workspace_id", "drive_file_id", name="uq_mockups_drive_file"),
        )

    id: Mapped[int] = mapped_column(primary_key=True)
    drive_file_id: Mapped[str] = mapped_column(String(128))
    drive_md5: Mapped[str] = mapped_column(String(64), default="")
    name: Mapped[str] = mapped_column(String(500))
    width: Mapped[int | None]
    height: Mapped[int | None]
    in_drive: Mapped[bool] = mapped_column(default=True)  # rows gone from the folder are deleted (since 8 Dec 2026)
    state: Mapped[str] = mapped_column(String(16), default="new", index=True)  # MOCKUP_STATES
    confidence: Mapped[float | None]
    issues_json: Mapped[list[str]] = mapped_column(default=list)
    descriptor_json: Mapped[dict[str, Any]] = mapped_column(default=dict)
    metrics_json: Mapped[dict[str, Any]] = mapped_column(default=dict)
    template_dir: Mapped[str | None] = mapped_column(String(200))  # relative to DATA_DIR
    thumb_path: Mapped[str | None] = mapped_column(String(200))  # relative to DATA_DIR
    plate_kind: Mapped[str | None] = mapped_column(String(16))  # original | clean | upscaled | generated
    template_version: Mapped[int | None]
    prepared_at: Mapped[datetime | None]
    error: Mapped[str | None] = mapped_column(String(2000))  # why the last preparation failed
    # why the last one was stopped before it changed anything: budget | paused (api/limits.py)
    stopped: Mapped[str | None] = mapped_column(String(16))
    approved_by: Mapped[str | None] = mapped_column(String(320))
    approved_at: Mapped[datetime | None]
    excluded_by: Mapped[str | None] = mapped_column(String(320))  # set when the admin excluded it by hand
    excluded_at: Mapped[datetime | None]
    exclude_reason: Mapped[str | None] = mapped_column(String(500))
    fix_json: Mapped[dict[str, Any] | None] = mapped_column(JSON)  # engine/prep/fix.py
    fixed_by: Mapped[str | None] = mapped_column(String(320))
    fixed_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=now)

    @property
    def selectable(self) -> bool:
        """Only Ready mockups the admin has approved can be picked (CLAUDE.md non-negotiable 4)."""
        return self.state == "ready" and self.approved_at is not None and self.in_drive


class Product(Numbered, Base):
    """One design going through New product -> picks -> renders -> review -> Save. The design file is kept as
    uploaded in DATA_DIR/designs/<id>/ (api/storage.py); the model only ever sees a copy at most 1024 px."""

    __tablename__ = "products"
    counter = "last_product"

    id: Mapped[int] = mapped_column(primary_key=True)
    sku: Mapped[str] = mapped_column(String(64))
    name: Mapped[str] = mapped_column(String(300))
    kind: Mapped[str] = mapped_column(String(8))  # mural | pattern
    # a pattern's repeat width (None: the setting, 28 in); a mural always covers the wall (owner, 8 Dec 2026)
    repeat_in: Mapped[float | None]
    design_file: Mapped[str] = mapped_column(String(200))  # relative to DATA_DIR
    design_w: Mapped[int]  # as turned (rotation)
    design_h: Mapped[int]
    # quarter turns clockwise chosen on New product (0, 90, 180, 270), applied as the file is read (owner, 10 Dec 2026)
    rotation: Mapped[int] = mapped_column(default=0)
    design_json: Mapped[dict[str, Any]] = mapped_column(default=dict)  # the design descriptor (HANDOVER §6.2)
    gaps_json: Mapped[list[Any]] = mapped_column(JSON, default=list)  # slots no approved room fitted well
    status: Mapped[str] = mapped_column(String(16), default="selecting", index=True)  # PRODUCT_STATES
    error: Mapped[str | None] = mapped_column(String(2000))
    # the product's Drive folders once Save has made them: folder_id, folder_name, etsy, shopify (subfolder ids)
    drive_json: Mapped[dict[str, Any]] = mapped_column(default=dict)
    # the two "How to measure your wall" images Save exported, per platform, as a render's exports_json
    guides_json: Mapped[dict[str, Any]] = mapped_column(default=dict)
    # the design on its own, as Save exported it for Shopify and Drive (`Shopify/00-design.webp`): name, size, bytes,
    # drive_file_id (owner, 19 Dec 2026)
    design_export_json: Mapped[dict[str, Any]] = mapped_column(default=dict)
    # the Shopify draft (api/shopify_draft.py): its store and ID, the text it was given, each stage once done, and
    # each image's media ID by slot; before Save, at most the text; empty for a product that gets none (saved to Drive
    # before Shopify was connected)
    shopify_json: Mapped[dict[str, Any]] = mapped_column(default=dict)
    created_by: Mapped[str] = mapped_column(String(320), default="")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=now)
    saved_by: Mapped[str | None] = mapped_column(String(320))
    saved_at: Mapped[datetime | None]
    # review images, export copies and the design file deleted, 30 days after the last Save or change (api/cleanup.py)
    cleared_at: Mapped[datetime | None]


class Render(Numbered, Base):
    """One slot of a product's set of 10: the room, how the design sits on it, the review decision and the exports.
    `version` goes up with every re-render, so a job for an older version leaves the slot alone."""

    __tablename__ = "renders"
    counter = "last_render"

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), index=True)
    slot: Mapped[int]
    need: Mapped[str] = mapped_column(String(16))
    label: Mapped[str] = mapped_column(String(100))
    mockup_id: Mapped[int | None] = mapped_column(ForeignKey("mockups.id", ondelete="SET NULL"))
    room_type: Mapped[str | None] = mapped_column(String(16))
    crop: Mapped[str | None] = mapped_column(String(16))  # "detail": a close-up of the room's wall
    gap: Mapped[bool] = mapped_column(default=False)
    reason: Mapped[str] = mapped_column(String(1000), default="")
    score: Mapped[float | None]
    alternatives_json: Mapped[list[Any]] = mapped_column(JSON, default=list)  # mockups' internal ids, best first
    status: Mapped[str] = mapped_column(String(16), default="queued")  # RENDER_STATES
    version: Mapped[int] = mapped_column(default=1)
    # offset_x_in, offset_y_in (mural), repeat_in (pattern), close_up (box), etsy_shape, crops {etsy, shopify},
    # shopify_alt_tail {box, alt_tail} (api/alt_tails.py)
    params_json: Mapped[dict[str, Any]] = mapped_column(default=dict)
    placement_json: Mapped[dict[str, Any]] = mapped_column(default=dict)
    qa_json: Mapped[dict[str, Any]] = mapped_column(default=dict)
    error: Mapped[str | None] = mapped_column(String(2000))
    decision: Mapped[str] = mapped_column(String(16), default="pending")  # DECISIONS
    exports_json: Mapped[dict[str, Any]] = mapped_column(default=dict)  # per platform: name, size, bytes, drive id
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=now)


class DriveConnection(Owned, Base):
    """A workspace's OAuth connection that saves to its Drive (HANDOVER §9), one at most. The refresh token is stored
    encrypted with APP_ENCRYPTION_KEY and never leaves the API."""

    __tablename__ = "drive_connection"
    __table_args__ = (UniqueConstraint("workspace_id", name="uq_drive_connection_workspace"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    google_email: Mapped[str] = mapped_column(String(320))
    refresh_token_enc: Mapped[str] = mapped_column(Text)
    output_folder_id: Mapped[str | None] = mapped_column(String(128))
    output_folder_name: Mapped[str | None] = mapped_column(String(400))
    connected_by: Mapped[str] = mapped_column(String(320), default="")
    connected_at: Mapped[datetime] = mapped_column(server_default=func.now())


class ShopifyConnection(Owned, Base):
    """The shop's custom app in Shopify (SHOPIFY_PLAN.md, "Shopify connection"): its store, client ID and secret (the
    secret encrypted with APP_ENCRYPTION_KEY, never sent back), the model product per kind, and the materials guide
    in the shop's Files. One per workspace at most, as with Drive."""

    __tablename__ = "shopify_connection"
    __table_args__ = (UniqueConstraint("workspace_id", name="uq_shopify_connection_workspace"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    store: Mapped[str] = mapped_column(String(255))  # ae2fac.myshopify.com
    client_id: Mapped[str] = mapped_column(String(128))
    client_secret_enc: Mapped[str] = mapped_column(Text)
    shop_name: Mapped[str] = mapped_column(String(300), default="")
    # per kind (mural, pattern): the model product's id, title, handle, sku, as Check found it
    models_json: Mapped[dict[str, Any]] = mapped_column(default=dict)
    materials_json: Mapped[dict[str, Any]] = mapped_column(default=dict)  # the guide's file: id, name, url
    check_json: Mapped[dict[str, Any]] = mapped_column(default=dict)  # the last Check: what's fine, what isn't
    checked_at: Mapped[datetime | None]
    connected_by: Mapped[str] = mapped_column(String(320), default="")
    connected_at: Mapped[datetime] = mapped_column(server_default=func.now())


class AuditLog(Owned, Base):
    """What was done, by whom. `entity_id` and any ids in `data_json` are internal."""

    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_email: Mapped[str] = mapped_column(String(320))
    action: Mapped[str] = mapped_column(String(64))
    entity: Mapped[str] = mapped_column(String(32))
    entity_id: Mapped[int | None]
    data_json: Mapped[dict[str, Any]] = mapped_column(default=dict)
    at: Mapped[datetime] = mapped_column(server_default=func.now(), index=True)


class AICall(Owned, Base):
    """One paid call to kie.ai or fal.ai, recorded as it's made (api/costs.py), so the Costs page counts only this
    app's spend on accounts shared with other services. `estimated` rows were counted from the cache once, for the
    spend before recording began. No foreign keys: the record outlives a mockup deleted from Drive."""

    __tablename__ = "ai_calls"

    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[datetime] = mapped_column(server_default=func.now(), index=True)
    provider: Mapped[str] = mapped_column(String(8))  # kie | fal
    kind: Mapped[str] = mapped_column(String(16))  # chat | image | segment
    model: Mapped[str] = mapped_column(String(64), default="")
    credits: Mapped[float | None]  # kie.ai's own count; None for fal.ai
    cost_usd: Mapped[float]
    purpose: Mapped[str] = mapped_column(String(16))  # prepare | product | other
    mockup_id: Mapped[int | None]
    product_id: Mapped[int | None]
    ref: Mapped[str | None] = mapped_column(String(100))  # the provider's task or request id
    estimated: Mapped[bool] = mapped_column(default=False)


class Alert(Numbered, Base):
    """An error shown under the bell in the top bar (api/alerts.py; owner, 10 Dec 2026: in the app, not by email or
    Telegram). The same error again within an hour, while unread, counts up on its row. One no workspace caused (low
    disk, the web app's own errors) has neither workspace nor number: it's the platform admin's."""

    __tablename__ = "alerts"
    counter = "last_alert"

    id: Mapped[int] = mapped_column(primary_key=True)
    workspace_id: Mapped[int | None] = mapped_column(ForeignKey("workspaces.id"))
    number: Mapped[int | None] = mapped_column()
    kind: Mapped[str] = mapped_column(String(16))  # job | api | web | stuck | disk | limit
    key: Mapped[str] = mapped_column(String(200), index=True)  # what makes two errors the same one
    title: Mapped[str] = mapped_column(String(300))
    message: Mapped[str] = mapped_column(String(1000), default="")  # the error's last line
    detail: Mapped[str] = mapped_column(Text, default="")  # the traceback, for Claude
    link: Mapped[str | None] = mapped_column(String(200))  # the app page it's about
    count: Mapped[int] = mapped_column(default=1)
    first_at: Mapped[datetime] = mapped_column(default=now, server_default=func.now())
    last_at: Mapped[datetime] = mapped_column(default=now, server_default=func.now(), index=True)
    seen_at: Mapped[datetime | None]
