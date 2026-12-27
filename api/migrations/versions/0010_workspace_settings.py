"""Workspaces, step 2 (WORKSPACES_PLAN.md): the library folder's name, and the one picked to replace it, which waits
until it's checked and confirmed; and what Funky's Shopify drafts say on every product, which was in the code, as its
own setting. Another shop's drafts claim none of it until it sets its own (api/shopify_claims.py).

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-27
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

FUNKY = 1
COLUMNS = {"library_folder_name": 400, "new_folder_id": 128, "new_folder_name": 400}
KEY = "shopify_claims"
# as they were in api/shopify_draft.py and api/shopify_text.py (owner, 19 Dec 2026)
FUNKYS = {
    "methods": ["Peel & stick", "Pre-pasted", "Vinyl", "Traditional", "Requires paste"],
    "materials": ["Polyester", "Vinyl", "Paper"],
    "sustainability": ["Responsibly sourced"],
    "meta_ending": "Peel and stick, pre-pasted, vinyl or traditional.",
    "stock": 999,
    "tags": ["New", "Peel and Stick", "Pre-pasted", "Bedroom", "Livingroom"],
    "tags_not_kids": ["Office"],
    "guide_alt": "How to measure your wall for wallpaper: standard, multiple and sloped walls, and walls with a door "
    "or window",
    "spelling": "us",
}

settings = sa.table(
    "settings", sa.column("workspace_id", sa.Integer), sa.column("key", sa.String), sa.column("value_json", sa.JSON)
)


def upgrade() -> None:
    for name, length in COLUMNS.items():
        op.add_column("workspaces", sa.Column(name, sa.String(length)))
    op.execute(settings.insert().values(workspace_id=FUNKY, key=KEY, value_json=FUNKYS))


def downgrade() -> None:
    op.execute(settings.delete().where(settings.c.key == KEY))
    with op.batch_alter_table("workspaces") as t:
        for name in COLUMNS:
            t.drop_column(name)
