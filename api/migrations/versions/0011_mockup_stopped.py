"""Workspaces, step 3 (WORKSPACES_PLAN.md): why a mockup's last preparation was stopped before it changed anything, by
the workspace's spending cap or a pause (api/limits.py). The cap and the pause themselves came with 0009.

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-27
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("mockups", sa.Column("stopped", sa.String(16)))


def downgrade() -> None:
    with op.batch_alter_table("mockups") as t:
        t.drop_column("stopped")
