"""Database engine and sessions (SQLAlchemy 2, psycopg 3). The API and the worker own the database; web never
touches it (HANDOVER §4.3).

A session serves one workspace and never another (WORKSPACES_PLAN.md, "How the separation holds" 3): `session(ws)`.
Whatever a query forgets to say, it finds, changes and deletes only that workspace's records, and what's added is that
workspace's, with its next number. A session opened any other way finds nothing. Raw SQL and queries on bare tables
would get past that, so a workspace's session refuses them. The few places that work across workspaces open
`every_workspace(why)` instead, by name (EVERY_WORKSPACE).
"""

from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache
from typing import Any

from sqlalchemy import Engine, create_engine, event, false, inspect, select, update
from sqlalchemy.orm import ORMExecuteState, Session, sessionmaker, with_loader_criteria

from api.models import DEFAULT_SETTINGS, Alert, Numbered, Owned, Setting, Workspace
from api.settings import get_settings

# who may work across workspaces: finding the signed-in address's workspace, the jobs that start one per workspace,
# the errors watch, and what only a platform admin sees
EVERY_WORKSPACE = ("sign-in", "launcher", "watch", "admin")


def sqlalchemy_url(url: str) -> str:
    """postgres:// and postgresql:// (as Elestio and .env give it) -> the psycopg 3 driver."""
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix) :]
    return url


@lru_cache
def get_engine() -> Engine:
    return create_engine(sqlalchemy_url(get_settings().database_url), pool_pre_ping=True)


@lru_cache
def _sessions() -> sessionmaker[Session]:
    return sessionmaker(get_engine(), expire_on_commit=False)


@contextmanager
def _opened(**info: Any) -> Iterator[Session]:
    s = _sessions()(info=info)
    try:
        yield s
        s.commit()
    except BaseException:
        s.rollback()
        raise
    finally:
        s.close()


def session(ws: int):
    """A workspace's session, which commits on success and rolls back on error."""
    if type(ws) is not int:  # nor True, which is 1
        raise TypeError(f"a session needs its workspace, not {ws!r}")
    return _opened(workspace=ws)


def every_workspace(why: str):
    """A session across all workspaces, for one of EVERY_WORKSPACE only. What it adds must say whose it is."""
    if why not in EVERY_WORKSPACE:
        raise ValueError(f"{why!r} may not work across workspaces")
    return _opened(every=why)


def workspace_of(db: Session) -> int:
    """The workspace a session serves."""
    return db.info["workspace"]


def tag_of(db: Session) -> str:
    """The tag in the workspace's image addresses: read once a session, as every card in a list asks for it."""
    if "tag" not in db.info:
        db.info["tag"] = db.scalar(select(Workspace.tag))
    return db.info["tag"]


def by_number[N: Numbered](db: Session, model: type[N], number: int) -> N | None:
    """The workspace's record with this number, as the browser knows it. The workspace is named here as well as by the
    session's filter: a number alone means a different record in each."""
    return db.scalar(select(model).where(model.workspace_id == workspace_of(db), model.number == number))


def get_setting(db: Session, key: str) -> Any:
    """A setting of the workspace, or its default."""
    row = setting_row(db, key)
    return DEFAULT_SETTINGS[key] if row is None else row.value_json


def setting_row(db: Session, key: str) -> Setting | None:
    return db.get(Setting, (workspace_of(db), key))


@event.listens_for(Session, "do_orm_execute")
def _own_records_only(state: ORMExecuteState) -> None:
    """Every select, update and delete, on any session (SQLAlchemy's recipe filters only selects)."""
    info = state.session.info
    if "every" in info:
        return
    if not state.is_orm_statement or state.is_insert:
        raise RuntimeError("a workspace's session takes ORM queries and added objects only (api/db.py)")
    ws = info.get("workspace")
    if ws is None:
        mine = with_loader_criteria(Owned, lambda cls: false(), include_aliases=True)
        me = with_loader_criteria(Workspace, false(), include_aliases=True)
    else:
        mine = with_loader_criteria(Owned, lambda cls: cls.workspace_id == ws, include_aliases=True)
        me = with_loader_criteria(Workspace, Workspace.id == ws, include_aliases=True)
    state.statement = state.statement.options(mine, me)


@event.listens_for(Session, "before_flush")
def _own_and_number(db: Session, _context, _instances) -> None:
    """New records get their workspace from the session, and their number from the workspace's counter. None is ever
    written for another workspace."""
    ws = db.info.get("workspace")
    for obj in [*db.new, *db.dirty, *db.deleted]:
        if not isinstance(obj, Owned):
            continue
        if ws is not None and obj.workspace_id is None and obj in db.new:
            obj.workspace_id = ws
        if ws is not None and obj.workspace_id != ws:
            raise RuntimeError(f"a {type(obj).__name__} of workspace {obj.workspace_id} in workspace {ws}'s session")
        if obj.workspace_id is None and not isinstance(obj, Alert):  # an alert without one is the platform admin's
            raise RuntimeError(f"a {type(obj).__name__} without a workspace")
    waiting: dict[tuple[int, str], list[Numbered]] = {}
    for obj in db.new:
        if isinstance(obj, Numbered) and obj.workspace_id is not None and obj.number is None:
            waiting.setdefault((obj.workspace_id, obj.counter), []).append(obj)
    for (owner, counter), objs in sorted(waiting.items(), key=lambda kv: kv[0]):
        column = Workspace.__table__.c[counter]
        # counted up in the database, which holds the row until the commit: two requests never get the same number
        counted = update(Workspace.__table__).where(Workspace.__table__.c.id == owner)
        last = db.connection().scalar(counted.values({counter: column + len(objs)}).returning(column))
        if last is None:
            raise RuntimeError(f"there is no workspace {owner}")
        objs.sort(key=lambda o: inspect(o).insert_order)  # numbered in the order they were added, as their ids are
        for number, obj in enumerate(objs, last - len(objs) + 1):
            obj.number = number
