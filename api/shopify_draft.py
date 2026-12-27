"""The Shopify step of Save (SHOPIFY_PLAN.md, "How it works"): a draft product in the shop, copied from the model
product for the design's kind and filled in, with the product's saved images in order.

It runs after Drive, never before, and a Shopify failure never undoes Drive. Each stage is recorded in the product's
`shopify_json` as soon as it's done, so Save again does only what's missing and never makes a second draft:

1. the text, written once by the chat model (api/shopify_text.py) and kept, so a draft deleted in Shopify is made again
   with the same text. It's written in the background once the rooms are picked (`write_text`), which reads the shop but
   changes nothing there; Save waits for it if it's still running, writes it itself if it never ran, and has it
   corrected if another product has taken its title since;
2. the copy: the model product duplicated without its images, as a draft, with the final title (which names its URL);
3. the model's values replaced: description (the text's paragraphs before the model's fixed blocks), tags, SEO and the
   URL handle;
   SKUs; metafields (short description, subtitle, colour, theme; application methods, materials and sustainability,
   the same on every product, as the shop has set them; the model's design values and any review metafields removed);
   out of any manual collection; the shop's stock a variant at the model's location; on the model's sales channels.
   What the shop hasn't set, its drafts don't claim (api/shopify_claims.py);
4. the images: rooms, the design on its own and the measuring guide uploaded from the server, the materials guide
   attached from the shop's Files, then moved into place (the first room, the design, the materials guide, the
   measuring guide, the other rooms). A room's alt text is one of the design's names and the room's own ending
   (api/alt_tails.py). A later Save adds its new images to the same draft, each after the image of the nearest earlier
   one still there, and leaves alone what's been moved or removed by hand.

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

from api import alt_tails, queue
from api.db import session
from api.models import Product, Render, ShopifyConnection, now
from api.shopify import Shopify, ShopifyError, ShopifyUnavailable
from api.shopify_claims import NEUTRAL_GUIDE_ALT, claims_of, own_names
from api.shopify_text import (
    DESIGN,
    KIND_TAGS,
    clean_text,
    every_draft_tags,
    handle,
    picks,
    repeated,
    room_alts,
    seo_description,
    spelled,
    spelled_html,
    still_wrong,
    taken_by,
)
from api.storage import export_dir
from engine.ai import AIError

log = logging.getLogger(__name__)

REVIEW_NAMESPACES = ("reviews", "loox")  # Shopify's own and Loox's: never on a new product
# metafields: (namespace, key, type); the category ones point at the shop's entries of a metaobject type
SHORT_DESCRIPTION = ("custom", "product_short_description", "multi_line_text_field")
SUBTITLE = ("descriptors", "subtitle", "single_line_text_field")
COLOUR = ("shopify", "color-pattern", "list.metaobject_reference")
THEME = ("shopify", "theme", "list.metaobject_reference")
METHOD = ("shopify", "wallpaper-application-method", "list.metaobject_reference")
MATERIAL = ("shopify", "material", "list.metaobject_reference")
SUSTAINABILITY = ("shopify", "sustainability", "list.metaobject_reference")
ENTRY_TYPES = {
    "colours": "shopify--color-pattern",
    "themes": "shopify--theme",
    "methods": "shopify--wallpaper-application-method",
    "materials": "shopify--material",
    "sustainability": "shopify--sustainability",
}
# The same on every product: what the shop claims (api/shopify_claims.py), by the names its own entries have. One it
# hasn't is left out, as the app can't make entries
ON_EVERY_PRODUCT = {"methods": METHOD, "materials": MATERIAL, "sustainability": SUSTAINABILITY}
# the images that aren't rooms, by their key in shopify_json's media (rooms are "01"…"10", by slot), with DESIGN
MATERIALS, GUIDE = "materials", "guide"
FIXED = (DESIGN, MATERIALS, GUIDE)
COPY_WAIT = 120.0  # seconds to wait for Shopify's copy of the model before Save says to try again
JOB_WAIT = 30.0
POLL = 2.0  # seconds between looks at the copy and the reordering
CHUNK = 100

# --- GraphQL documents (API 2026-10; checked on the dev store, 19 Dec 2026) ----------------------------------------

STATUS = "query DraftStatus($id: ID!) { product(id: $id) { id status } }"
MODEL = """query ModelProduct($id: ID!) { product(id: $id) { id title descriptionHtml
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
# every product's title and SEO texts, so a new one's are different: 556 products in 1 s on the live shop, 19 Dec 2026
TEXTS = """query ShopTexts($after: String) { products(first: 250, after: $after) { nodes { title
  seo { title description } } pageInfo { hasNextPage endCursor } } }"""
DRAFT_TEXT = "query DraftText($id: ID!) { product(id: $id) { descriptionHtml tags } }"
DRAFT_METAFIELDS = (
    "query DraftMetafields($id: ID!) { product(id: $id) { metafields(first: 100) { nodes { namespace key } } } }"
)
DRAFT_COLLECTIONS = """query DraftCollections($id: ID!) { product(id: $id) { collections(first: 100) {
  nodes { id ruleSet { appliedDisjunctively } } } } }"""
UPDATE = """mutation UpdateDraft($p: ProductUpdateInput!) { productUpdate(product: $p) {
  product { id handle } userErrors { field message } } }"""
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
    """The workspace's own: never another's."""
    return db.scalar(select(ShopifyConnection))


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


def _in_reach(p: Product, conn: ShopifyConnection | None) -> bool:
    """Whether the app can work on the product's draft at all: never for a product that gets no draft, one in another
    store, one left alone (not a draft any more), or one whose images are gone from the app (cleared)."""
    sj = p.shopify_json or {}
    here = bool(sj.get("store")) and conn is not None and conn.store == sj["store"]
    return here and not sj.get("left_alone") and p.cleared_at is None


def unfinished(p: Product, renders: list[Render], conn: ShopifyConnection | None) -> bool:
    """The product's draft isn't finished, or images saved since aren't in place on it (`placed`: an image is added
    first, then moved, and either can fail). An image added to the draft once is done, even if removed by hand since
    (owner, 19 Dec 2026)."""
    sj = p.shopify_json or {}
    if not _in_reach(p, conn):
        return False
    keys = saved_keys(p, renders)
    if not keys:
        return False
    return not sj.get("done") or any(k not in (sj.get("placed") or []) for k in keys)


def gone(p: Product, conn: ShopifyConnection | None) -> bool:
    """The finished draft was deleted in Shopify, as `look` found: Save makes it again (owner, 27 Dec 2026)."""
    return bool((p.shopify_json or {}).get("gone")) and _in_reach(p, conn)


def pending(p: Product, renders: list[Render], conn: ShopifyConnection | None) -> bool:
    """Shopify work Save can still do, with or without images to save: a draft to finish, or to make again."""
    return unfinished(p, renders, conn) or gone(p, conn)


def look(db, product_id: int, client_for: Callable[[ShopifyConnection], Shopify]) -> bool:
    """Whether a finished draft is still in the shop, and still a draft: asked as its page opens, as the app can't know
    otherwise that it was deleted there. Only reads Shopify. Returns whether that changed; with Shopify not answering,
    nothing does. An unfinished draft isn't looked for: Save, which it needs anyway, finds out by itself."""
    p, conn = db.get(Product, product_id), connection(db)
    if p is None:
        raise LookupError("product not found")
    sj = p.shopify_json or {}
    if not _in_reach(p, conn) or not sj.get("done") or not sj.get("product_id") or p.status == "saving":
        return False
    shop = client_for(conn)
    db.commit()  # nothing held in the database while Shopify answers
    try:
        got = shop.query(STATUS, {"id": sj["product_id"]})["product"]
    except ShopifyError as e:
        log.info("product %s: its Shopify draft couldn't be looked for: %s", product_id, e)
        return False
    p = db.get(Product, product_id, with_for_update=True, populate_existing=True)
    now_sj = p.shopify_json or {}
    if p.status == "saving" or now_sj.get("product_id") != sj["product_id"]:
        return False  # a Save started meanwhile: it looks for itself
    seen = {k: v for k, v in now_sj.items() if k != "gone"}
    seen |= {"gone": True} if got is None else {"status": got["status"]}
    if seen == now_sj:
        return False
    p.shopify_json = seen
    return True


def view(p: Product, renders: list[Render], conn: ShopifyConnection | None) -> dict | None:
    """The product page's Shopify line: the draft's link in the admin (kept after the 30-day clean-up), its last error,
    whether Save has Shopify work left, whether the draft was deleted in Shopify, and which checks its text still
    fails, to put right there before it's published (nothing once it isn't a draft any more)."""
    sj = p.shopify_json or {}
    if not sj.get("store"):
        return None
    pid, deleted = sj.get("product_id"), gone(p, conn)
    draft = pid and not deleted and sj.get("status") == "DRAFT" and not sj.get("left_alone")
    return {
        "url": admin_url(sj["store"], pid) if pid and not sj.get("gone") else None,
        "status": sj.get("status"),
        "error": sj.get("error"),
        "pending": pending(p, renders, conn),
        "left_alone": bool(sj.get("left_alone")),
        "gone": deleted,
        "text_problems": still_wrong((sj.get("text") or {}).get("unfixed")) if draft else [],
    }


def gets_draft(p: Product, conn: ShopifyConnection | None) -> bool:
    """Whether Save makes a draft of the product, or adds to its own: not one saved to Drive before Shopify was
    connected, one whose draft is in another store, or one left alone (not a draft any more)."""
    sj = p.shopify_json or {}
    if conn is None or sj.get("left_alone"):
        return False
    return sj["store"] == conn.store if sj.get("store") else not (p.drive_json or {}).get("folder_id")


def facts_of(db, p: Product) -> dict:
    """What the text is written from: only what the app knows (SHOPIFY_PLAN.md, "How it works" 1). With what its shop
    says on every draft, and its shop's names, which the text never says."""
    facts = {"number": p.number, "sku": p.sku, "name": p.name, "kind": p.kind, "design": p.design_json or {}}
    return facts | {"claims": claims_of(db), "names": own_names(db)}


def shop_lists(shop: Shopify) -> dict:
    """The shop's tags and its entries for the category fields (ENTRY_TYPES; labels -> IDs)."""
    tags = shop.pages(TAGS, {}, ["productTags"])
    entries = {
        name: {n["displayName"]: n["id"] for n in shop.pages(ENTRIES, {"type": t}, ["metaobjects"])}
        for name, t in ENTRY_TYPES.items()
    }
    return {"tags": tags, **entries}


def texts_taken(ws: int, shop: Shopify, product_id: int) -> dict[str, set[str]]:
    """The titles, SEO titles and meta descriptions this product's must differ from: the shop's products', and those
    written for the workspace's other products that have no draft in the shop yet (two designs uploaded close
    together)."""
    with session(ws) as db:
        rows = db.execute(
            select(Product.shopify_json).where(Product.id != product_id, Product.cleared_at.is_(None))
        ).scalars()
        texts = [sj["text"] for sj in rows if sj and sj.get("text") and not sj.get("product_id")]
        claims = claims_of(db)
    unsaved = [
        {"title": t["title"], "seo": {"title": t.get("seo_title"), "description": seo_description(t, claims)}}
        for t in texts
    ]
    return taken_by(shop.pages(TEXTS, {}, ["products"]) + unsaved)


# --- the description -----------------------------------------------------------------------------------------------


def paragraph_html(text: str) -> str:
    """A paragraph of the text as HTML: escaped, with **keywords** in bold, as the shop's descriptions have them."""
    body = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", html.escape(text, quote=False))
    return f"<p>{body}</p>"


LEADING_PARAGRAPHS = re.compile(r"^(\s*<p\b[^>]*>.*?</p>)*\s*", re.S | re.I)


def fixed_blocks(description: str) -> str:
    """The model's fixed blocks (materials, sizes, delivery, package contents): everything after its leading
    paragraphs about the design, which start every model description (EV181, EV164: `<p>`s, then `<div>`s)."""
    return description[LEADING_PARAGRAPHS.match(description).end() :]


def split_description(description: str) -> tuple[list[str], str]:
    """The model's opening paragraphs, which each draft's own replace, and its fixed blocks' first line."""

    def line(fragment: str) -> str:
        return html.unescape(re.sub(r"<[^>]+>|&nbsp;", "", fragment).strip())[:120]

    head = LEADING_PARAGRAPHS.match(description).group(0)
    opening = [s for s in map(line, re.findall(r"<p\b[^>]*>(.*?)</p>", head, re.S | re.I)) if s]
    return opening, next((s for s in map(line, fixed_blocks(description).split("\n")) if s), "")


NO_FIXED_TEXT = "has no fixed text (materials, sizes, delivery) after its opening paragraphs"


def lost_text(description: str, read: dict) -> str | None:
    """What's wrong with a model's description when its drafts would lose text that belongs on every one: its fixed
    blocks turned into ordinary paragraphs, all of them or only the first. The app replaces the opening paragraphs, so
    those would silently go. `read` is what Check last found (model_check); a change that loses nothing is fine."""
    opening, first = split_description(description)
    if not first:
        return NO_FIXED_TEXT
    before = read.get("fixed_starts")
    if not before or first == before or not opening:
        return None
    if before in opening or len(opening) > (read.get("paragraphs") or 0):
        return (
            "has changed since the last Check: its fixed text now starts further down, and the app replaces every "
            f"ordinary paragraph before it (the last is “{opening[-1]}”)"
        )
    return None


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


# --- the text, before Save ---------------------------------------------------------------------------------------


def write_text(ws: int, product_id: int, client_for: Callable[[ShopifyConnection], Shopify], writer) -> str:
    """Write the product's text in the background and keep it in the app only (non-negotiable 3: the shop is read, for
    its lists and titles, and nothing is written there). `store` stays unset: Save sets it."""
    with session(ws) as db:
        p, conn = db.get(Product, product_id), connection(db)
        facts = facts_of(db, p)
    shop = client_for(conn)
    lists = shop_lists(shop)
    taken = texts_taken(ws, shop, product_id)
    text = clean_text(writer.text(facts, lists, taken), lists, facts, taken)
    with session(ws) as db:
        p = db.get(Product, product_id, with_for_update=True)
        if (p.shopify_json or {}).get("text"):
            return "written already"
        p.shopify_json = {**(p.shopify_json or {}), "text": text}
    return "written"


# --- the step --------------------------------------------------------------------------------------------------------


def run(
    ws: int,
    product_id: int,
    data_dir: Path,
    client_for: Callable[[ShopifyConnection], Shopify],
    writer,
    sleep: Callable[[float], None] = time.sleep,
) -> str | None:
    """Save's Shopify step, after Drive; `writer` (shopify_text.CopyWriter) writes the text. Returns a message for the
    product page when the draft couldn't be finished or was left alone, else None. Records what it did as it goes, so it
    never raises for Shopify's sake."""
    with session(ws) as db:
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
        read = ((conn.check_json or {}).get("models") or {}).get(p.kind) or {}
        step = Step(
            ws,
            product_id,
            sj,
            facts_of(db, p),
            keys,
            files,
            (conn.models_json.get(p.kind) or {}) | {"read": read},
            (conn.materials_json or {}).get("id"),
            writer,
            lambda slots: alt_tails.tails(ws, product_id, data_dir, writer.provider, slots),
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

    def __init__(self, ws, product_id, sj, facts, keys, files, model, materials_id, writer, tails, sleep):
        self.ws, self.product_id, self.sj, self.facts = ws, product_id, sj, facts
        self.claims = facts["claims"]
        self.keys, self.files = keys, files
        self.model_ref, self.materials_id, self.writer, self.sleep = model, materials_id, writer, sleep
        self.tails = tails  # the room photos' alt-text endings, by slot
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
        with session(self.ws) as db:
            p = db.get(Product, self.product_id, with_for_update=True)
            if "text" not in self.sj and (text := (p.shopify_json or {}).get("text")):
                self.sj["text"] = text  # the background wrote it after this run read the rest
            p.shopify_json = dict(self.sj)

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
                "description": got["descriptionHtml"] or "",
                "publications": [
                    n["publication"]["id"] for n in got["resourcePublicationsV2"]["nodes"] if n["isPublished"]
                ],
            }
        return self._model

    @property
    def lists(self) -> dict:
        """The shop's lists (shop_lists), read at each Save."""
        if self._lists is None:
            self._lists = shop_lists(self.shop)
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
                    "gone",
                ):
                    self.sj.pop(k, None)
                self.record(remade_at=now().isoformat())
            elif got["status"] != "DRAFT":
                self.record(status=got["status"], left_alone=True, error=None, gone=None)
                return _left_alone_note(self.sj, self.keys)
        self.write_text()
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
        self.write_new_alts()
        self.attach_images()
        self.place_images()
        self.record(done=True, status="DRAFT", error=None, done_at=now().isoformat(), gone=None)
        return None

    def write_text(self) -> None:
        """The text, if the background hasn't written it (its job is waited for, or taken over). One it has is checked
        again before the draft is made: if another product has its title or SEO texts by now, the model is told and
        asked once more. Never after that: a draft made again keeps the text it had."""
        if not self.sj.get("text"):
            queue.settle_text(self.product_id, self.sleep)
            with session(self.ws) as db:
                if text := (db.get(Product, self.product_id).shopify_json or {}).get("text"):
                    self.sj["text"] = text
        text = self.sj.get("text")
        if text and any(self.sj.get(k) for k in ("product_id", "copy", "remade_at")):
            return
        taken = texts_taken(self.ws, self.shop, self.product_id)
        clash = repeated(text, taken, self.claims) if text else []
        if not text or clash:
            raw = self.writer.text(self.facts, self.lists, taken, instead_of=clash)
            self.record(text=clean_text(raw, self.lists, self.facts, taken))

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
            if why := lost_text(self.model["description"], self.model_ref.get("read") or {}):
                raise ShopifyError(
                    f"the {self.facts['kind']} model product's description {why}. Put it back in Shopify, or, if it's "
                    "right as it is, press Check in Settings › Shopify"
                )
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
        """Description, tags, SEO and URL handle: the text's paragraphs before the model's fixed blocks; the text's
        tags, the shop's own for every draft and the model's that say what it is; its SEO title and description, with
        the shop's ending; and the handle from the title."""
        text = self.sj["text"]
        got = self.shop.query(DRAFT_TEXT, {"id": self.draft})["product"]
        body = "".join(paragraph_html(x) for x in text.get("paragraphs", [])) + fixed_blocks(got["descriptionHtml"])
        if self.claims.spelling:  # the fixed blocks too: everything sent in the shop's spelling (owner, 19 Dec 2026)
            body = spelled_html(body, self.claims.spelling)
        # kept text can be older than the shop's list: a tag gone from it since would be made anew
        own = picks([*(text.get("tags") or []), *every_draft_tags(self.facts)], self.lists["tags"])
        tags = {t for t in got["tags"] if t in KIND_TAGS} | set(own)
        seo = {"title": text.get("seo_title", ""), "description": seo_description(text, self.claims)}
        change = {"id": self.draft, "descriptionHtml": body, "tags": sorted(tags), "seo": seo}
        try:
            own = change | {"handle": handle(text["title"])}
            done = self.shop.mutate(UPDATE, {"p": own})
        except ShopifyError as e:
            if "already in use" not in str(e):
                raise
            # another product has it: Shopify refuses it and changes nothing (dev store, 19 Dec 2026), so the copy keeps
            # the one Shopify made from its title
            log.warning("product %s: the handle %s is taken", self.product_id, own["handle"])
            done = self.shop.mutate(UPDATE, {"p": change})
        self.record(handle=done["product"]["handle"])

    def set_skus(self) -> None:
        """The product's SKU on every variant, with its stock tracked when the shop sets one (owner, 19 Dec 2026)."""
        variants = self.shop.pages(VARIANTS, {"id": self.draft}, ["product", "variants"])
        item = {"sku": self.facts["sku"]} | ({} if self.claims.stock is None else {"tracked": True})
        for i in range(0, len(variants), CHUNK):
            chunk = [{"id": v["id"], "inventoryItem": item} for v in variants[i : i + CHUNK]]
            self.shop.mutate(SKUS, {"id": self.draft, "v": chunk})

    def set_metafields(self) -> None:
        """Short description, subtitle, colour and theme from the text (removed when it has none, so the model's don't
        stay), the application methods, materials and sustainability the shop has on every product, none where it has
        set none, and review metafields removed."""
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
        for name, spec in ON_EVERY_PRODUCT.items():
            labels = getattr(self.claims, name)
            ids = refs(labels, lists[name])
            if ids or not labels:  # with none of those set in the shop, the copy keeps the model's
                value(spec, ids)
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
        """The shop's stock a variant at the model's location (by ID; a variant not stocked there is stocked first).
        Always set when the shop has one, though the copy kept the model's on the dev store: Shopify doesn't say it
        does. Without one, the draft keeps the model's."""
        stock = self.claims.stock
        if stock is None:
            return
        location = self.model["location"]
        variants = self.shop.pages(STOCK_LEVELS, {"id": self.draft, "loc": location}, ["product", "variants"])
        for v in variants:
            if v["inventoryItem"]["inventoryLevel"] is None:
                self.shop.mutate(ACTIVATE, {"item": v["inventoryItem"]["id"], "loc": location})
        items = [v["inventoryItem"]["id"] for v in variants]
        for i in range(0, len(items), CHUNK):
            chunk = items[i : i + CHUNK]
            # the same lines always get the same key, so a call sent again is done once (required from 2026-07)
            key = str(uuid.uuid5(uuid.NAMESPACE_URL, f"{self.draft}|{location}|{stock}|{','.join(chunk)}"))
            quantities = [
                {"inventoryItemId": item, "locationId": location, "quantity": stock, "changeFromQuantity": None}
                for item in chunk
            ]
            payload = {
                "name": "available",
                "reason": "correction",
                "quantities": quantities,
                "referenceDocumentUri": f"mockup-generator://products/{self.facts['number']}",
            }
            self.shop.mutate(SET_STOCK, {"input": payload, "key": key})

    def publish(self) -> None:
        """On the model's sales channels. A copy keeps them (dev store, 19 Dec 2026), so this is a safeguard. Hidden
        until set to Active."""
        pubs = self.model["publications"]
        if pubs:
            self.shop.mutate(PUBLISH, {"id": self.draft, "input": [{"publicationId": i} for i in pubs]})

    def write_new_alts(self) -> None:
        """Alt texts for the rooms that have none yet; the text itself stays as it was (owner). Joined from the
        design's names and the rooms' endings; a text from before there were names gets them from a small call."""
        text, media = self.sj["text"], self.sj.get("media") or {}
        alts = text.get("alts") or {}
        new = [k for k in self.keys if k not in FIXED and k not in media and k not in alts]
        if not new:
            return
        tails = {slot_key(slot): tail for slot, tail in self.tails([int(k) for k in new]).items()}
        names = text.get("alt_names")
        tails = {k: spelled(tail, self.claims.spelling) for k, tail in tails.items()}  # a room's is written in US
        made = room_alts(names, tails, alts) if names else self.writer.alts(self.facts, text, tails)
        self.record(text=text | {"alts": alts | made})

    def attach_images(self) -> None:
        """Each saved image not yet on the draft: uploaded from the server and attached with its alt text (never
        productSet, which would remove the others), or the materials guide attached from the shop's Files."""
        media = dict(self.sj.get("media") or {})
        alts = (self.sj["text"].get("alts") or {}) | {GUIDE: self.claims.guide_alt or NEUTRAL_GUIDE_ALT}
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
