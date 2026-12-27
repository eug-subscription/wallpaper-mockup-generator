"""The database each test gets, empty: a SQLite file of its own, or with TEST_DATABASE_URL a Postgres (the build gate
runs the tests on both, as SQLite forgives what production's Postgres doesn't)."""

import os
from importlib import import_module
from pathlib import Path

from sqlalchemy import create_engine, make_url, text

from api import db as dbmod
from api.models import FUNKY, Base, Setting, Workspace
from api.settings import get_settings
from api.shopify_claims import KEY as CLAIMS

OWNER = "owner@example.com"  # the tests' platform admin (ADMIN_EMAILS)
# as the web app sends it from a page in Funky's workspace: the one open, and the one the page was opened in
OPEN = {"X-Workspace": "funkytag", "X-Tab": "funkytag"}
# what Funky's Shopify drafts say on every product, as migration 0010 has it
FUNKYS_CLAIMS = import_module("api.migrations.versions.0010_workspace_settings").FUNKYS
CACHED = (get_settings, dbmod.get_engine, dbmod._sessions)


def fresh_url(tmp_path: Path) -> str:
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        return f"sqlite:///{tmp_path / 'app.db'}"
    if not (make_url(url).database or "").startswith("test"):
        raise RuntimeError("TEST_DATABASE_URL is emptied by every test, so its database's name must start with 'test'")
    engine = create_engine(dbmod.sqlalchemy_url(url), isolation_level="AUTOCOMMIT")
    with engine.connect() as c:
        c.execute(text("DROP SCHEMA public CASCADE"))
        c.execute(text("CREATE SCHEMA public"))
    engine.dispose()
    return url


def use(tmp_path: Path, monkeypatch, **env: str):
    """An empty database with Funky's workspace, and DATA_DIR under `tmp_path`: for a fixture to `yield from`."""
    env = {"DATABASE_URL": fresh_url(tmp_path), "DATA_DIR": str(tmp_path / "data"), "ADMIN_EMAILS": OWNER} | env
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    for f in CACHED:
        f.cache_clear()
    Base.metadata.create_all(dbmod.get_engine())
    with dbmod.every_workspace("admin") as db:
        names = {"etsy_shop_name": "Lotus Wallpapers", "shopify_shop_name": "Funky Designs"}
        db.add(Workspace(name="Funky Designs", tag="funkytag", library_folder_id="funky-library", **names))
        db.flush()
        db.add(Setting(workspace_id=FUNKY, key=CLAIMS, value_json=FUNKYS_CLAIMS))
        assert db.get(Workspace, FUNKY) is not None
    yield tmp_path
    dbmod.get_engine().dispose()
    for f in CACHED:
        f.cache_clear()
