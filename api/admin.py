"""What the platform admin does on /admin (WORKSPACES_PLAN.md, "Admin page"): every workspace with its members, how far
its setting up has got and what it spends; create, rename and pause one, set its spending cap (api/limits.py) and its
measuring-guide templates, add and take out members. And what's no workspace's to see: every one's costs side by side
with kie.ai's balance, and every error in full, the server's own among them. Works across the workspaces by name
(`every_workspace("admin")`), and only for ADMIN_EMAILS' accounts: for anyone else the routes don't exist
(api/main.py). A workspace goes by its tag here, never its internal id.
"""

import re
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from api import alerts, costs
from api.db import every_workspace, session
from api.models import Alert, AuditLog, User, Workspace
from api.settings import get_settings
from api.storage import guide_template, scratch, workspace_dir
from api.workspaces import setup
from engine import guide

GUIDE_MAX_BYTES = 40 * 2**20  # Funky's two are about 10 MB each
ADDRESS = re.compile(r"[^@\s,;<>\"]+@[^@\s,;<>\"]+\.[^@\s,;<>\".]+")


class AdminError(Exception):
    """A request that can't be done; the message is shown."""


def names() -> list[dict]:
    """Every workspace's tag and name, for the switch in the top bar."""
    with every_workspace("admin") as db:
        rows = db.execute(select(Workspace.tag, Workspace.name).order_by(Workspace.id))
        return [{"tag": tag, "name": name} for tag, name in rows]


def listing() -> list[dict]:
    """Every workspace, oldest first, with its members, how far its setting up has got, and this month's spending."""
    with every_workspace("admin") as db:
        rows = list(db.scalars(select(Workspace).order_by(Workspace.id)))
        members: dict[int, list[str]] = {}
        for ws, email in db.execute(select(User.workspace_id, User.email).where(User.active).order_by(User.email)):
            members.setdefault(ws, []).append(email)
    out = []
    for ws in rows:
        with session(ws.id) as db:
            done, spent = setup(db), costs.spent_this_month(db)
        has = {p: guide_template(get_settings().data_dir, ws.id, p) is not None for p in guide.PLATFORMS}
        own = {"tag": ws.tag, "name": ws.name, "paused": ws.paused, "members": members.get(ws.id, [])}
        out.append(own | done | {"spent_usd": round(spent, 4), "cap_usd": ws.spending_cap_usd, "guides": has})
    return out


def _workspace(db: Session, tag: str) -> Workspace:
    ws = db.scalar(select(Workspace).where(Workspace.tag == tag))
    if ws is None:
        raise LookupError("workspace not found")
    return ws


def _name(db: Session, name: str, but: Workspace | None = None) -> str:
    """A workspace's name, trimmed, and no other's: the switch and the errors tell workspaces apart by it."""
    name = " ".join(name.split())
    if not name:
        raise AdminError("give the workspace a name")
    for ws in db.scalars(select(Workspace)):
        if ws is not but and ws.name.casefold() == name.casefold():
            raise AdminError(f"there's already a workspace called {ws.name}")
    return name


def _log(db: Session, ws: Workspace, user: str, action: str, **data) -> None:
    """In that workspace's own history: who did it by their address, which its members never see."""
    db.add(AuditLog(workspace_id=ws.id, user_email=user, action=action, entity="workspace", data_json=data))


def create(name: str, user: str) -> str:
    """A new workspace, with nothing of its own yet. Returns its tag."""
    with every_workspace("admin") as db:
        ws = Workspace(name=_name(db, name))
        db.add(ws)
        db.flush()
        _log(db, ws, user, "workspace.create", name=ws.name)
        return ws.tag


def rename(tag: str, name: str, user: str) -> None:
    with every_workspace("admin") as db:
        ws = _workspace(db, tag)
        old, ws.name = ws.name, _name(db, name, but=ws)
        _log(db, ws, user, "workspace.rename", name=ws.name, was=old)


def set_cap(tag: str, usd: float | None, user: str) -> None:
    """The most it may spend on AI in a month; None: no limit."""
    with every_workspace("admin") as db:
        ws = _workspace(db, tag)
        was, ws.spending_cap_usd = ws.spending_cap_usd, usd
        _log(db, ws, user, "workspace.cap", usd=usd, was=was)


def set_paused(tag: str, paused: bool, user: str) -> None:
    """Paused, its members are refused at their next click, and its jobs stop as they start."""
    with every_workspace("admin") as db:
        ws = _workspace(db, tag)
        if ws.paused != paused:
            ws.paused = paused
            _log(db, ws, user, "workspace.pause" if paused else "workspace.resume")


def set_guide(data_dir: Path, tag: str, platform: str, data: bytes, user: str) -> None:
    """The template of its measuring guide for a shop (engine/guide), in place of one there."""
    if len(data) > GUIDE_MAX_BYTES:
        raise AdminError(f"the template is over {GUIDE_MAX_BYTES // 2**20} MB")
    try:
        guide.check(data)
    except ValueError as e:
        raise AdminError(str(e)) from e
    with every_workspace("admin") as db:
        ws = _workspace(db, tag)
        path = workspace_dir(data_dir, ws.id) / "guides" / f"{platform}.png"
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = scratch(path)
        tmp.write_bytes(data)
        tmp.replace(path)
        _log(db, ws, user, "guide.set", platform=platform)


def remove_guide(data_dir: Path, tag: str, platform: str, user: str) -> None:
    """Its products get no such guide from now on; those in Drive stay."""
    with every_workspace("admin") as db:
        ws = _workspace(db, tag)
        path = guide_template(data_dir, ws.id, platform)
        if path is None:
            raise LookupError(f"{ws.name} has no such template")
        path.unlink()
        _log(db, ws, user, "guide.remove", platform=platform)


def spending(period: str) -> dict:
    """Every workspace's spending in a period, oldest first, the total, and kie.ai's balance."""
    with every_workspace("admin") as db:
        said = costs.side_by_side(db, period)
        by_id = said.pop("rows")
        rows = [
            {"tag": tag, "name": name} | by_id.get(ws, costs.spending())
            for ws, tag, name in db.execute(select(Workspace.id, Workspace.tag, Workspace.name).order_by(Workspace.id))
        ]
    total = costs.spending()
    for r in rows:
        total["total_usd"] += r["total_usd"]
        total["calls"] += r["calls"]
        for part in ("providers", "purposes"):
            for k, usd in r[part].items():
                total[part][k] += usd
    return said | {"workspaces": rows, "total": total, "balance": costs.kie_balance()}


SERVERS = Alert.workspace_id.is_(None)  # the errors no workspace caused


def unread() -> int:
    """How many errors no workspace caused are unread, for the mark beside All workspaces in the top bar."""
    with every_workspace("admin") as db:
        return alerts.unread(db, SERVERS)


def errors(of: str = "", limit: int = 100) -> dict:
    """The newest errors in full, each with its workspace (None: no workspace caused it): everyone's, one workspace's
    (`of`, its tag), or the server's own (`of` is "server"). `unread` counts the server's own, which only the platform
    admin reads."""
    with every_workspace("admin") as db:
        named = {ws.id: {"tag": ws.tag, "name": ws.name} for ws in db.scalars(select(Workspace))}
        whose = [SERVERS] if of == "server" else [Alert.workspace_id == _workspace(db, of).id] if of else []
        rows = [alerts.in_full(a) | {"workspace": named.get(a.workspace_id)} for a in alerts.newest(db, limit, *whose)]
        return {"unread": alerts.unread(db, SERVERS), "errors": rows}


def mark_seen(ids: list[int]) -> int:
    """Mark read those of the server's own that were shown, by the negative numbers they go by here."""
    with every_workspace("admin") as db:
        return alerts.mark(db, SERVERS, Alert.id.in_([-n for n in ids if n < 0]))


def add_member(tag: str, email: str, user: str) -> None:
    """A Google account that may sign in to this workspace, kept in lower case. One that's still in ADMIN_EMAILS can be
    added too: that's how the shop's account goes from platform admin to member without being locked out. An account
    belongs to one workspace at a time."""
    email = email.strip().lower()
    if not ADDRESS.fullmatch(email) or len(email) > 320:
        raise AdminError("that isn't an email address")
    with every_workspace("admin") as db:
        ws = _workspace(db, tag)
        member = db.scalar(select(User).where(func.lower(User.email) == email))
        if member is None:
            db.add(User(workspace_id=ws.id, email=email))
        elif member.active:
            where = "this workspace" if member.workspace_id == ws.id else db.get(Workspace, member.workspace_id).name
            raise AdminError(f"{email} is already a member of {where}")
        else:  # taken out before, of this workspace or another
            member.workspace_id, member.email, member.active = ws.id, email, True
        _log(db, ws, user, "member.add", email=email)


def remove_member(tag: str, email: str, user: str) -> None:
    """Take an account out: refused at its next request. What it did still shows its address."""
    email = email.strip().lower()
    with every_workspace("admin") as db:
        ws = _workspace(db, tag)
        whose = User.workspace_id == ws.id, func.lower(User.email) == email, User.active
        member = db.scalar(select(User).where(*whose))
        if member is None:
            raise LookupError(f"{email} isn't a member of {ws.name}")
        member.active = False
        _log(db, ws, user, "member.remove", email=email)
