"""Workspaces (WORKSPACES_PLAN.md): who's asking and in which workspace, how a person is shown there and how far its
setting up has got, which workspaces the scheduled jobs run for, and Funky's files brought under its workspace as the
API starts. What the platform admin does with them is in api/admin.py."""

import filecmp
import json
import logging
import os
import shutil
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from api.db import every_workspace, session, workspace_of
from api.models import FUNKY, DriveConnection, Mockup, Product, ShopifyConnection, User, Workspace
from api.settings import get_settings
from api.storage import cache_dir, workspace_dir
from engine.guide import FUNKYS

log = logging.getLogger(__name__)


# why someone signed in is refused, as the web app is told it (`X-Refused`), and the answer's status and words
NO_ACCESS, PAUSED, NONE_OPEN, OTHER_OPEN = "no-access", "paused", "none-open", "other-open"
REFUSALS = {
    NO_ACCESS: (403, "this account has no access"),
    PAUSED: (403, "this workspace is paused"),
    NONE_OPEN: (409, "open a workspace first"),
    OTHER_OPEN: (409, "This tab shows another workspace: reload it"),
}


class Refused(Exception):
    """The signed-in address may not come in: `reason` is one of REFUSALS."""

    def __init__(self, reason: str):
        super().__init__(REFUSALS[reason][1])
        self.reason = reason


@dataclass(frozen=True)
class Caller:
    """Who's asking: the signed-in address, and the workspace it works in, with that workspace's name and image tag
    (none for a platform admin who has none open)."""

    email: str
    admin: bool  # a platform admin (ADMIN_EMAILS)
    member: bool  # of this workspace: a platform admin can be one too
    workspace: int | None
    tag: str = ""
    name: str = ""


def admin_emails() -> list[str]:
    return [e.strip().lower() for e in get_settings().admin_emails.split(",") if e.strip()]


def caller(email: str, opened: str = "") -> Caller:
    """The signed-in address and its workspace: a member's own; for a platform admin the one they `opened` (its tag),
    paused or not, else the one they're a member of, else none. Raises Refused for an address with no access, or a
    member of a paused workspace. Asked on every request, so one taken out is refused at the next."""
    email = email.strip().lower()
    admin = email in admin_emails()
    with every_workspace("sign-in") as db:
        mine = select(Workspace).join(User, User.workspace_id == Workspace.id)
        own = db.scalar(mine.where(func.lower(User.email) == email, User.active)) if email else None
        ws = own
        if admin and opened:
            ws = db.scalar(select(Workspace).where(Workspace.tag == opened)) or own
        if not admin and own is None:
            raise Refused(NO_ACCESS)
        if not admin and own.paused:
            raise Refused(PAUSED)
        if ws is None:
            return Caller(email, admin, False, None)
        return Caller(email, admin, own is not None and own.id == ws.id, ws.id, ws.tag, ws.name)


def shown_as(db: Session, email: str | None) -> str | None:
    """Who did something, as the workspace sees it: a member by their address, also one taken out since, and anyone
    else as "Admin", as only a platform admin can have been there. The history log keeps the address."""
    if not email or "@" not in email:
        return email
    if "members" not in db.info:  # read once a session: every card in a list asks
        db.info["members"] = {e.lower() for e in db.scalars(select(User.email))}
    return email if email.lower() in db.info["members"] else "Admin"


def setup(db: Session) -> dict:
    """How far the workspace's setting up has got: for its Library and New product, which say what's still to do, and
    for /admin."""
    ws = db.get(Workspace, workspace_of(db))
    drive = db.scalar(select(DriveConnection))
    in_drive = select(func.count()).select_from(Mockup).where(Mockup.in_drive)
    usable = Mockup.state == "ready", Mockup.approved_at.is_not(None)  # Mockup.selectable
    return {
        "drive": drive is not None,
        "output": drive is not None and drive.output_folder_id is not None,
        "library": ws.library_folder_id is not None,
        "shopify": db.scalar(select(ShopifyConnection.id)) is not None,
        "photos": db.scalar(in_drive),
        "approved": db.scalar(in_drive.where(*usable)),
        "products": db.scalar(select(func.count()).select_from(Product)),
    }


def every_id() -> list[int]:
    """Every workspace, for the jobs that run once for each."""
    with every_workspace("launcher") as db:
        return list(db.scalars(select(Workspace.id).order_by(Workspace.id)))


def to_sync() -> list[int]:
    """The workspaces whose library folder is checked in Drive: those that have picked one and aren't paused."""
    with every_workspace("launcher") as db:
        picked = Workspace.library_folder_id.is_not(None), Workspace.paused.is_(False)
        return list(db.scalars(select(Workspace.id).where(*picked).order_by(Workspace.id)))


# --- Funky's files ---------------------------------------------------------------------------------------------------


def _same_file(src: Path, dst: Path) -> None:
    """`src` at `dst` too: another name for the same file, which takes no time or disk (the saved answers are
    gigabytes, and the API must be up within a minute and a half of starting), else a copy, whole or not at all."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(f".{dst.name}.{os.getpid()}")
    tmp.unlink(missing_ok=True)
    try:
        try:
            os.link(src, tmp)
        except OSError:  # another disk, or a file this user doesn't own
            shutil.copy2(src, tmp)
        os.replace(tmp, dst)
    except BaseException:
        tmp.unlink(missing_ok=True)  # half a copy
        raise


def _files(folder: Path) -> Iterator[Path]:
    return (p for p in sorted(folder.rglob("*")) if p.is_file() and not p.name.startswith("."))


def bring_funkys_files(data_dir: Path) -> dict[str, int]:
    """Funky's saved AI answers, review designs and measuring-guide templates, brought to workspaces/1 from where they
    were before workspaces. Run at every start: what's there already is left alone, so it can stop halfway and be run
    again, and answers the old version saved after a way back are picked up. The originals stay. A saved answer that
    can't be read is left out (it couldn't be used before either); anything else that fails stops the start."""
    data_dir, home = Path(data_dir), workspace_dir(data_dir, FUNKY)
    n = {"answers": 0, "designs": 0, "guides": 0}
    for kind in ("ai", "sam3"):
        old, new = data_dir / "cache" / kind, cache_dir(data_dir, FUNKY, kind)
        for src in _files(old):
            dst = new / src.relative_to(old)
            if dst.exists():
                continue
            try:
                _same_file(src, dst)
            except OSError as e:
                log.warning("saved answer %s can't be brought to the workspace: %s", src.name, e)
                continue
            n["answers"] += 1
    designs = home / "review_designs"
    if not designs.exists() and (data_dir / "review_designs").is_dir():  # all at once: one removed later stays removed
        tmp = home / ".review_designs"
        shutil.rmtree(tmp, ignore_errors=True)
        tmp.mkdir(parents=True)
        for src in _files(data_dir / "review_designs"):
            _same_file(src, tmp / src.relative_to(data_dir / "review_designs"))
            n["designs"] += 1
        os.replace(tmp, designs)
    for platform, src in FUNKYS.items():  # from the code, where they're still changed until /admin takes them (step 3)
        dst = home / "guides" / f"{platform}.png"
        if not dst.is_file() or not filecmp.cmp(src, dst, shallow=False):
            dst.parent.mkdir(parents=True, exist_ok=True)
            tmp = dst.with_name(f".{dst.name}")
            shutil.copyfile(src, tmp)
            os.replace(tmp, dst)
            n["guides"] += 1
    return n


if __name__ == "__main__":
    # `files`: run by the API container after its migrations. `rooms`: Funky's rooms' folders by number, for the review
    # scripts on the Mac (scripts/local_app.py)
    if sys.argv[1:] == ["rooms"]:
        with session(FUNKY) as db:
            print(json.dumps({number: mid for number, mid in db.execute(select(Mockup.number, Mockup.id))}))
        sys.exit()
    if sys.argv[1:] != ["files"]:
        sys.exit("usage: python -m api.workspaces files | rooms")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    log.info("Funky's files under its workspace: %s", bring_funkys_files(get_settings().data_dir))
