"""What stops a workspace's work (WORKSPACES_PLAN.md, "Spending cap" and "Pause"), both set on /admin.

- **The spending cap**, a month's AI spending in dollars. Once it's reached, whatever needs new paid answers is refused
  with REFUSED's words: preparing a photo and picking a design's rooms. Checked as it's asked for and again as its job
  starts, so a batch stops at the cap and only the jobs already running go over. What replays saved answers for free (a
  fix, preparing a prepared room again, an engine update) isn't checked but gated: `gate` is asked before each paid
  call, so it stops at the first one it would need. Renders, Swap previews and Save, with its Shopify text, always go
  through.
- **A pause.** The members can't sign in (api/workspaces.py). Nothing is synced, prepared, picked or saved, whether it's
  asked for by a platform admin looking at the workspace or was queued before the pause.

A stopped preparation leaves its mockup exactly as it was before it was queued, with why in `Mockup.stopped`
(api/library.py `put_back`), and the whole batch makes one alert.
"""

from collections.abc import Callable

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from api import alerts
from api.costs import spent_this_month
from api.db import session, workspace_of
from api.models import Mockup, Workspace

BUDGET, PAUSED = "budget", "paused"  # Mockup.stopped
REFUSED = {
    BUDGET: "This month's AI budget is used up: ask your admin",
    PAUSED: "This workspace is paused: resume it on the Workspaces page first",
}
# in the alert, and on the mockup it stopped
WHY = {BUDGET: "this month's AI budget was used up", PAUSED: "the workspace was paused"}


class Stopped(Exception):
    """The workspace's cap or a pause doesn't allow this. Not an AIError, which the preparation would carry on
    without."""

    def __init__(self, why: str):
        super().__init__(REFUSED[why])
        self.why = why


def reached(cap: float | None, spent: float) -> bool:
    """Whether a cap is used up: one of 0 allows nothing, none (None) everything."""
    return cap is not None and round(spent, 4) >= cap


def check(db: Session, paid: bool = True) -> None:
    """Raises Stopped when the workspace is paused, or for `paid` work when its cap is reached."""
    paused, cap = db.execute(select(Workspace.paused, Workspace.spending_cap_usd)).one()
    if paused:
        raise Stopped(PAUSED)
    if paid and cap is not None and reached(cap, spent_this_month(db)):
        raise Stopped(BUDGET)


def blocked(ws: int, paid: bool = True) -> str | None:
    """What keeps a job from its work, if anything: for the jobs that then only leave it for later."""
    try:
        with session(ws) as db:
            check(db, paid)
    except Stopped as e:
        return e.why
    return None


def gate(ws: int) -> Callable[[], None]:
    """For the AI clients of a job that should need no paid call: asked before each, it raises Stopped."""

    def allow() -> None:
        with session(ws) as db:
            check(db)

    return allow


def tell_rooms(db: Session, why: str) -> None:
    """The one alert for the preparations a cap or a pause stopped, however many: it counts the rooms still waiting."""
    db.flush()
    n = db.scalar(select(func.count()).select_from(Mockup).where(Mockup.stopped == why))
    rooms = "1 room wasn't prepared" if n == 1 else f"{n} rooms weren't prepared"
    title = "This month's AI budget is used up" if why == BUDGET else "The workspace was paused"
    then = "ask your admin for more, then prepare" if why == BUDGET else "prepare"
    them = "it" if n == 1 else "them"
    said = f"{rooms} and stayed as before: {then} {them} again."
    alerts.tell(db, workspace_of(db), why, title, said, "/library")


def tell_new_photos(db: Session, n: int, auto: bool) -> None:
    """The one alert for the new and changed photos a Drive check would have prepared. `auto`: it does once it can."""
    title = "New photos aren't being prepared: this month's AI budget is used up"
    waits = "1 photo is waiting" if n == 1 else f"{n} photos are waiting"
    then = "prepared by themselves" if auto else "yours to prepare"
    said = f"{waits} in Not prepared, {then} once there's budget again: next month, or when your admin allows more."
    alerts.tell(db, workspace_of(db), f"{BUDGET}:new", title, said, "/library?tab=new")


def tell_pick(db: Session, why: str, product_id: int, number: int, sku: str) -> None:
    title = f"The rooms for {sku} weren't picked: {WHY[why]}"
    alerts.tell(db, workspace_of(db), f"{why}:pick:{product_id}", title, "Open it to try again.", f"/products/{number}")
