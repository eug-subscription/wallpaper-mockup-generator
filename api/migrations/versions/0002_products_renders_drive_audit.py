"""Products, their renders, the Drive connection and the audit log (HANDOVER §4.4, Phase 4).

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-09
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "products",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("sku", sa.String(64), nullable=False),
        sa.Column("name", sa.String(300), nullable=False),
        sa.Column("kind", sa.String(8), nullable=False),
        sa.Column("repeat_in", sa.Double()),
        sa.Column("design_file", sa.String(200), nullable=False),
        sa.Column("design_w", sa.Integer(), nullable=False),
        sa.Column("design_h", sa.Integer(), nullable=False),
        sa.Column("design_json", sa.JSON(), nullable=False),
        sa.Column("gaps_json", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("error", sa.String(2000)),
        sa.Column("drive_json", sa.JSON(), nullable=False),
        sa.Column("created_by", sa.String(320), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("saved_by", sa.String(320)),
        sa.Column("saved_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_products_status", "products", ["status"])
    op.create_table(
        "renders",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("product_id", sa.Integer(), sa.ForeignKey("products.id", ondelete="CASCADE"), nullable=False),
        sa.Column("slot", sa.Integer(), nullable=False),
        sa.Column("need", sa.String(16), nullable=False),
        sa.Column("label", sa.String(100), nullable=False),
        sa.Column("mockup_id", sa.Integer(), sa.ForeignKey("mockups.id", ondelete="SET NULL")),
        sa.Column("room_type", sa.String(16)),
        sa.Column("crop", sa.String(16)),
        sa.Column("gap", sa.Boolean(), nullable=False),
        sa.Column("reason", sa.String(1000), nullable=False),
        sa.Column("score", sa.Double()),
        sa.Column("alternatives_json", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("params_json", sa.JSON(), nullable=False),
        sa.Column("placement_json", sa.JSON(), nullable=False),
        sa.Column("qa_json", sa.JSON(), nullable=False),
        sa.Column("error", sa.String(2000)),
        sa.Column("decision", sa.String(16), nullable=False),
        sa.Column("exports_json", sa.JSON(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_renders_product_id", "renders", ["product_id"])
    op.create_table(
        "drive_connection",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("google_email", sa.String(320), nullable=False),
        sa.Column("refresh_token_enc", sa.Text(), nullable=False),
        sa.Column("output_folder_id", sa.String(128)),
        sa.Column("output_folder_name", sa.String(400)),
        sa.Column("connected_by", sa.String(320), nullable=False),
        sa.Column("connected_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_table(
        "audit_log",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_email", sa.String(320), nullable=False),
        sa.Column("action", sa.String(64), nullable=False),
        sa.Column("entity", sa.String(32), nullable=False),
        sa.Column("entity_id", sa.Integer()),
        sa.Column("data_json", sa.JSON(), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_audit_log_at", "audit_log", ["at"])


def downgrade() -> None:
    op.drop_index("ix_audit_log_at", "audit_log")
    op.drop_table("audit_log")
    op.drop_table("drive_connection")
    op.drop_index("ix_renders_product_id", "renders")
    op.drop_table("renders")
    op.drop_index("ix_products_status", "products")
    op.drop_table("products")
