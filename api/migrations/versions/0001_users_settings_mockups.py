"""Users, settings and mockups (HANDOVER §4.4, Phase 2); settings seeded with the defaults.

Revision ID: 0001
Revises:
Create Date: 2026-12-08
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

DEFAULTS = {"pattern_repeat_in": 28.0, "ceiling_ft": 8.0, "auto_prepare": False}  # as api.models.DEFAULT_SETTINGS


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("email", sa.String(320), nullable=False, unique=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("role", sa.String(16), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    settings = op.create_table(
        "settings",
        sa.Column("key", sa.String(64), primary_key=True),
        sa.Column("value_json", sa.JSON(), nullable=False),
    )
    op.bulk_insert(settings, [{"key": k, "value_json": v} for k, v in DEFAULTS.items()])
    op.create_table(
        "mockups",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("drive_file_id", sa.String(128), nullable=False, unique=True),
        sa.Column("drive_md5", sa.String(64), nullable=False),
        sa.Column("name", sa.String(500), nullable=False),
        sa.Column("width", sa.Integer()),
        sa.Column("height", sa.Integer()),
        sa.Column("in_drive", sa.Boolean(), nullable=False),
        sa.Column("state", sa.String(16), nullable=False),
        sa.Column("confidence", sa.Double()),
        sa.Column("issues_json", sa.JSON(), nullable=False),
        sa.Column("descriptor_json", sa.JSON(), nullable=False),
        sa.Column("metrics_json", sa.JSON(), nullable=False),
        sa.Column("template_dir", sa.String(200)),
        sa.Column("thumb_path", sa.String(200)),
        sa.Column("plate_kind", sa.String(16)),
        sa.Column("template_version", sa.Integer()),
        sa.Column("prepared_at", sa.DateTime(timezone=True)),
        sa.Column("error", sa.String(2000)),
        sa.Column("approved_by", sa.String(320)),
        sa.Column("approved_at", sa.DateTime(timezone=True)),
        sa.Column("excluded_by", sa.String(320)),
        sa.Column("excluded_at", sa.DateTime(timezone=True)),
        sa.Column("exclude_reason", sa.String(500)),
        sa.Column("fix_json", sa.JSON()),
        sa.Column("fixed_by", sa.String(320)),
        sa.Column("fixed_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_mockups_state", "mockups", ["state"])


def downgrade() -> None:
    op.drop_index("ix_mockups_state", "mockups")
    op.drop_table("mockups")
    op.drop_table("settings")
    op.drop_table("users")
