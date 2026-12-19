"""Shopify drafts on Save (SHOPIFY_PLAN.md, step 1): the shop's connection, and on each product its draft's stages
(`shopify_json`) and the design on its own as saved to Drive (`design_export_json`).

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-19
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "shopify_connection",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("store", sa.String(255), nullable=False),
        sa.Column("client_id", sa.String(128), nullable=False),
        sa.Column("client_secret_enc", sa.Text(), nullable=False),
        sa.Column("shop_name", sa.String(300), nullable=False),
        sa.Column("models_json", sa.JSON(), nullable=False),
        sa.Column("materials_json", sa.JSON(), nullable=False),
        sa.Column("check_json", sa.JSON(), nullable=False),
        sa.Column("checked_at", sa.DateTime(timezone=True)),
        sa.Column("connected_by", sa.String(320), nullable=False),
        sa.Column("connected_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.add_column("products", sa.Column("shopify_json", sa.JSON(), nullable=False, server_default="{}"))
    op.add_column("products", sa.Column("design_export_json", sa.JSON(), nullable=False, server_default="{}"))


def downgrade() -> None:
    op.drop_column("products", "design_export_json")
    op.drop_column("products", "shopify_json")
    op.drop_table("shopify_connection")
