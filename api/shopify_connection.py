"""Settings › Shopify (SHOPIFY_PLAN.md, "Shopify connection"): the shop's custom app, the model product per kind and
the materials guide, and Check.

The client secret is stored encrypted with APP_ENCRYPTION_KEY, like the Drive token, and never sent back. A connection
is saved only once Check reaches the store with it and finds both model products and the guide, so a saved one works.
"""

import re
from typing import Any

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.models import ShopifyConnection, now
from api.settings import get_settings
from api.shopify import Shopify, ShopifyError, ShopifyUnavailable, store_domain
from api.shopify_draft import NO_FIXED_TEXT, admin_url, connection, lost_text, split_description
from api.workspaces import shown_as

KINDS = {"mural": "Mural", "pattern": "Pattern"}  # each kind's model, and the product type it should have
# what the app needs; a write scope includes its read scope, and Shopify's token lists only the write one
SCOPES = (
    "read_products",
    "write_products",
    "write_files",
    "read_inventory",
    "write_inventory",
    "read_metaobjects",
    "read_publications",
    "write_publications",
)

PRODUCT_FIELDS = """id title handle status productType variantsCount { count } descriptionHtml
  variants(first: 1) { nodes { sku inventoryItem { inventoryLevels(first: 1) { nodes { location { id } } } } } }
  resourcePublicationsV2(first: 50) { nodes { isPublished } }"""
BY_ID = f"query ModelById($id: ID!) {{ product(id: $id) {{ {PRODUCT_FIELDS} }} }}"
BY_HANDLE = f"""query ModelByHandle($h: String!) {{ productByIdentifier(identifier: {{handle: $h}}) {{ {PRODUCT_FIELDS}
  }} }}"""
BY_SKU = f"query ModelBySku($q: String!) {{ products(first: 5, query: $q) {{ nodes {{ {PRODUCT_FIELDS} }} }} }}"
FILE_FIELDS = "id alt fileStatus ... on MediaImage { image { url width height } }"
FILE_BY_ID = f"query GuideById($id: ID!) {{ node(id: $id) {{ ... on MediaImage {{ {FILE_FIELDS} }} }} }}"
FILES_BY_NAME = f"""query GuideByName($q: String!) {{ files(first: 50, query: $q, sortKey: CREATED_AT) {{
  nodes {{ {FILE_FIELDS} }} }} }}"""
SHOP = "query ShopName { shop { name } }"


class ShopifySettingsError(Exception):
    """A Settings › Shopify request that can't be done; the message is shown."""


def _fernet() -> Fernet:
    key = get_settings().app_encryption_key.get_secret_value()
    if not key:
        raise ShopifySettingsError("APP_ENCRYPTION_KEY is not set")
    return Fernet(key.encode())


def _secret(conn: ShopifyConnection) -> str:
    try:
        return _fernet().decrypt(conn.client_secret_enc.encode()).decode()
    except InvalidToken as e:
        raise ShopifyError(
            "the stored Shopify secret can't be read with this APP_ENCRYPTION_KEY: enter it again"
        ) from e
    except ShopifySettingsError as e:
        raise ShopifyError(str(e)) from e


def client_for(conn: ShopifyConnection) -> Shopify:
    """A client on the stored connection (its secret decrypted only here, never logged)."""
    return Shopify(conn.store, conn.client_id, _secret(conn))


def missing_scopes(granted: set[str]) -> list[str]:
    return [s for s in SCOPES if s not in granted and not (s.startswith("read_") and f"write_{s[5:]}" in granted)]


def _gid(kind: str, value: str) -> str | None:
    if value.startswith("gid://shopify/"):
        return value
    return f"gid://shopify/{kind}/{value}" if value.isdigit() else None


def find_product(shop: Shopify, ref: str) -> dict | None:
    """A product from what the admin pastes: its admin link, its link in the shop, its ID, its handle or its SKU (the
    Active product of that SKU: the app's own drafts may share it while they're being made)."""
    ref = ref.strip()
    m = re.search(r"/products/([^/?#]+)", ref)
    value = m.group(1) if m else ref
    if gid := _gid("Product", value):
        return shop.query(BY_ID, {"id": gid})["product"]
    if got := shop.query(BY_HANDLE, {"h": value.lower()})["productByIdentifier"]:
        return got
    nodes = shop.query(BY_SKU, {"q": f"sku:{value} AND status:active"})["products"]["nodes"]
    exact = [n for n in nodes if any(v["sku"] == value for v in n["variants"]["nodes"])]
    return exact[0] if len(exact) == 1 else None


def find_file(shop: Shopify, ref: str) -> dict | None:
    """An image in the shop's Files: its ID, its admin link, its address or its file name (the oldest of that name)."""
    ref = ref.strip()
    m = re.search(r"/files/(\d+)", ref) if "admin.shopify.com" in ref else None
    if gid := _gid("MediaImage", m.group(1) if m else ref):
        return shop.query(FILE_BY_ID, {"id": gid})["node"] or None
    name = ref.split("?")[0].rsplit("/", 1)[-1]
    if not name:
        return None
    nodes = shop.query(FILES_BY_NAME, {"q": f"filename:{name}"})["files"]["nodes"]
    named = [n for n in nodes if n.get("image") and n["image"]["url"].split("?")[0].rsplit("/", 1)[-1] == name]
    return (named or [n for n in nodes if n.get("image")] or [None])[0]


def _file_name(f: dict) -> str:
    return f["image"]["url"].split("?")[0].rsplit("/", 1)[-1]


def model_check(p: dict | None, kind: str, before: dict | None = None) -> dict:
    """What Check says about a model product: found, its kind, a stock location, and its description: the opening
    paragraphs, which each draft's own replace, and where the fixed text starts, which each draft keeps. Save compares
    the model with this before copying it (lost_text). `before` is what the last Check found."""
    if p is None:
        return {"ok": False, "error": "not found in the shop (paste its admin link)"}
    opening, first = split_description(p["descriptionHtml"] or "")
    location = [lv for v in p["variants"]["nodes"] for lv in v["inventoryItem"]["inventoryLevels"]["nodes"]]
    warnings = []
    if p["productType"] != KINDS[kind]:
        warnings.append(f"its product type is {p['productType'] or 'empty'}, not {KINDS[kind]}")
    if first and (why := lost_text(p["descriptionHtml"], before or {})):
        warnings.append(f"its description {why}, so check that nothing every draft needs is among those")
    errors = [] if location else ["it has no stock location"]
    if not first:
        errors.append(f"its description {NO_FIXED_TEXT}, so drafts would have none")
    error = "; ".join(errors) or None
    return {
        "ok": error is None,
        "error": error,
        "warnings": warnings,
        "id": p["id"],
        "title": p["title"],
        "handle": p["handle"],
        "status": p["status"],
        "sku": (p["variants"]["nodes"] or [{}])[0].get("sku"),
        "variants": p["variantsCount"]["count"],
        "channels": sum(n["isPublished"] for n in p["resourcePublicationsV2"]["nodes"]),
        "paragraphs": len(opening),
        "last_paragraph": opening[-1] if opening else "",
        "fixed_starts": first,
    }


def run_check(shop: Shopify, models: dict[str, str], materials: str, before: dict | None = None) -> dict:
    """Check a connection: the token and its access, the shop's name, both model products and the materials guide.
    `models` and `materials` are IDs or anything find_product and find_file take; `before` has the models as the last
    Check found them."""
    name = shop.query(SHOP)["shop"]["name"]
    out: dict[str, Any] = {"shop_name": name, "missing_scopes": missing_scopes(shop.scopes), "models": {}}
    for kind in KINDS:
        out["models"][kind] = model_check(
            find_product(shop, models.get(kind) or "") if models.get(kind) else None, kind, (before or {}).get(kind)
        )
    f = find_file(shop, materials) if materials else None
    out["materials"] = (
        {
            "ok": f.get("fileStatus") == "READY",
            "id": f["id"],
            "name": _file_name(f),
            "url": f["image"]["url"],
            "error": None if f.get("fileStatus") == "READY" else "it isn't ready in Shopify",
        }
        if f and f.get("image")
        else {"ok": False, "error": "not found in the shop's Files"}
    )
    out["ok"] = not out["missing_scopes"] and all(m["ok"] for m in out["models"].values()) and out["materials"]["ok"]
    return out


def _problems(check: dict) -> str:
    said = []
    if check["missing_scopes"]:
        said.append("the app lacks access: " + ", ".join(check["missing_scopes"]))
    for kind, m in check["models"].items():
        if not m["ok"]:
            said.append(f"the {kind} model product: {m['error']}")
    if not check["materials"]["ok"]:
        said.append(f"the materials guide: {check['materials']['error']}")
    return "; ".join(said)


def save(db: Session, body: dict, user: str, client: Any = None) -> ShopifyConnection:
    """Save the connection from Settings: checked first, and saved only when Check finds everything. The secret can be
    left empty to keep the stored one, when the store and client ID stay the same."""
    old = connection(db)
    try:
        store = store_domain(body.get("store") or "")
    except ShopifyError as e:
        raise ShopifySettingsError(str(e)) from e
    client_id = (body.get("client_id") or "").strip()
    secret = (body.get("client_secret") or "").strip()
    if not secret and old and old.store == store and old.client_id == client_id:
        secret = _secret(old)
    if not client_id or not secret:
        raise ShopifySettingsError("the app's client ID and secret are both needed")
    shop = Shopify(store, client_id, secret, client=client)
    try:
        check = run_check(shop, {k: body.get(f"{k}_model") or "" for k in KINDS}, body.get("materials") or "")
    except ShopifyUnavailable:
        raise  # Shopify down: try again later
    except ShopifyError as e:  # refused: the address, ID or secret is wrong
        raise ShopifySettingsError(f"Not saved: {e}") from e
    if not check["ok"]:
        raise ShopifySettingsError(f"Not saved: {_problems(check)}")
    for row in db.scalars(select(ShopifyConnection)):
        db.delete(row)  # one connection a workspace; nothing changes in Shopify
    db.flush()  # before the new one: the database holds a workspace to one
    keep = ("id", "title", "handle", "sku")
    conn = ShopifyConnection(
        store=store,
        client_id=client_id,
        client_secret_enc=_fernet().encrypt(secret.encode()).decode(),
        shop_name=check["shop_name"],
        models_json={k: {f: m[f] for f in keep} for k, m in check["models"].items()},
        materials_json={f: check["materials"][f] for f in ("id", "name", "url")},
        check_json=check,
        checked_at=now(),
        connected_by=user,
    )
    db.add(conn)
    db.flush()
    return conn


def recheck(db: Session) -> ShopifyConnection:
    """Check the stored connection again (Settings › Shopify › Check): the result is kept, whatever it says."""
    conn = connection(db)
    if conn is None:
        raise ShopifySettingsError("connect Shopify first")
    before = (conn.check_json or {}).get("models") or {}
    try:
        check = run_check(
            client_for(conn),
            {k: m.get("id", "") for k, m in conn.models_json.items()},
            conn.materials_json.get("id", ""),
            before,
        )
    except ShopifyError as e:
        check = {"ok": False, "error": str(e), "models": before}  # kept: Save compares the models with them
    conn.check_json, conn.checked_at = check, now()
    if check.get("shop_name"):
        conn.shop_name = check["shop_name"]
    return conn


def view(db: Session) -> dict:
    """Settings › Shopify: never the secret."""
    configured = bool(get_settings().app_encryption_key.get_secret_value())
    conn = connection(db)
    if conn is None:
        return {"configured": configured, "connected": False}
    models = {k: m | {"url": admin_url(conn.store, m["id"])} for k, m in conn.models_json.items()}
    return {
        "configured": configured,
        "connected": True,
        "store": conn.store,
        "shop_name": conn.shop_name,
        "client_id": conn.client_id,
        "models": models,
        "materials": conn.materials_json,
        "check": conn.check_json,
        "checked_at": conn.checked_at.isoformat() if conn.checked_at else None,
        "connected_by": shown_as(db, conn.connected_by),
        "connected_at": conn.connected_at.isoformat() if conn.connected_at else None,
    }
