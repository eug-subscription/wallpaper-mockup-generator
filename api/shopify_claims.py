"""What a workspace's every Shopify draft says beside the design's own text (WORKSPACES_PLAN.md, step 2): how its
wallpaper goes up, what it's made of, its stock, its tags. These are a shop's own to claim, so each sets them in
Settings, and a draft claims nothing until it has: another shop's claim on its products would be a false one, so there
is no default. Funky's were in the code until migration 0010 made them its setting.

Read at Save, so a draft gets what's set then, whenever its text was written.
"""

import re
from dataclasses import asdict, dataclass, replace
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from api.db import setting_row, workspace_of
from api.models import Setting, ShopifyConnection, Workspace

KEY = "shopify_claims"
SPELLINGS = ("us", "uk")
# Shopify's meta description has 160 characters, and the sentence before the ending takes up to 110 and a space
ENDING_MAX = 49
ALT_MAX = 125
STOCK_MAX = 1_000_000
LIST_MAX, LABEL_MAX = 30, 100
NEUTRAL_GUIDE_ALT = "How to measure your wall for wallpaper"
# a shop called one of these can't have its name refused in a text about wallpaper
ORDINARY = {"wallpaper", "wallpapers", "mural", "murals"}


class ClaimsError(Exception):
    """A setting that can't be kept; the message is shown."""


@dataclass(frozen=True)
class Claims:
    """The defaults are a shop's that has set nothing."""

    # the category fields, by the names the shop's own entries have; one it hasn't is left out (the app can't make them)
    methods: tuple[str, ...] = ()
    materials: tuple[str, ...] = ()
    sustainability: tuple[str, ...] = ()
    meta_ending: str = ""  # the end of every meta description
    stock: int | None = None  # a variant; None: as the model product has it
    # on every draft, and on every one but a children's design's; only those the shop has, never a new one
    tags: tuple[str, ...] = ()
    tags_not_kids: tuple[str, ...] = ()
    guide_alt: str = ""  # the measuring guide's alt text
    spelling: str | None = None  # us or uk, of the whole draft; None: US text, and the model's fixed text as it is


def claims_of(db: Session) -> Claims:
    """The workspace's own."""
    row = setting_row(db, KEY)
    return Claims() if row is None else from_json(row.value_json)


def from_json(stored: dict[str, Any]) -> Claims:
    lists = ("methods", "materials", "sustainability", "tags", "tags_not_kids")
    known = {k: v for k, v in stored.items() if k in Claims.__dataclass_fields__}
    return replace(Claims(), **known | {k: tuple(known.get(k) or ()) for k in lists})


def view(db: Session) -> dict:
    """Settings › On every Shopify draft. `set`: whether the shop has set them at all."""
    return {"set": setting_row(db, KEY) is not None, **asdict(claims_of(db))}


def _labels(values: list[str]) -> list[str]:
    """Trimmed, once each whatever the capitals."""
    out: dict[str, str] = {}
    for v in values:
        v = " ".join(str(v).split())
        if len(v) > LABEL_MAX:
            raise ClaimsError(f"“{v[:40]}…” is too long")
        if v:
            out.setdefault(v.casefold(), v)
    if len(out) > LIST_MAX:
        raise ClaimsError(f"at most {LIST_MAX} in each list")
    return list(out.values())


def save(db: Session, body: dict[str, Any]) -> None:
    """Keep the shop's claims, whole: what's empty is claimed no longer."""
    ending, alt = (" ".join((body.get(k) or "").split()) for k in ("meta_ending", "guide_alt"))
    if ending and ending[-1] not in ".!":
        ending += "."
    if len(ending) > ENDING_MAX:
        raise ClaimsError(f"the end of the meta description can have {ENDING_MAX} characters, this has {len(ending)}")
    if len(alt) > ALT_MAX:
        raise ClaimsError(f"the guide's alt text can have {ALT_MAX} characters, this has {len(alt)}")
    stock = body.get("stock")
    if stock is not None and not 0 <= stock <= STOCK_MAX:
        raise ClaimsError(f"the stock must be between 0 and {STOCK_MAX}")
    if body.get("spelling") not in SPELLINGS:
        raise ClaimsError("choose US or UK spelling")
    tags = _labels(body.get("tags") or [])
    every = {t.casefold() for t in tags}
    kept = Claims(
        methods=tuple(_labels(body.get("methods") or [])),
        materials=tuple(_labels(body.get("materials") or [])),
        sustainability=tuple(_labels(body.get("sustainability") or [])),
        meta_ending=ending,
        stock=stock,
        tags=tuple(tags),
        tags_not_kids=tuple(t for t in _labels(body.get("tags_not_kids") or []) if t.casefold() not in every),
        guide_alt=alt,
        spelling=body["spelling"],
    )
    row = setting_row(db, KEY)
    if row is None:
        db.add(Setting(key=KEY, value_json=asdict(kept)))
    else:
        row.value_json = asdict(kept)
    db.flush()


def own_names(db: Session) -> list[str]:
    """What the shop is called, which its text never says: the workspace's name, its shop names and its store's."""
    ws = db.get(Workspace, workspace_of(db))
    names = [ws.name, ws.etsy_shop_name, ws.shopify_shop_name, *db.scalars(select(ShopifyConnection.shop_name))]
    return list(dict.fromkeys(n.strip() for n in names if n and n.strip()))


def said_name(names: list[str], text: str) -> str | None:
    """The first of the shop's names a text says. One of several words is found whatever its capitals and however it's
    spaced ("FunkyDesigns"); one of a single word only as it's written, as it can be an ordinary word ("in full
    bloom", from a shop called Bloom)."""
    for name in names:
        words = name.split()
        if not re.search(r"\w", name) or name.casefold() in ORDINARY:
            continue
        whole = r"(?<!\w)" + r"\s?".join(map(re.escape, words)) + r"(?!\w)"
        if m := re.search(whole, text, re.I if len(words) > 1 else 0):
            return m.group()
    return None
