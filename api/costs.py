"""What the app spends on AI (HANDOVER §7.2, Costs). The kie.ai and fal.ai accounts also serve other projects, so
their own dashboards can't tell this app's spend apart: every paid call is recorded here as it's made instead
(`meter`), priced by kie.ai's credits or fal.ai's listed price. The spend before recording began is estimated once
from the cache, where each file is one paid answer (`estimate_past`).
"""

import logging
import struct
import sys
import time
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from api.db import session, setting_row
from api.models import FUNKY, AICall, AuditLog, Mockup, Product, Setting, now
from api.settings import get_settings
from api.storage import cache_dir
from engine.ai import AIError, KieProvider
from engine.ai.kie import USD_PER_CREDIT
from engine.prep.segment import USD_PER_REQUEST

log = logging.getLogger(__name__)

TZ = ZoneInfo("Europe/London")  # days and months as the shop sees them
PERIODS = ("month", "last_month", "30d", "all")
PROVIDERS = ("kie", "fal")
PURPOSES = ("prepare", "product", "other", "estimate")  # estimate: before recording began
MONTHLY_AFTER_DAYS = 92  # All time switches from daily to monthly bars past this
ESTIMATED_KEY = "costs_estimated"  # settings: when the one-off estimate ran, and what it counted
CHAT_CREDITS = 0.2  # an average chat answer, for the estimate only (a described photo is about 0.2-0.3 credits)
BALANCE_TTL = 300.0


def meter(
    ws: int, purpose: str, *, mockup_id: int | None = None, product_id: int | None = None
) -> Callable[[dict], None]:
    """A meter for the AI clients that records each paid call for `purpose`, as the workspace's. A call that can't be
    recorded is logged and the job carries on: the answer has been paid for either way."""

    def record(charge: dict) -> None:
        ref = charge.get("ref")
        try:
            with session(ws) as db:
                db.add(
                    AICall(
                        provider=charge["provider"],
                        kind=charge["kind"],
                        model=charge["model"],
                        credits=charge["credits"],
                        cost_usd=charge["usd"],
                        purpose=purpose,
                        mockup_id=mockup_id,
                        product_id=product_id,
                        ref=str(ref)[:100] if ref else None,
                    )
                )
        except SQLAlchemyError as e:
            log.warning("could not record a %s %s call: %s", charge["provider"], charge["kind"], e)

    return record


def _png_long_side(path: Path) -> int:
    with path.open("rb") as f:
        head = f.read(24)
    w, h = struct.unpack(">II", head[16:24])
    return max(w, h)


IMAGE_MODEL = "nano-banana-2-1"  # the only image model used so far, for the estimate
IMAGE_SIZES = {9.0: "4K", 6.0: "2K", 4.0: "1K"}  # its credits per image (HANDOVER §12)


def _image_credits(long_side: int) -> float:
    """Nano Banana 2.1 by output size: 4K 9 credits, 2K 6, 1K 4."""
    return 9.0 if long_side >= 3000 else 6.0 if long_side >= 1500 else 4.0


def estimate_past(db: Session, data_dir: Path) -> int:
    """Once, for Funky, the only shop with calls from before recording began (in FUNKY's session): one estimated row
    per cached paid answer older than the first recorded call, dated by its file.
    Chat answers (.json) at an average price, edited photos (.png) by their size, SAM 3 masks (.npz) at fal.ai's
    price. Calls whose answers were lost from the cache aren't counted. Returns the rows added."""
    if setting_row(db, ESTIMATED_KEY) is not None:
        return 0
    first = db.scalar(select(func.min(AICall.at)).where(AICall.estimated.is_(False)))
    until = min(now(), _aware(first)) if first else now()
    rows = []
    answers, masks = (cache_dir(data_dir, FUNKY, kind) for kind in ("ai", "sam3"))
    for path in sorted(answers.glob("*")) + sorted(masks.glob("*.npz")):
        at = datetime.fromtimestamp(path.stat().st_mtime, UTC)
        if at >= until:
            continue
        if path.suffix == ".json":  # which Gemini answered isn't kept with the answer
            provider, kind, model, credits = "kie", "chat", "gemini", CHAT_CREDITS
        elif path.suffix == ".png":
            provider, kind, model, credits = "kie", "image", IMAGE_MODEL, _image_credits(_png_long_side(path))
        elif path.suffix == ".npz":
            provider, kind, model, credits = "fal", "segment", "sam-3", None
        else:
            continue
        usd = credits * USD_PER_CREDIT if credits is not None else USD_PER_REQUEST
        rows.append(
            AICall(
                at=at,
                provider=provider,
                kind=kind,
                model=model,
                credits=credits,
                cost_usd=usd,
                purpose="estimate",
                estimated=True,
            )
        )
    db.add_all(rows)
    usd = round(sum(r.cost_usd for r in rows), 2)
    db.add(Setting(key=ESTIMATED_KEY, value_json={"until": until.isoformat(), "calls": len(rows), "usd": usd}))
    return len(rows)


def recording_since(db: Session) -> datetime:
    """When calls began to be recorded: the estimate's end, else the first recorded call, else now."""
    s = setting_row(db, ESTIMATED_KEY)
    if s is not None:
        return datetime.fromisoformat(s.value_json["until"])
    first = db.scalar(select(func.min(AICall.at)).where(AICall.estimated.is_(False)))
    return _aware(first) if first else now()


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)  # SQLite drops the zone


def _midnight(d: date) -> datetime:
    return datetime(d.year, d.month, d.day, tzinfo=TZ)


def spent_this_month(db: Session) -> float:
    """The workspace's AI spending since the 1st, as its Costs page's "This month" has it: what its cap is held against
    (api/limits.py)."""
    since = _midnight(datetime.now(TZ).date().replace(day=1))
    return db.scalar(select(func.sum(AICall.cost_usd)).where(AICall.at >= since)) or 0.0


def bounds(period: str, today: date, first: date | None) -> tuple[date, date]:
    """First and last day (inclusive) of a period, in the shop's time zone."""
    month = today.replace(day=1)
    if period == "month":
        return month, today
    if period == "last_month":
        last = month - timedelta(days=1)
        return last.replace(day=1), last
    if period == "30d":
        return today - timedelta(days=29), today
    return min(first or today, today), today


_balance: dict[str, Any] = {"at": -BALANCE_TTL, "credits": None}


def kie_balance() -> dict | None:
    """Credits left on the kie.ai account, at most 5 minutes old; None when it can't be read. The whole account's, which
    every workspace uses: for the platform admin alone."""
    s = get_settings()
    key = s.kie_api_key.get_secret_value()
    if s.ai_provider != "kie" or not key:
        return None
    if time.monotonic() - _balance["at"] > BALANCE_TTL:
        try:
            _balance["credits"] = KieProvider(key, [], "").balance()
        except AIError as e:
            log.warning("%s", e)
            _balance["credits"] = None
        _balance["at"] = time.monotonic()
    credits = _balance["credits"]
    return None if credits is None else {"credits": round(credits, 2), "usd": round(credits * USD_PER_CREDIT, 2)}


def _usd(x: float) -> float:
    return round(x, 4)


def images_saved(db: Session, after: datetime, end: datetime) -> int:
    """Images saved to Drive, each as its Etsy and Shopify files. A Save from before 27 Dec 2026 recorded only how many
    files it uploaded, the design on its own (the odd one) and a first Save's two measuring guides among them."""
    is_save = AuditLog.action == "product.saved"
    rows = db.execute(
        select(AuditLog.id, AuditLog.entity_id, AuditLog.data_json).where(
            is_save, AuditLog.at >= after, AuditLog.at < end
        )
    ).all()
    old = {r.entity_id for r in rows if "images" not in r.data_json}
    firsts = set(
        db.scalars(
            select(func.min(AuditLog.id)).where(is_save, AuditLog.entity_id.in_(old)).group_by(AuditLog.entity_id)
        )
    )
    guides = db.execute(select(Product.id, Product.guides_json).where(Product.id.in_(old)))
    guided = {pid for pid, g in guides if any(x.get("drive_file_id") for x in (g or {}).values())}

    def images(r) -> int:
        if "images" in r.data_json:
            return int(r.data_json["images"])
        n = int(r.data_json.get("files", 0)) // 2
        return max(0, n - 1) if r.id in firsts and r.entity_id in guided else n

    return sum(map(images, rows))


def summary(db: Session, period: str, today: date | None = None) -> dict:
    """The workspace's Costs page for a period: totals by provider, spend per day (per month on a long All time), what
    it went on, activity, unit costs, and the spend by model and image size (the Details drawer). Unit costs are
    measured on recorded calls only, against the activity since recording began, so the estimate never skews them."""
    today = today or datetime.now(TZ).date()
    first_at = db.scalar(select(func.min(AICall.at)))
    first_day = _aware(first_at).astimezone(TZ).date() if first_at else None
    first, last = bounds(period, today, first_day)
    start, end = _midnight(first), _midnight(last + timedelta(days=1))
    calls = db.execute(
        select(
            AICall.at,
            AICall.provider,
            AICall.cost_usd,
            AICall.purpose,
            AICall.estimated,
            AICall.kind,
            AICall.model,
            AICall.credits,
        ).where(AICall.at >= start, AICall.at < end)
    ).all()

    monthly = (last - first).days >= MONTHLY_AFTER_DAYS
    keys: list[date] = []
    d = first.replace(day=1) if monthly else first
    while d <= last:
        keys.append(d)
        d = (d.replace(day=28) + timedelta(days=4)).replace(day=1) if monthly else d + timedelta(days=1)
    series = {k: dict.fromkeys(PROVIDERS, 0.0) for k in keys}
    providers = {p: {"usd": 0.0, "calls": 0} for p in PROVIDERS}
    purposes = {p: {"usd": 0.0, "calls": 0} for p in PURPOSES}
    estimated = 0.0
    models: dict[tuple, dict] = {}  # by provider, kind, model, image size and estimated
    for at, provider, usd, purpose, est, kind, model, credits in calls:
        size = IMAGE_SIZES.get(credits) if kind == "image" and model == IMAGE_MODEL else None
        m = models.setdefault((provider, kind, model, size, est), {"usd": 0.0, "calls": 0, "low": usd, "high": usd})
        m["usd"] += usd
        m["calls"] += 1
        m["low"], m["high"] = min(m["low"], usd), max(m["high"], usd)
        day = _aware(at).astimezone(TZ).date()
        series[day.replace(day=1) if monthly else day][provider] += usd
        providers[provider]["usd"] += usd
        providers[provider]["calls"] += 1
        purposes[purpose]["usd"] += usd
        purposes[purpose]["calls"] += 1
        estimated += usd if est else 0.0

    since = max(start, recording_since(db))

    def activity(after: datetime) -> dict:
        return {
            "products": db.scalar(
                select(func.count()).select_from(Product).where(Product.created_at >= after, Product.created_at < end)
            ),
            "images_saved": images_saved(db, after, end),
            "mockups_prepared": db.scalar(
                select(func.count()).select_from(Mockup).where(Mockup.prepared_at >= after, Mockup.prepared_at < end)
            ),
        }

    measured = activity(since)
    recorded = {p: v["usd"] for p, v in purposes.items() if p != "estimate"}

    def per(usd: float, n: int) -> float | None:
        return _usd(usd / n) if n else None

    estimate = setting_row(db, ESTIMATED_KEY)
    return {
        "period": period,
        "first_day": first.isoformat(),
        "last_day": last.isoformat(),
        "total_usd": _usd(sum(v["usd"] for v in providers.values())),
        "providers": {p: {"usd": _usd(v["usd"]), "calls": v["calls"]} for p, v in providers.items()},
        "bucket": "month" if monthly else "day",
        "series": [{"date": k.isoformat(), **{p: _usd(v) for p, v in series[k].items()}} for k in keys],
        "purposes": [
            {"purpose": p, "usd": _usd(v["usd"]), "calls": v["calls"]}
            for p, v in purposes.items()
            if v["calls"] or p in ("prepare", "product")
        ],
        "activity": activity(start),
        "units": {
            "per_mockup": per(recorded["prepare"], measured["mockups_prepared"]),
            "per_product": per(recorded["product"], measured["products"]),
            "per_image": per(sum(recorded.values()), measured["images_saved"]),
            "since": since.astimezone(TZ).date().isoformat(),
        },
        "estimated": (
            {
                "usd": _usd(estimated),
                "until": datetime.fromisoformat(estimate.value_json["until"]).astimezone(TZ).date().isoformat(),
            }
            if estimated and estimate is not None
            else None
        ),
        "models": [
            {
                "provider": provider,
                "kind": kind,
                "model": model,
                "size": size,
                "estimated": est,
                "calls": m["calls"],
                "usd": _usd(m["usd"]),
                "each_usd": _usd(m["low"]) if m["low"] == m["high"] else None,  # None: it varies (chat)
            }
            for (provider, kind, model, size, est), m in sorted(models.items(), key=lambda kv: -kv[1]["usd"])
        ],
        "recording_since": recording_since(db).astimezone(TZ).date().isoformat(),
    }


def side_by_side(db: Session, period: str, today: date | None = None) -> dict:
    """Every workspace's spending in a period, for /admin: a row each, by its internal id, with its total by provider
    and by purpose. `db` is a session across them all. All time starts at the first call any of them made."""
    today = today or datetime.now(TZ).date()
    first_at = db.scalar(select(func.min(AICall.at)))
    first, last = bounds(period, today, _aware(first_at).astimezone(TZ).date() if first_at else None)
    in_period = AICall.at >= _midnight(first), AICall.at < _midnight(last + timedelta(days=1))
    sums = func.sum(AICall.cost_usd), func.count()
    by = AICall.workspace_id, AICall.provider, AICall.purpose
    rows: dict[int, dict] = {}
    for ws, provider, purpose, usd, calls in db.execute(select(*by, *sums).where(*in_period).group_by(*by)):
        row = rows.setdefault(ws, spending())
        row["total_usd"] += usd
        row["calls"] += calls
        row["providers"][provider] += usd
        row["purposes"][purpose] += usd
    return {"period": period, "first_day": first.isoformat(), "last_day": last.isoformat(), "rows": rows}


def spending() -> dict:
    """One workspace's row of `side_by_side`, with nothing spent yet."""
    return {
        "total_usd": 0.0,
        "calls": 0,
        "providers": dict.fromkeys(PROVIDERS, 0.0),
        "purposes": dict.fromkeys(PURPOSES, 0.0),
    }


def main() -> None:
    """`python -m api.costs estimate`: the one-off estimate, run by the API container after its migrations."""
    if sys.argv[1:] != ["estimate"]:
        sys.exit("usage: python -m api.costs estimate")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    with session(FUNKY) as db:
        n = estimate_past(db, get_settings().data_dir)
    log.info("cost estimate: %d past calls counted", n)


if __name__ == "__main__":
    main()
