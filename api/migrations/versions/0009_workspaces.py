"""Workspaces (WORKSPACES_PLAN.md, step 1): every record belongs to one, and is numbered in it. What's there already is
Funky's, workspace 1, with today's ids as its numbers, so every link keeps working; its library folder comes from
MOCKUPS_FOLDER_ID, this once.

The way back is for before a second workspace has anything: the version before knows nothing of workspaces, and would
show Funky the other's records.

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-27
"""

import secrets
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from api.settings import get_settings

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

FUNKY = 1
NUMBERED = {"mockups": "last_mockup", "products": "last_product", "renders": "last_render", "alerts": "last_alert"}
OWNED = (*NUMBERED, "users", "drive_connection", "shopify_connection", "audit_log", "ai_calls")
ONE_EACH = ("drive_connection", "shopify_connection")
# alerts no workspace caused (api/alerts.py): the platform admin's, so no workspace's
SERVERS = "kind IN ('web', 'disk') OR key LIKE 'job:watch(%'"
UNIQUE = {"uq": "uq_%(table_name)s_%(column_0_name)s"}  # what SQLite's unnamed constraint is found by


def _settings(name: str, *first: sa.Column) -> sa.Table:
    columns = [sa.Column("key", sa.String(64), primary_key=True), sa.Column("value_json", sa.JSON(), nullable=False)]
    return op.create_table(name, *first, *columns)


def _set_aside(name: str) -> None:
    """The settings table under another name, its key's too: Postgres would call the new table's key settings_pkey1."""
    op.rename_table("settings", name)
    if op.get_bind().dialect.name == "postgresql":
        op.execute(f"ALTER TABLE {name} RENAME CONSTRAINT settings_pkey TO {name}_pkey")


def _last_id(table: str) -> int:
    """The last id given out, deleted rows' too: a number is never used twice, and the browser still has the images of
    a mockup that has left Drive."""
    db = op.get_bind()
    last = db.scalar(sa.text(f"SELECT max(id) FROM {table}")) or 0
    if db.dialect.name == "postgresql":
        sequence = db.scalar(sa.text(f"SELECT pg_get_serial_sequence('{table}', 'id')"))
        given = db.execute(sa.text(f"SELECT last_value, is_called FROM {sequence}")).one()
        last = max(last, given.last_value if given.is_called else 0)
    return last


def _one_per_file() -> str:
    """The name of 0001's constraint on mockups.drive_file_id: Postgres's own, or how SQLite's is found."""
    return "mockups_drive_file_id_key" if op.get_bind().dialect.name == "postgresql" else "uq_mockups_drive_file_id"


def upgrade() -> None:
    db = op.get_bind()
    workspaces = op.create_table(
        "workspaces",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("tag", sa.String(32), nullable=False, unique=True),
        sa.Column("library_folder_id", sa.String(128)),
        sa.Column("etsy_shop_name", sa.String(200), nullable=False),
        sa.Column("shopify_shop_name", sa.String(200), nullable=False),
        sa.Column("spending_cap_usd", sa.Double()),
        sa.Column("paused", sa.Boolean(), nullable=False),
        *(sa.Column(counter, sa.Integer(), nullable=False) for counter in NUMBERED.values()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    funky = {
        "name": "Funky Designs",
        "tag": secrets.token_hex(8),
        "library_folder_id": get_settings().mockups_folder_id or None,
        "etsy_shop_name": "Lotus Wallpapers",
        "shopify_shop_name": "Funky Designs",
        "paused": False,
    }
    # without its id, so that the next workspace gets 2
    op.execute(workspaces.insert().values(funky | {c: _last_id(t) for t, c in NUMBERED.items()}))
    assert db.scalar(sa.select(workspaces.c.id)) == FUNKY

    for table in OWNED:
        op.add_column(table, sa.Column("workspace_id", sa.Integer()))
        op.execute(f"UPDATE {table} SET workspace_id = {FUNKY}")
    for table in NUMBERED:
        op.add_column(table, sa.Column("number", sa.Integer()))
        op.execute(f"UPDATE {table} SET number = id")
    op.execute(f"UPDATE alerts SET workspace_id = NULL, number = NULL WHERE {SERVERS}")
    for table in ONE_EACH:  # the newest is the one in use
        op.execute(f"DELETE FROM {table} WHERE id < (SELECT max(id) FROM {table})")

    for table in OWNED:
        with op.batch_alter_table(table, naming_convention=UNIQUE) as t:
            if table != "alerts":
                t.alter_column("workspace_id", existing_type=sa.Integer(), nullable=False)
            t.create_foreign_key(f"fk_{table}_workspace", "workspaces", ["workspace_id"], ["id"])
            if table in NUMBERED:
                if table != "alerts":
                    t.alter_column("number", existing_type=sa.Integer(), nullable=False)
                t.create_unique_constraint(f"uq_{table}_number", ["workspace_id", "number"])
            if table in ONE_EACH:
                t.create_unique_constraint(f"uq_{table}_workspace", ["workspace_id"])
            if table == "mockups":  # a Drive file is one mockup in each workspace, no longer in the app
                t.drop_constraint(_one_per_file(), type_="unique")
                t.create_unique_constraint("uq_mockups_drive_file", ["workspace_id", "drive_file_id"])

    rows = db.execute(sa.text("SELECT key FROM settings")).all()
    _set_aside("settings_before")
    owner = sa.Column("workspace_id", sa.Integer(), sa.ForeignKey("workspaces.id"), primary_key=True)
    _settings("settings", owner)
    op.execute(
        f"INSERT INTO settings (workspace_id, key, value_json) SELECT {FUNKY}, key, value_json FROM settings_before"
    )
    assert db.scalar(sa.text("SELECT count(*) FROM settings")) == len(rows)
    op.drop_table("settings_before")


def downgrade() -> None:
    db = op.get_bind()
    for table in (*OWNED, "settings"):
        others = db.scalar(sa.text(f"SELECT count(*) FROM {table} WHERE workspace_id <> {FUNKY}"))
        if others:
            raise RuntimeError(
                f"{others} rows of {table} are another workspace's, and the version before would show them to Funky"
            )
    _set_aside("settings_after")
    _settings("settings")
    op.execute("INSERT INTO settings (key, value_json) SELECT key, value_json FROM settings_after")
    op.drop_table("settings_after")
    for table in OWNED:
        with op.batch_alter_table(table, naming_convention=UNIQUE) as t:
            t.drop_constraint(f"fk_{table}_workspace", type_="foreignkey")
            if table in NUMBERED:
                t.drop_constraint(f"uq_{table}_number", type_="unique")
                t.drop_column("number")
            if table in ONE_EACH:
                t.drop_constraint(f"uq_{table}_workspace", type_="unique")
            if table == "mockups":
                t.drop_constraint("uq_mockups_drive_file", type_="unique")
                t.create_unique_constraint(_one_per_file(), ["drive_file_id"])
            t.drop_column("workspace_id")
    op.drop_table("workspaces")
