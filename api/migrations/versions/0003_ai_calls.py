"""The paid AI calls, for the Costs page (HANDOVER §4.4, 10 Dec 2026).

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-10
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "ai_calls",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("provider", sa.String(8), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("model", sa.String(64), nullable=False),
        sa.Column("credits", sa.Double()),
        sa.Column("cost_usd", sa.Double(), nullable=False),
        sa.Column("purpose", sa.String(16), nullable=False),
        sa.Column("mockup_id", sa.Integer()),
        sa.Column("product_id", sa.Integer()),
        sa.Column("ref", sa.String(100)),
        sa.Column("estimated", sa.Boolean(), nullable=False),
    )
    op.create_index("ix_ai_calls_at", "ai_calls", ["at"])


def downgrade() -> None:
    op.drop_index("ix_ai_calls_at", "ai_calls")
    op.drop_table("ai_calls")
