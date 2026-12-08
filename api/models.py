"""Database model (HANDOVER §4.4): users, settings and mockups so far; the rest arrives with the phases that use it.
Change it only together with an Alembic migration (api/migrations)."""

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import JSON, DateTime, String, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

MOCKUP_STATES = ("new", "preparing", "ready", "needs_fix", "excluded", "failed")

# Defaults seeded by the first migration (HANDOVER §4.4); changed later on the settings page.
DEFAULT_SETTINGS: dict[str, Any] = {
    "pattern_repeat_in": 28.0,
    "ceiling_ft": 8.0,
    # prepare new Drive files on each sync; off until the whole library is prepared (owner, 8 Dec 2026)
    "auto_prepare": False,
}


def now() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    type_annotation_map = {dict[str, Any]: JSON, list[str]: JSON, datetime: DateTime(timezone=True)}


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(320), unique=True)
    name: Mapped[str] = mapped_column(String(200), default="")
    role: Mapped[str] = mapped_column(String(16), default="operator")  # admin | operator
    active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Setting(Base):
    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value_json: Mapped[Any] = mapped_column(JSON)


class Mockup(Base):
    """One room photo from the Drive library. Files live in DATA_DIR/mockups/<id>/ (api/storage.py)."""

    __tablename__ = "mockups"

    id: Mapped[int] = mapped_column(primary_key=True)
    drive_file_id: Mapped[str] = mapped_column(String(128), unique=True)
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
