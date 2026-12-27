"""Migration 0009, workspaces: a database as the live one was before (its records, gaps in their ids, alerts of every
kind) goes forward, back and forward again. Everything is Funky's, under the numbers its links have."""

import json
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text

from api import db as dbmod
from api.shopify_claims import from_json
from api.workspaces import bring_funkys_files
from scripts import rehearse_migration
from tests import database

ROOT = Path(__file__).resolve().parents[1]
FOLDER = "library-folder-from-the-env"
ALERTS = (  # kind, key, whether no workspace caused it
    ("job", "job:prepare(3):Stopped", False),
    ("job", "job:clean_up():RuntimeError: x", False),
    ("job", "job:watch():Stopped", True),
    ("api", "api:GET /mockups:KeyError", False),
    ("web", "web:/products/[id]:TypeError", True),
    ("disk", "disk:2026-12-10", True),
    ("stuck", "stuck:5:saving:1", False),
)
BEFORE = {
    "settings": ("key, value_json",),
    "mockups": ("id, drive_file_id, name, state",),
    "products": ("id, sku, drive_json",),
    "renders": ("id, product_id, slot, mockup_id, alternatives_json",),
    "drive_connection": ("id, google_email, output_folder_id",),
    "audit_log": ("id, action, entity_id",),
    "ai_calls": ("id, cost_usd, mockup_id",),
    "alerts": ("id, kind, key",),
}


@pytest.fixture
def alembic(tmp_path, monkeypatch):
    url = dbmod.sqlalchemy_url(database.fresh_url(tmp_path))
    monkeypatch.setenv("MOCKUPS_FOLDER_ID", FOLDER)
    database.get_settings.cache_clear()
    cfg = Config(str(ROOT / "api" / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    cfg.attributes["configure_logger"] = False
    engine = create_engine(url)
    yield cfg, engine
    engine.dispose()
    database.get_settings.cache_clear()


def fill(engine) -> None:
    """The database before: mockups 1 to 4 with 2 and 4 gone from Drive since (4 had the last id given out)."""
    with engine.begin() as db:
        for i in (1, 2, 3, 4):
            db.execute(
                text(
                    "INSERT INTO mockups (drive_file_id, drive_md5, name, in_drive, state, issues_json, "
                    "descriptor_json, metrics_json) VALUES (:f, '', :f, true, 'ready', '[]', '{}', '{}')"
                ),
                {"f": f"file-{i}"},
            )
        db.execute(text("DELETE FROM mockups WHERE id IN (2, 4)"))
        for sku in ("EM1", "EM2"):
            db.execute(
                text(
                    "INSERT INTO products (sku, name, kind, design_file, design_w, design_h, rotation, design_json, "
                    "gaps_json, status, drive_json, guides_json, created_by) VALUES (:s, 'Waves', 'mural', 'd', 1, 1, "
                    "0, '{}', '[]', 'review', :d, '{}', 'shop@example.com')"
                ),
                {"s": sku, "d": json.dumps({"folder_id": sku})},
            )
        for slot in (1, 2):
            db.execute(
                text(
                    "INSERT INTO renders (product_id, slot, need, label, mockup_id, gap, reason, alternatives_json, "
                    "status, version, params_json, placement_json, qa_json, decision, exports_json) VALUES (2, :s, "
                    "'wide', 'Wide', 3, false, '', '[1]', 'done', 1, '{}', '{}', '{}', 'pending', '{}')"
                ),
                {"s": slot},
            )
        for email in ("old@example.com", "shop@example.com"):  # one connection was in use, the newest
            db.execute(
                text(
                    "INSERT INTO drive_connection (google_email, refresh_token_enc, output_folder_id, connected_by) "
                    "VALUES (:e, 'x', 'out', '')"
                ),
                {"e": email},
            )
        db.execute(
            text(
                "INSERT INTO audit_log (user_email, action, entity, entity_id, data_json) "
                "VALUES ('shop@example.com', 'mockup.approve', 'mockup', 2, '{}')"
            )
        )
        db.execute(
            text(
                "INSERT INTO ai_calls (provider, kind, model, cost_usd, purpose, mockup_id, estimated) "
                "VALUES ('kie', 'image', 'm', 0.045, 'prepare', 2, false)"
            )
        )
        for kind, key, _ in ALERTS:
            db.execute(
                text("INSERT INTO alerts (kind, key, title, message, detail, count) VALUES (:k, :key, 't', '', '', 1)"),
                {"k": kind, "key": key},
            )
        db.execute(text("UPDATE settings SET value_json = '27.5' WHERE key = 'pattern_repeat_in'"))


def contents(engine) -> dict:
    """Every table as it was before workspaces; not what 0010 adds to the settings, which was in the code."""
    with engine.connect() as db:
        said = {t: sorted(map(repr, db.execute(text(f"SELECT {c} FROM {t}")))) for t, (c,) in BEFORE.items()}
    said["settings"] = [row for row in said["settings"] if "shopify_claims" not in row]
    return said


def test_funkys_records_become_workspace_1s(alembic):
    cfg, engine = alembic
    command.upgrade(cfg, "0008")
    fill(engine)
    before = contents(engine)
    before["drive_connection"] = before["drive_connection"][-1:]
    command.upgrade(cfg, "head")
    command.check(cfg)  # raises if the models and the migrations differ
    assert contents(engine) == before  # ids, links between records and settings as they were
    postgres = engine.dialect.name == "postgresql"
    key = "settings_pkey" if postgres else None  # not settings_pkey1
    assert inspect(engine).get_pk_constraint("settings")["name"] == key
    with engine.connect() as db:
        ws = db.execute(text("SELECT * FROM workspaces")).mappings().one()
        assert (ws["id"], ws["name"], ws["library_folder_id"]) == (1, "Funky Designs", FOLDER) and len(ws["tag"]) == 16
        # mockup 4 is gone, but the browser still has its images: its number isn't given again (SQLite can't tell)
        assert (ws["last_mockup"], ws["last_product"], ws["last_render"]) == (4 if postgres else 3, 2, 2)
        for table in ("mockups", "products", "renders"):
            assert db.scalar(text(f"SELECT count(*) FROM {table} WHERE number = id AND workspace_id = 1")) == 2
        whose = db.execute(text("SELECT key, workspace_id, number, id FROM alerts")).all()
    assert {k: (w, n) for k, w, n, _ in whose} == {
        key: (None, None) if servers else (1, i) for i, (_, key, servers) in enumerate(ALERTS, 1)
    }

    command.downgrade(cfg, "0008")
    assert contents(engine) == before and inspect(engine).get_pk_constraint("settings")["name"] == key
    with engine.connect() as db, pytest.raises(Exception, match="(?i)unique"):  # one row per Drive file, as before
        db.execute(text("UPDATE mockups SET drive_file_id = 'same'"))
    command.upgrade(cfg, "head")
    assert contents(engine) == before


def test_the_rehearsal_asks_for_every_page(alembic, tmp_path):
    """scripts/rehearse_migration.py's questions, of a database with a product not saved yet and a mockup being
    prepared: it called a good migration bad for the one, and stopped at the other."""
    cfg, engine = alembic
    command.upgrade(cfg, "0008")
    fill(engine)
    with engine.begin() as db:
        db.execute(text("UPDATE products SET drive_json = '{}' WHERE id = 1"))
        db.execute(text("UPDATE mockups SET state = 'preparing' WHERE id = 3"))
    command.upgrade(cfg, "head")
    bring_funkys_files(tmp_path / "data")
    said = rehearse_migration.answers(ROOT, engine.url.render_as_string(hide_password=False), tmp_path)
    assert said["/products/1"]["guides"] == {"etsy": False, "shopify": False} and said["/products/2"]["guides"] is None
    assert said["/mockups/3"]["state"] == "preparing" and said["/shopify"] == {"configured": False, "connected": False}


def test_the_apps_database_is_taken_out_of_a_servers_dump(tmp_path):
    """Elestio's backup is of the whole server: its accounts, and each database after a \\connect."""
    version = "-- Dumped from database version 18.7\n"
    end = "-- PostgreSQL database dump complete\n"
    ours = (
        "\\restrict x\nCREATE TABLE public.alembic_version (\n);\nCOPY public.t (a) FROM stdin;\n\\\\connect y\n\\.\n"
    )
    dump = tmp_path / "server.sql"
    accounts = "--\n-- PostgreSQL database cluster dump\n--\nALTER ROLE postgres PASSWORD 'secret';\n"
    template = f"{version}\\connect template1\nSELECT 1;\n{end}"
    dump.write_text(f"{accounts}{template}{version}DROP DATABASE postgres;\n\\connect postgres\n{ours}{end}")
    assert rehearse_migration.dump_of(dump, tmp_path).read_text() == version + ours


def test_funkys_claims_become_its_setting(alembic):
    """What was in the code is Funky's own, word for word, and another workspace's drafts claim nothing."""
    cfg, engine = alembic
    command.upgrade(cfg, "0009")
    with engine.begin() as db:
        db.execute(
            text(
                "INSERT INTO workspaces (name, tag, etsy_shop_name, shopify_shop_name, paused, last_mockup, "
                "last_product, last_render, last_alert) VALUES ('Other', 't', '', '', false, 0, 0, 0, 0)"
            )
        )
        before = db.execute(text("SELECT id, name, library_folder_id FROM workspaces ORDER BY id")).all()
    for _ in range(2):  # there, back, and there again
        command.upgrade(cfg, "head")
        with engine.connect() as db:
            rows = db.execute(text("SELECT workspace_id, value_json FROM settings WHERE key = 'shopify_claims'")).all()
            now = db.execute(text("SELECT id, name, library_folder_id FROM workspaces ORDER BY id")).all()
        said = rows[0].value_json if isinstance(rows[0].value_json, dict) else json.loads(rows[0].value_json)
        assert [r.workspace_id for r in rows] == [1] and said == database.FUNKYS_CLAIMS and now == before
        claims = from_json(said)
        assert claims.stock == 999 and claims.meta_ending == "Peel and stick, pre-pasted, vinyl or traditional."
        command.downgrade(cfg, "0009")
        with engine.connect() as db:
            assert db.scalar(text("SELECT count(*) FROM settings WHERE key = 'shopify_claims'")) == 0
        assert "new_folder_id" not in {c["name"] for c in inspect(engine).get_columns("workspaces")}


def test_no_way_back_once_another_workspace_has_something(alembic):
    cfg, engine = alembic
    command.upgrade(cfg, "head")
    with engine.begin() as db:
        db.execute(
            text(
                "INSERT INTO workspaces (name, tag, etsy_shop_name, shopify_shop_name, paused, last_mockup, "
                "last_product, last_render, last_alert) VALUES ('Other', 't', '', '', false, 0, 0, 0, 0)"
            )
        )
    command.downgrade(cfg, "0008")  # an empty one is nothing to show anyone
    command.upgrade(cfg, "head")
    with engine.begin() as db:
        db.execute(
            text(
                "INSERT INTO workspaces (name, tag, etsy_shop_name, shopify_shop_name, paused, last_mockup, "
                "last_product, last_render, last_alert) VALUES ('Other', 't', '', '', false, 0, 0, 0, 0)"
            )
        )
        other = db.scalar(text("SELECT id FROM workspaces WHERE name = 'Other'"))
        db.execute(
            text("INSERT INTO settings (workspace_id, key, value_json) VALUES (:w, 'auto_prepare', 'true')"),
            {"w": other},
        )
    with pytest.raises(RuntimeError, match="another workspace's"):
        command.downgrade(cfg, "0008")


def test_a_new_database_has_funkys_workspace(alembic):
    cfg, engine = alembic
    command.upgrade(cfg, "head")
    with engine.connect() as db:
        assert db.scalar(text("SELECT count(*) FROM settings WHERE workspace_id = 1")) == 4
        assert db.execute(text("SELECT id, last_mockup FROM workspaces")).all() == [(1, 0)]
