"""The Shopify step of Save (SHOPIFY_PLAN.md, "How it works"): a draft product in the shop, copied from the model
product for the design's kind and filled in, with the product's saved images in order.

It runs after Drive, never before, and a Shopify failure never undoes Drive. Each stage is recorded in the product's
`shopify_json` as soon as it's done, so Save again does only what's missing and never makes a second draft:

1. the text, written once and kept (step 1: a stand-in from the product's name; step 2: the chat model), so a draft
   deleted in Shopify is made again with the same text;
2. the copy: the model product duplicated without its images, as a draft, with the final title (which names its URL);
3. the model's values replaced: description (the text's paragraphs before the model's fixed blocks), tags and SEO;
   SKUs; metafields (short description, subtitle, colour, theme, application method; the model's design values and
   any review metafields removed); out of any manual collection; 999 in stock a variant at the model's location; on
   the model's sales channels;
4. the images: rooms, the design on its own and the measuring guide uploaded from the server, the materials guide
   attached from the shop's Files, then moved into place (the first room, the design, the materials guide, the
   measuring guide, the other rooms). A later Save adds its new images to the same draft, each after the image of the
   nearest earlier one still there, and leaves alone what's been moved or removed by hand.

Only drafts it made are touched: once a draft is made Active or archived in Shopify, the app no longer adds to it. The
app never deletes or overwrites anything in Shopify but the model's values on a draft it has just copied (CLAUDE.md
non-negotiable 3).
"""

import html
import json
import logging
import re
import time
import uuid
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path

from sqlalchemy import select

from api.db import session
from api.models import Mockup, Product, Render, ShopifyConnection, now
from api.shopify import Shopify, ShopifyError, ShopifyUnavailable
from api.storage import export_dir
from engine.ai import AIError

log = logging.getLogger(__name__)

# The shop's own tags every product carries, copied from the model (Mural only on murals; owner, 19 Dec 2026). The
# text's tags come from the shop's list besides these, never the status tags.
SHOP_WIDE_TAGS = ("Wallpaper", "New", "Peel and Stick", "Pre-pasted", "Mural")
NEVER_TAGS = ("Sale", "Bestseller")
REVIEW_NAMESPACES = ("reviews", "loox")  # Shopify's own and Loox's: never on a new product
STOCK = 999  # printed on demand (owner, 19 Dec 2026)
# the application methods every product lists (owner, 19 Dec 2026), by name: the shop may have others, such as Other
METHODS = ("Peel & stick", "Pre-pasted", "Vinyl", "Traditional")
# metafields: (namespace, key, type); the category ones point at the shop's entries of a metaobject type
SHORT_DESCRIPTION = ("custom", "product_short_description", "multi_line_text_field")
SUBTITLE = ("descriptors", "subtitle", "single_line_text_field")
COLOUR = ("shopify", "color-pattern", "list.metaobject_reference")
THEME = ("shopify", "theme", "list.metaobject_reference")
METHOD = ("shopify", "wallpaper-application-method", "list.metaobject_reference")
ENTRY_TYPES = {
    "colours": "shopify--color-pattern",
    "themes": "shopify--theme",
    "methods": "shopify--wallpaper-application-method",
}
# the theme's limits on the live shop (its metafield definitions, 19 Dec 2026)
SUBTITLE_MAX = 70
SHORT_DESCRIPTION_MAX = 600
ALT_MAX = 125
# the images that aren't rooms, by their key in shopify_json's media (rooms are "01"…"10", by slot)
DESIGN, MATERIALS, GUIDE = "design", "materials", "guide"
FIXED = (DESIGN, MATERIALS, GUIDE)
COPY_WAIT = 120.0  # seconds to wait for Shopify's copy of the model before Save says to try again
JOB_WAIT = 30.0
POLL = 2.0  # seconds between looks at the copy and the reordering
CHUNK = 100

TextWriter = Callable[[dict, dict], dict]

# --- GraphQL documents (API 2026-10; checked on the dev store, 19 Dec 2026) ----------------------------------------

STATUS = "query DraftStatus($id: ID!) { product(id: $id) { id status } }"
MODEL = """query ModelProduct($id: ID!) { product(id: $id) { id title
  resourcePublicationsV2(first: 50) { nodes { isPublished publication { id } } }
  variants(first: 1) { nodes { sku inventoryItem { inventoryLevels(first: 1) { nodes { location { id } } } } } } } }"""
TAGS = """query ShopTags($after: String) { productTags(first: 250, after: $after) { nodes
  pageInfo { hasNextPage endCursor } } }"""
ENTRIES = """query ShopEntries($type: String!, $after: String) { metaobjects(type: $type, first: 250, after: $after) {
  nodes { id displayName } pageInfo { hasNextPage endCursor } } }"""
DUPLICATE = """mutation CopyModel($id: ID!, $title: String!) { productDuplicate(productId: $id, newTitle: $title,
  newStatus: DRAFT, includeImages: false, synchronous: false) {
  newProduct { id handle } productDuplicateOperation { id status } userErrors { field message } } }"""
OPERATION = """query CopyOperation($id: ID!) { productOperation(id: $id) { status
  ... on ProductDuplicateOperation { newProduct { id handle } userErrors { field message } } } }"""
# the newest products, with no search filter: Shopify's search can lag behind a product just made
RECENT = """query RecentProducts { products(first: 20, sortKey: CREATED_AT, reverse: true) {
  nodes { id handle title status createdAt variants(first: 1) { nodes { sku } } } } }"""
DRAFT_TEXT = "query DraftText($id: ID!) { product(id: $id) { descriptionHtml tags } }"
DRAFT_METAFIELDS = (
    "query DraftMetafields($id: ID!) { product(id: $id) { metafields(first: 100) { nodes { namespace key } } } }"
)
DRAFT_COLLECTIONS = """query DraftCollections($id: ID!) { product(id: $id) { collections(first: 100) {
  nodes { id ruleSet { appliedDisjunctively } } } } }"""
UPDATE = """mutation UpdateDraft($p: ProductUpdateInput!) { productUpdate(product: $p) {
  product { id } userErrors { field message } } }"""
VARIANTS = """query DraftVariants($id: ID!, $after: String) { product(id: $id) { variants(first: 100, after: $after) {
  nodes { id } pageInfo { hasNextPage endCursor } } } }"""
STOCK_LEVELS = """query DraftStock($id: ID!, $loc: ID!, $after: String) { product(id: $id) {
  variants(first: 100, after: $after) { nodes { inventoryItem { id inventoryLevel(locationId: $loc) { id } } }
  pageInfo { hasNextPage endCursor } } } }"""
SKUS = """mutation SetSkus($id: ID!, $v: [ProductVariantsBulkInput!]!) { productVariantsBulkUpdate(productId: $id,
  variants: $v) { userErrors { field message } } }"""
METAFIELDS_SET = """mutation SetMetafields($m: [MetafieldsSetInput!]!) { metafieldsSet(metafields: $m) {
  metafields { id } userErrors { field message } } }"""
METAFIELDS_DELETE = """mutation DeleteMetafields($m: [MetafieldIdentifierInput!]!) { metafieldsDelete(metafields: $m) {
  deletedMetafields { key } userErrors { field message } } }"""
ACTIVATE = """mutation StockAt($item: ID!, $loc: ID!) { inventoryActivate(inventoryItemId: $item, locationId: $loc) {
  inventoryLevel { id } userErrors { field message } } }"""
SET_STOCK = """mutation SetStock($input: InventorySetQuantitiesInput!, $key: String!) {
  inventorySetQuantities(input: $input) @idempotent(key: $key) { inventoryAdjustmentGroup { id }
  userErrors { field message } } }"""
PUBLISH = """mutation PublishDraft($id: ID!, $input: [PublicationInput!]!) {
  publishablePublish(id: $id, input: $input) { userErrors { field message } } }"""
STAGE = """mutation StageImage($input: [StagedUploadInput!]!) { stagedUploadsCreate(input: $input) {
  stagedTargets { url resourceUrl parameters { name value } } userErrors { field message } } }"""
ATTACH = """mutation AttachImage($p: ProductUpdateInput!, $m: [CreateMediaInput!]) {
  productUpdate(product: $p, media: $m) { product { media(first: 250) { nodes { id } } } userErrors { field message } }
}"""
ATTACH_FILE = """mutation AttachFile($f: [FileUpdateInput!]!) { fileUpdate(files: $f) { files { id }
  userErrors { field message } } }"""
MEDIA = "query DraftMedia($id: ID!) { product(id: $id) { media(first: 250) { nodes { id } } } }"
REORDER = """mutation PlaceImages($id: ID!, $moves: [MoveInput!]!) { productReorderMedia(id: $id, moves: $moves) {
  job { id done } mediaUserErrors { field message } } }"""
JOB = "query ReorderJob($id: ID!) { job(id: $id) { done } }"


# --- what the product has --------------------------------------------------------------------------------------------


def slot_key(slot: int) -> str:
    return f"{slot:02d}"


def connection(db) -> ShopifyConnection | None:
    return db.scalars(select(ShopifyConnection).order_by(ShopifyConnection.id.desc())).first()


def admin_url(store: str, product_id: str) -> str:
    """The product's page in the Shopify admin."""
    shop, number = store.removesuffix(".myshopify.com"), product_id.rsplit("/", 1)[-1]
    return f"https://admin.shopify.com/store/{shop}/products/{number}"


def saved_keys(p: Product, renders: list[Render]) -> list[str]:
    """The images the draft is to have, as they're in Drive: each room's Shopify file by slot, the design on its own,
    the materials guide (from the shop's Files) and the measuring guide when the product has one."""
    rooms = [slot_key(r.slot) for r in renders if (r.exports_json or {}).get("shopify", {}).get("drive_file_id")]
    if not rooms:
        return []
    keys = rooms + ([DESIGN] if (p.design_export_json or {}).get("drive_file_id") else []) + [MATERIALS]
    return keys + ([GUIDE] if (p.guides_json or {}).get("shopify", {}).get("drive_file_id") else [])


def pending(p: Product, renders: list[Render], conn: ShopifyConnection | None) -> bool:
    """Shopify work Save can still do: the product's draft isn't finished, or images saved since aren't in place on it
    (`placed`: an image is added first, then moved, and either can fail). Never
    for a product that gets no draft, one in another store, or one left alone (not a draft any more). An image added
    to the draft once is done, even if removed by hand since (owner, 19 Dec 2026)."""
    sj = p.shopify_json or {}
    if not sj.get("store") or conn is None or conn.store != sj["store"] or sj.get("left_alone"):
        return False
    keys = saved_keys(p, renders)
    if not keys:
        return False
    return not sj.get("done") or any(k not in (sj.get("placed") or []) for k in keys)


def view(p: Product, renders: list[Render], conn: ShopifyConnection | None) -> dict | None:
    """The product page's Shopify line: the draft's link in the admin (kept after the 30-day clean-up), its last error,
    and whether Save has Shopify work left."""
    sj = p.shopify_json or {}
    if not sj.get("store"):
        return None
    pid = sj.get("product_id")
    return {
        "url": admin_url(sj["store"], pid) if pid else None,
        "status": sj.get("status"),
        "error": sj.get("error"),
        "pending": pending(p, renders, conn),
        "left_alone": bool(sj.get("left_alone")),
    }


def facts_of(db, p: Product, renders: list[Render]) -> dict:
    """What the text is written from: only what the app knows (SHOPIFY_PLAN.md, "How it works" 1)."""
    ids = {r.mockup_id for r in renders if r.mockup_id}
    rooms = {m.id: m for m in db.scalars(select(Mockup).where(Mockup.id.in_(ids)))} if ids else {}
    images = {}
    for r in renders:
        if (r.exports_json or {}).get("shopify", {}).get("drive_file_id"):
            room = (rooms.get(r.mockup_id).descriptor_json or {}).get("room", {}) if r.mockup_id in rooms else {}
            images[slot_key(r.slot)] = {
                "slot": r.slot,
                "label": r.label,
                "room_type": r.room_type,
                "summary": room.get("summary", ""),
            }
    return {
        "id": p.id,
        "sku": p.sku,
        "name": p.name,
        "kind": p.kind,
        "repeat_in": p.repeat_in,
        "design": p.design_json or {},
        "images": images,
    }


# --- the text ------------------------------------------------------------------------------------------------------


def stand_in_text(facts: dict, lists: dict) -> dict:
    """Step 1's text, until step 2 writes it with the chat model: a title in the shop's style from the product's name
    (mural titles say Mural; pattern titles end in Wallpaper and never say Pattern; owner, 19 Dec 2026) and nothing
    else, so the model's text, colour, theme, short description and subtitle are cleared from the draft."""
    name = re.sub(r"\s+", " ", facts["name"]).strip()
    if facts["kind"] == "mural":
        title = name if "mural" in name.lower() else f"{name} Mural Wallpaper"
    else:
        name = re.sub(r"\s*\bpatterns?\b", "", name, flags=re.I).strip() or name
        title = name if name.lower().endswith("wallpaper") else f"{name} Wallpaper"
    return {"title": title}


def _one_line(s: str, limit: int) -> str:
    s = re.sub(r"\s+", " ", str(s or "")).strip()
    return s if len(s) <= limit else s[: limit - 1].rsplit(" ", 1)[0].rstrip(" ,;:-") + "…"


def _picks(chosen, allowed) -> list[str]:
    """The chosen labels that are in the shop's list, as the shop spells them, once each: never a new one."""
    canon = {a.lower(): a for a in allowed}
    out = []
    for x in chosen or []:
        label = canon.get(str(x).strip().lower())
        if label and label not in out:
            out.append(label)
    return out


def clean_text(raw: dict, lists: dict, facts: dict) -> dict:
    """The text as the draft takes it: colour, theme and tags only from the shop's lists (never a new one, never Sale
    or Bestseller, the shop-wide tags left to the model), lengths within the theme's limits, one-line alt texts."""
    tags = [t for t in _picks(raw.get("tags"), lists["tags"]) if t not in NEVER_TAGS + SHOP_WIDE_TAGS]
    alts = {}
    for key, alt in (raw.get("alts") or {}).items():
        alt = _one_line(alt, ALT_MAX).rstrip(".!?,;:")
        if alt and alt not in alts.values():
            alts[str(key)] = alt
    return {
        "title": _one_line(raw.get("title") or facts["name"], 255),
        "paragraphs": [p for p in (str(x).strip() for x in raw.get("paragraphs") or []) if p],
        "seo_title": _one_line(raw.get("seo_title"), 70),
        "seo_description": _one_line(raw.get("seo_description"), 320),
        "short_description": str(raw.get("short_description") or "").strip()[:SHORT_DESCRIPTION_MAX],
        "subtitle": _one_line(raw.get("subtitle"), SUBTITLE_MAX),
        "colours": _picks(raw.get("colours"), lists["colours"]),
        "themes": _picks(raw.get("themes"), lists["themes"]),
        "tags": tags,
        "alts": alts,
    }


def paragraph_html(text: str) -> str:
    """A paragraph of the text as HTML: escaped, with **keywords** in bold, as the shop's descriptions have them."""
    body = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", html.escape(text, quote=False))
    return f"<p>{body}</p>"


LEADING_PARAGRAPHS = re.compile(r"^(\s*<p\b[^>]*>.*?</p>)*\s*", re.S | re.I)


def fixed_blocks(description: str) -> str:
    """The model's fixed blocks (materials, sizes, delivery, package contents): everything after its leading
    paragraphs about the design, which start every model description (EV181, EV164: `<p>`s, then `<div>`s)."""
    return description[LEADING_PARAGRAPHS.match(description).end() :]


def split_description(description: str) -> tuple[int, str]:
    """For Settings' Check: how many paragraphs about the design the model has, and its fixed blocks' first line."""
    head = LEADING_PARAGRAPHS.match(description).group(0)
    count = len(
        [p for p in re.findall(r"<p\b[^>]*>(.*?)</p>", head, re.S | re.I) if re.sub(r"<[^>]+>|&nbsp;", "", p).strip()]
    )
    first = next(
        (s for s in (re.sub(r"<[^>]+>", "", x).strip() for x in fixed_blocks(description).split("\n")) if s), ""
    )
    return count, html.unescape(first)[:120]


# --- the images' order ---------------------------------------------------------------------------------------------


def sequence(lead: str | None, keys) -> list[str]:
    """The draft's images in order: the first room, the design on its own, the materials and measuring guides, then the
    other rooms by slot (owner, 19 Dec 2026). A room before the first, saved later, goes before it."""
    rooms = sorted(k for k in keys if k not in FIXED)
    if lead is None:
        return list(FIXED) + rooms
    return [k for k in rooms if k < lead] + [lead, *FIXED] + [k for k in rooms if k > lead]


def placement(current: list[str], order: list[str], media: dict[str, str], new: list[str]) -> list[dict]:
    """Moves that put each new image just after the nearest image before it in `order` still on the draft, or first
    when there's none; everything else stays where it is, as moved by hand. `current` is the draft's media as Shopify
    has it now, with the new images last (just added). Moves run in order, each from where the last left things."""
    fresh = {media[k] for k in new}
    out = [m for m in current if m not in fresh]
    for k in [k for k in order if k in new and media[k] in current]:
        before = [media[j] for j in order[: order.index(k)] if j in media and media[j] in out]
        out.insert(out.index(before[-1]) + 1 if before else 0, media[k])
    moved = sorted((m for m in out if m in fresh), key=out.index)
    return [{"id": m, "newPosition": str(out.index(m))} for m in moved]


# --- the step --------------------------------------------------------------------------------------------------------


def run(
    product_id: int,
    data_dir: Path,
    client_for: Callable[[ShopifyConnection], Shopify],
    write_text: TextWriter = stand_in_text,
    sleep: Callable[[float], None] = time.sleep,
) -> str | None:
    """Save's Shopify step, after Drive. Returns a message for the product page when the draft couldn't be finished
    or was left alone, else None. Records what it did as it goes, so it never raises for Shopify's sake."""
    with session() as db:
        p = db.get(Product, product_id)
        sj = dict(p.shopify_json or {})
        conn = connection(db)
        if not sj.get("store") or conn is None or conn.store != sj["store"]:
            return None
        renders = list(db.scalars(select(Render).where(Render.product_id == product_id).order_by(Render.slot)))
        keys = saved_keys(p, renders)
        if not keys:
            return None
        if sj.get("left_alone"):
            return _left_alone_note(sj, keys)
        exports = export_dir(data_dir, product_id) / "Shopify"
        files = {
            slot_key(r.slot): exports / r.exports_json["shopify"]["name"] for r in renders if slot_key(r.slot) in keys
        }
        if DESIGN in keys:
            files[DESIGN] = exports / p.design_export_json["name"]
        if GUIDE in keys:
            files[GUIDE] = exports / p.guides_json["shopify"]["name"]
        step = Step(
            product_id,
            sj,
            facts_of(db, p, renders),
            keys,
            files,
            conn.models_json.get(p.kind) or {},
            (conn.materials_json or {}).get("id"),
            write_text,
            sleep,
        )
    try:
        step.shop = client_for(conn)
        return step.run()
    except (ShopifyError, AIError, OSError) as e:
        log.warning("shopify step of product %s failed: %s", product_id, e)
        why = str(e).rstrip(".")  # Shopify's own messages end in a full stop
        step.record(error=why[:500])
        return f"Saved to Drive, but the Shopify draft isn't finished: {why}. Save again to finish it."


def _left_alone_note(sj: dict, keys: list[str]) -> str | None:
    """What the app left undone on a product that isn't a draft any more, if anything."""
    status = (sj.get("status") or "").lower()
    if not sj.get("done"):
        return (
            f"Saved to Drive. The Shopify product is {status} now, before the app had finished it, so it's left as it "
            "is: check its text, SKUs, tags and images in Shopify."
        )
    if any(k not in (sj.get("media") or {}) for k in keys):
        return f"Saved to Drive. The Shopify product is {status} now, so the new images weren't added to it."
    return None


class Step:
    """One run of the Shopify step for one product. `sj` is its shopify_json, written back after every stage."""

    def __init__(self, product_id, sj, facts, keys, files, model, materials_id, write_text, sleep):
        self.product_id, self.sj, self.facts, self.keys, self.files = product_id, sj, facts, keys, files
        self.model_ref, self.materials_id, self.write_text, self.sleep = model, materials_id, write_text, sleep
        self.shop: Shopify | None = None
        self._model: dict | None = None
        self._lists: dict | None = None

    def record(self, **changes) -> None:
        """Merge into shopify_json and commit straight away (a key set to None is removed)."""
        for k, v in changes.items():
            if v is None:
                self.sj.pop(k, None)
            else:
                self.sj[k] = v
        with session() as db:
            db.get(Product, self.product_id).shopify_json = dict(self.sj)

    def done_stage(self, name: str) -> None:
        self.record(stages={**self.sj.get("stages", {}), name: True})

    @property
    def draft(self) -> str:
        return self.sj["product_id"]

    # --- reads ---------------------------------------------------------------------------------------------------

    @property
    def model(self) -> dict:
        """The model product for the kind: its channels and its stock location (read once a run, only when needed)."""
        if self._model is None:
            kind = self.facts["kind"]
            mid = self.model_ref.get("id")
            if not mid:
                raise ShopifyError(f"no {kind} model product is set: choose one in Settings › Shopify")
            got = self.shop.query(MODEL, {"id": mid})["product"]
            if got is None:
                raise ShopifyError(
                    f"the {kind} model product ({self.model_ref.get('title', mid)}) isn't in Shopify any "
                    "more: choose another in Settings › Shopify"
                )
            levels = [lv for v in got["variants"]["nodes"] for lv in v["inventoryItem"]["inventoryLevels"]["nodes"]]
            if not levels:
                raise ShopifyError(f"the {kind} model product has no stock location: stock it in Shopify first")
            self._model = {
                "id": got["id"],
                "sku": got["variants"]["nodes"][0]["sku"],
                "location": levels[0]["location"]["id"],
                "publications": [
                    n["publication"]["id"] for n in got["resourcePublicationsV2"]["nodes"] if n["isPublished"]
                ],
            }
        return self._model

    @property
    def lists(self) -> dict:
        """The shop's tags and its colour, theme and application-method entries, read at each Save (labels -> IDs)."""
        if self._lists is None:
            tags = self.shop.pages(TAGS, {}, ["productTags"])
            entries = {
                name: {n["displayName"]: n["id"] for n in self.shop.pages(ENTRIES, {"type": t}, ["metaobjects"])}
                for name, t in ENTRY_TYPES.items()
            }
            self._lists = {"tags": tags, **entries}
        return self._lists

    def media_ids(self) -> list[str]:
        got = self.shop.query(MEDIA, {"id": self.draft})["product"]
        return [n["id"] for n in got["media"]["nodes"]]

    # --- the run -------------------------------------------------------------------------------------------------

    def run(self) -> str | None:
        if self.sj.get("product_id"):
            got = self.shop.query(STATUS, {"id": self.draft})["product"]
            if got is None:  # deleted in Shopify: made again, with every saved image and the text kept from the first
                log.info("product %s: its Shopify draft is gone, making it again", self.product_id)
                for k in (
                    "product_id",
                    "handle",
                    "stages",
                    "media",
                    "placed",
                    "lead",
                    "done",
                    "status",
                    "copy",
                    "pending_media",
                ):
                    self.sj.pop(k, None)
                self.record(remade_at=now().isoformat())
            elif got["status"] != "DRAFT":
                self.record(status=got["status"], left_alone=True, error=None)
                return _left_alone_note(self.sj, self.keys)
        if not self.sj.get("text"):
            self.record(text=clean_text(self.write_text(self.facts, self.lists), self.lists, self.facts))
        if not self.sj.get("product_id"):
            self.copy()
        stages = self.sj.get("stages", {})
        for name, stage in (
            ("text", self.set_text),
            ("skus", self.set_skus),
            ("metafields", self.set_metafields),
            ("collections", self.leave_manual_collections),
            ("stock", self.set_stock),
            ("channels", self.publish),
        ):
            if not stages.get(name):
                stage()
                self.done_stage(name)
        self.attach_images()
        self.place_images()
        self.record(done=True, status="DRAFT", error=None, done_at=now().isoformat())
        return None

    def copy(self) -> None:
        """The model duplicated as a draft with the final title, without its images; run by Shopify in the background
        and polled (as Shopify advises for products with many variants). Never twice: the attempt is recorded before the
        call and the operation as soon as Shopify answers, so after a lost answer or a killed process the shop's newest
        products are looked through first."""
        title = self.sj["text"]["title"]
        state = self.sj.get("copy") or {}
        if not state.get("operation") and state.get("since"):
            found = self.find_copy(title, state["since"])
            if found:
                self.record(product_id=found["id"], handle=found["handle"], copy=None, status="DRAFT")
                return
        if not state.get("operation"):
            model = self.model["id"]
            since = (now() - timedelta(minutes=2)).isoformat()
            self.record(copy={"since": since})
            got = self.duplicate(model, title)
            if (got.get("newProduct") or {}).get("id"):
                self.record(
                    product_id=got["newProduct"]["id"], handle=got["newProduct"]["handle"], copy=None, status="DRAFT"
                )
                return
            state = {"operation": got["productDuplicateOperation"]["id"], "since": since}
            self.record(copy=state)
        waited = 0.0
        while True:
            op = self.shop.query(OPERATION, {"id": state["operation"]})["productOperation"]
            if op is None:  # Shopify no longer knows it: look for the copy, else copy again at the next Save
                self.record(copy={"since": state["since"]})
                raise ShopifyUnavailable("Shopify lost track of copying the model product")
            if op["status"] == "COMPLETE":
                new = op.get("newProduct")
                if not new:
                    self.record(copy=None)
                    errors = "; ".join(e["message"] for e in op.get("userErrors") or []) or "no product came back"
                    raise ShopifyError(f"Shopify couldn't copy the model product: {errors}")
                self.record(product_id=new["id"], handle=new["handle"], copy=None, status="DRAFT")
                return
            if waited >= COPY_WAIT:
                raise ShopifyUnavailable("Shopify is still copying the model product")
            self.sleep(POLL)
            waited += max(POLL, 0.1)

    def duplicate(self, model: str, title: str) -> dict:
        """Ask for the copy. Shopify copies a product once at a time and refuses a second request meanwhile (dev store,
        19 Dec 2026), as when two products are saved together: wait for the other to finish."""
        waited = 0.0
        while True:
            try:
                return self.shop.mutate(DUPLICATE, {"id": model, "title": title})
            except ShopifyError as e:
                if "already in progress" not in str(e):
                    raise
                if waited >= COPY_WAIT:
                    raise ShopifyUnavailable("Shopify is busy copying the model product for another draft") from e
            self.sleep(POLL)
            waited += max(POLL, 0.1)

    def find_copy(self, title: str, since: str) -> dict | None:
        """The copy an earlier attempt made, if it did: a draft with the title, made since, its SKU still the model's
        (so never another product's draft of the same title)."""
        after = datetime.fromisoformat(since)
        for n in self.shop.query(RECENT)["products"]["nodes"]:
            made = datetime.fromisoformat(n["createdAt"].replace("Z", "+00:00"))
            skus = [v["sku"] for v in n["variants"]["nodes"]]
            if (n["title"], n["status"], skus) == (title, "DRAFT", [self.model["sku"]]) and made >= after:
                return n
        return None

    def set_text(self) -> None:
        """Description, tags and SEO: the text's paragraphs before the model's fixed blocks, the model's shop-wide tags
        and the text's, its SEO title and description."""
        text = self.sj["text"]
        got = self.shop.query(DRAFT_TEXT, {"id": self.draft})["product"]
        body = "".join(paragraph_html(x) for x in text.get("paragraphs", [])) + fixed_blocks(got["descriptionHtml"])
        # kept text can be older than the shop's list: a tag gone from it since would be made anew
        tags = {t for t in got["tags"] if t in SHOP_WIDE_TAGS} | set(_picks(text.get("tags"), self.lists["tags"]))
        seo = {"title": text.get("seo_title", ""), "description": text.get("seo_description", "")}
        self.shop.mutate(UPDATE, {"p": {"id": self.draft, "descriptionHtml": body, "tags": sorted(tags), "seo": seo}})

    def set_skus(self) -> None:
        """The product's SKU on every variant, with its stock tracked (owner, 19 Dec 2026)."""
        variants = self.shop.pages(VARIANTS, {"id": self.draft}, ["product", "variants"])
        item = {"sku": self.facts["sku"], "tracked": True}
        for i in range(0, len(variants), CHUNK):
            chunk = [{"id": v["id"], "inventoryItem": item} for v in variants[i : i + CHUNK]]
            self.shop.mutate(SKUS, {"id": self.draft, "v": chunk})

    def set_metafields(self) -> None:
        """Short description, subtitle, colour and theme from the text (removed when it has none, so the model's don't
        stay), the application method set to all four (owner), review metafields removed."""
        text, lists = self.sj["text"], self.lists
        present = {
            (m["namespace"], m["key"])
            for m in self.shop.query(DRAFT_METAFIELDS, {"id": self.draft})["product"]["metafields"]["nodes"]
        }
        put, drop = [], []

        def value(spec, v) -> None:
            if v:
                put.append({"ownerId": self.draft, "namespace": spec[0], "key": spec[1], "type": spec[2], "value": v})
            elif (spec[0], spec[1]) in present:
                drop.append({"ownerId": self.draft, "namespace": spec[0], "key": spec[1]})

        def refs(labels, entries) -> str:  # empty when the shop has none of them (any more): removed, not set to []
            ids = [entries[x] for x in labels or [] if x in entries]
            return json.dumps(ids) if ids else ""

        value(SHORT_DESCRIPTION, text.get("short_description", ""))
        value(SUBTITLE, text.get("subtitle", ""))
        value(COLOUR, refs(text.get("colours"), lists["colours"]))
        value(THEME, refs(text.get("themes"), lists["themes"]))
        value(METHOD, refs(METHODS, lists["methods"]))
        drop += [{"ownerId": self.draft, "namespace": ns, "key": key} for ns, key in present if ns in REVIEW_NAMESPACES]
        for i in range(0, len(put), 25):
            self.shop.mutate(METAFIELDS_SET, {"m": put[i : i + 25]})
        if drop:
            self.shop.mutate(METAFIELDS_DELETE, {"m": drop})

    def leave_manual_collections(self) -> None:
        """A copy keeps the model's manual collections (dev store, 19 Dec 2026): Bestsellers and the like are left.
        The automatic ones follow the tags and the type."""
        nodes = self.shop.query(DRAFT_COLLECTIONS, {"id": self.draft})["product"]["collections"]["nodes"]
        manual = [c["id"] for c in nodes if c["ruleSet"] is None]
        if manual:
            self.shop.mutate(UPDATE, {"p": {"id": self.draft, "collectionsToLeave": manual}})

    def set_stock(self) -> None:
        """999 a variant at the model's location (by ID; a variant not stocked there is stocked first). Always set,
        though the copy kept the model's on the dev store: Shopify doesn't say it does."""
        location = self.model["location"]
        variants = self.shop.pages(STOCK_LEVELS, {"id": self.draft, "loc": location}, ["product", "variants"])
        for v in variants:
            if v["inventoryItem"]["inventoryLevel"] is None:
                self.shop.mutate(ACTIVATE, {"item": v["inventoryItem"]["id"], "loc": location})
        items = [v["inventoryItem"]["id"] for v in variants]
        for i in range(0, len(items), CHUNK):
            chunk = items[i : i + CHUNK]
            # the same lines always get the same key, so a call sent again is done once (required from 2026-07)
            key = str(uuid.uuid5(uuid.NAMESPACE_URL, f"{self.draft}|{location}|{STOCK}|{','.join(chunk)}"))
            quantities = [
                {"inventoryItemId": item, "locationId": location, "quantity": STOCK, "changeFromQuantity": None}
                for item in chunk
            ]
            payload = {
                "name": "available",
                "reason": "correction",
                "quantities": quantities,
                "referenceDocumentUri": f"mockup-generator://products/{self.product_id}",
            }
            self.shop.mutate(SET_STOCK, {"input": payload, "key": key})

    def publish(self) -> None:
        """On the model's sales channels (a copy is on none, dev store, 19 Dec 2026). Hidden until set to Active."""
        pubs = self.model["publications"]
        if pubs:
            self.shop.mutate(PUBLISH, {"id": self.draft, "input": [{"publicationId": i} for i in pubs]})

    def attach_images(self) -> None:
        """Each saved image not yet on the draft: uploaded from the server and attached with its alt text (never
        productSet, which would remove the others), or the materials guide attached from the shop's Files."""
        media = dict(self.sj.get("media") or {})
        alts = (self.sj.get("text") or {}).get("alts", {})
        lost = self.sj.get("pending_media")
        if lost:  # an attach whose answer was lost: if exactly one image came since, it's that one
            new = [m for m in self.media_ids() if m not in lost["before"] and m not in media.values()]
            if len(new) == 1:
                media[lost["key"]] = new[0]
            self.record(media=media, pending_media=None)
        for key in self.keys:
            if key in media:
                continue
            if key == MATERIALS:
                if not self.materials_id:
                    raise ShopifyError("no materials guide is set: choose it in Settings › Shopify")
                self.shop.mutate(ATTACH_FILE, {"f": [{"id": self.materials_id, "referencesToAdd": [self.draft]}]})
                media[key] = self.materials_id
                self.record(media=media)
                continue
            path = self.files[key]
            if not path.is_file():
                raise ShopifyError(f"{path.name} isn't in the app any more")
            data = path.read_bytes()
            name = f"{self.facts['sku']}-{path.name}"
            mime = "image/webp" if path.suffix == ".webp" else "image/jpeg"
            target = self.shop.mutate(
                STAGE,
                {
                    "input": [
                        {
                            "resource": "IMAGE",
                            "filename": name,
                            "mimeType": mime,
                            "httpMethod": "POST",
                            "fileSize": str(len(data)),
                        }
                    ]
                },
            )
            target = target["stagedTargets"][0]
            self.shop.upload(target, name, data, mime)
            before = self.media_ids()
            self.record(pending_media={"key": key, "before": before})
            got = self.shop.mutate(
                ATTACH,
                {
                    "p": {"id": self.draft},
                    "m": [
                        {"originalSource": target["resourceUrl"], "alt": alts.get(key, ""), "mediaContentType": "IMAGE"}
                    ],
                },
            )
            new = [n["id"] for n in got["product"]["media"]["nodes"] if n["id"] not in before]
            if len(new) != 1:
                raise ShopifyError(f"Shopify added {len(new)} images for {path.name}, not one")
            media[key] = new[0]
            self.record(media=media, pending_media=None)

    def place_images(self) -> None:
        """The images added this time moved into place; the rest stay as they are (moved or removed by hand)."""
        media = self.sj.get("media") or {}
        placed = self.sj.get("placed") or []
        new = [k for k in media if k not in placed]
        if not new:
            return
        lead = self.sj.get("lead")
        if lead is None:
            rooms = sorted(k for k in media if k not in FIXED)
            lead = rooms[0] if rooms else None
            if lead:
                self.record(lead=lead)
        moves = placement(self.media_ids(), sequence(lead, media), media, new)
        if moves:
            got = self.shop.mutate(REORDER, {"id": self.draft, "moves": moves}, field="productReorderMedia")
            job, waited = got.get("job") or {}, 0.0
            while job.get("id") and not job.get("done") and waited < JOB_WAIT:
                self.sleep(POLL)
                waited += max(POLL, 0.1)
                job = {"id": job["id"], **(self.shop.query(JOB, {"id": job["id"]})["job"] or {"done": True})}
        self.record(placed=placed + new)
