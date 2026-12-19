"""Copy the two model products and the materials guide from the live shop to the dev store (SHOPIFY_PLAN.md, step 1).

uv run python -m scripts.shopify_dev_store            # ae2fac -> myfunkydesigns-dev, EV181 and EV164
uv run python -m scripts.shopify_dev_store --check    # reads only: what the dev store has

Reads only on the live shop; writes only to a development store (the target's plan is checked first). Credentials come
from secrets/shopify.env. Safe to run again: a model whose SKU is already on the dev store, the guide and the test
collection are left as they are.

Not copied: the colour, theme and other category metafields (`shopify.*`). They point at the shop's own entries
(metaobjects), and making entries in the dev store needs `write_metaobjects`, which the app doesn't have.
"""

import argparse
import sys

from api.shopify import Shopify, ShopifyError, local_credentials

LIVE = "ae2fac.myshopify.com"
DEV = "myfunkydesigns-dev.myshopify.com"
MODELS = ("EV181", "EV164")  # the latest mural and pattern (owner, 19 Dec 2026)
MATERIALS = "FunkyDesignsmaterials.jpg"  # the first of the shop's 23 identical copies, 5 Nov 2026
TEST_COLLECTION = "Bestsellers"  # a manual collection on the dev store, so the copy's manual collections can be checked
IMAGES = 2  # a model's first images, so a copy without images can be checked

PRODUCT = """query Model($q: String!) { products(first: 1, query: $q) { nodes {
  id title handle descriptionHtml productType vendor templateSuffix tags category { id } seo { title description }
  options { name values }
  metafields(first: 50) { nodes { namespace key type value } }
  media(first: 10) { nodes { alt ... on MediaImage { image { url } } } }
} } }"""
VARIANTS = """query Variants($id: ID!, $after: String) { product(id: $id) { variants(first: 100, after: $after) {
  nodes { position price compareAtPrice sku taxable inventoryPolicy selectedOptions { name value }
    inventoryItem { tracked requiresShipping } }
  pageInfo { hasNextPage endCursor } } } }"""
PRODUCT_SET = """mutation Copy($input: ProductSetInput!) { productSet(input: $input, synchronous: true) {
  product { id handle variantsCount { count } } userErrors { field message } } }"""


def model(live: Shopify, sku: str) -> dict:
    nodes = live.query(PRODUCT, {"q": f"sku:{sku}"})["products"]["nodes"]
    if not nodes:
        raise ShopifyError(f"no product with SKU {sku} on {live.store}")
    p = nodes[0]
    p["variants"] = live.pages(VARIANTS, {"id": p["id"]}, ["product", "variants"])
    return p


def dev_location(dev: Shopify) -> str:
    """The dev store's location, from any product's stock levels (the app has no read_locations)."""
    d = dev.query("""query { productVariants(first: 20) { nodes { inventoryItem {
      inventoryLevels(first: 1) { nodes { location { id } } } } } } }""")
    for v in d["productVariants"]["nodes"]:
        for level in v["inventoryItem"]["inventoryLevels"]["nodes"]:
            return level["location"]["id"]
    raise ShopifyError("the dev store has no stocked product to read its location from")


def copy_input(p: dict, location: str) -> dict:
    metafields = [
        {
            "namespace": m["namespace"],
            "key": m["key"],
            "value": m["value"],
            "type": "single_line_text_field" if m["type"] == "string" else m["type"],
        }
        for m in p["metafields"]["nodes"]
        if m["namespace"] not in ("shopify", "global") and "reference" not in m["type"]
    ]
    files = [
        {"originalSource": m["image"]["url"], "alt": m["alt"] or "", "contentType": "IMAGE"}
        for m in p["media"]["nodes"]
        if m.get("image")
    ][:IMAGES]
    variants = [
        {
            "optionValues": [{"optionName": o["name"], "name": o["value"]} for o in v["selectedOptions"]],
            "position": v["position"],
            "price": v["price"],
            "compareAtPrice": v["compareAtPrice"],
            "taxable": v["taxable"],
            "inventoryPolicy": v["inventoryPolicy"],
            "inventoryItem": {
                "sku": v["sku"],
                "tracked": v["inventoryItem"]["tracked"],
                "requiresShipping": v["inventoryItem"]["requiresShipping"],
            },
            "inventoryQuantities": [{"locationId": location, "name": "available", "quantity": 999}],
        }
        for v in p["variants"]
    ]
    return {
        "title": p["title"],
        "handle": p["handle"],
        "descriptionHtml": p["descriptionHtml"],
        "productType": p["productType"],
        "vendor": p["vendor"],
        "templateSuffix": p["templateSuffix"],
        "tags": p["tags"],
        "category": p["category"]["id"] if p["category"] else None,
        "seo": p["seo"],
        "status": "ACTIVE",
        "productOptions": [
            {"name": o["name"], "position": i + 1, "values": [{"name": v} for v in o["values"]]}
            for i, o in enumerate(p["options"])
        ],
        "variants": variants,
        "metafields": metafields,
        "files": files,
    }


def find(dev: Shopify, sku: str) -> dict | None:
    nodes = dev.query(
        """query F($q: String!) { products(first: 1, query: $q) { nodes { id title handle } } }""", {"q": f"sku:{sku}"}
    )["products"]["nodes"]
    return nodes[0] if nodes else None


def copy_models(live: Shopify, dev: Shopify) -> list[str]:
    location = dev_location(dev)
    publications = [
        n["id"]
        for n in dev.query("query { publications(first: 20) { nodes { id catalog { title } } } }")["publications"][
            "nodes"
        ]
        if "Point of Sale" not in ((n.get("catalog") or {}).get("title") or "")
    ]
    ids = []
    for sku in MODELS:
        have = find(dev, sku)
        if have:
            print(f"{sku}: already on the dev store, {have['title']} ({have['id']})")
            ids.append(have["id"])
            continue
        p = model(live, sku)
        got = dev.mutate(PRODUCT_SET, {"input": copy_input(p, location)})["product"]
        print(f"{sku}: copied as {got['id']} ({got['handle']}, {got['variantsCount']['count']} variants)")
        dev.mutate(
            """mutation P($id: ID!, $input: [PublicationInput!]!) { publishablePublish(id: $id, input: $input) {
          userErrors { field message } } }""",
            {"id": got["id"], "input": [{"publicationId": i} for i in publications]},
        )
        ids.append(got["id"])
    return ids


def copy_materials(live: Shopify, dev: Shopify) -> None:
    q = """query G($q: String!) { files(first: 5, query: $q, sortKey: CREATED_AT) { nodes { id alt
      ... on MediaImage { image { url width height } } } } }"""
    if dev.query(q, {"q": f"filename:{MATERIALS}"})["files"]["nodes"]:
        print(f"{MATERIALS}: already on the dev store")
        return
    src = live.query(q, {"q": f"filename:{MATERIALS}"})["files"]["nodes"]
    if not src:
        raise ShopifyError(f"{MATERIALS} isn't in the live shop's Files")
    f = src[0]
    made = dev.mutate(
        """mutation C($files: [FileCreateInput!]!) { fileCreate(files: $files) { files { id }
      userErrors { field message } } }""",
        {
            "files": [
                {
                    "originalSource": f["image"]["url"],
                    "filename": MATERIALS,
                    "alt": f["alt"] or "",
                    "contentType": "IMAGE",
                }
            ]
        },
    )
    print(f"{MATERIALS}: copied as {made['files'][0]['id']}")


def test_collection(dev: Shopify, ids: list[str]) -> None:
    got = dev.query(
        """query C($q: String!) { collections(first: 1, query: $q) { nodes { id ruleSet { rules {
      column } } } } }""",
        {"q": f"title:{TEST_COLLECTION}"},
    )["collections"]["nodes"]
    if got:
        cid = got[0]["id"]
    else:
        cid = dev.mutate(
            """mutation N($c: CollectionCreateInput!) { collectionCreate(collection: $c) { collection {
          id } userErrors { field message } } }""",
            {"c": {"title": TEST_COLLECTION}},
        )["collection"]["id"]
    dev.mutate(
        """mutation A($id: ID!, $ids: [ID!]!) { collectionAddProducts(id: $id, productIds: $ids) {
      userErrors { field message } } }""",
        {"id": cid, "ids": ids},
    )
    print(f"{TEST_COLLECTION} (manual): both models in it ({cid})")


def check(dev: Shopify) -> None:
    for sku in MODELS:
        print(sku, find(dev, sku))
    d = dev.query("""query { metaobjectDefinitions(first: 50) { nodes { type metaobjectsCount } }
      files(first: 5, query: "filename:FunkyDesignsmaterials*") { nodes { id } } }""")
    print("entries:", {n["type"]: n["metaobjectsCount"] for n in d["metaobjectDefinitions"]["nodes"]})
    print("materials guide:", d["files"]["nodes"])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="only read the dev store")
    args = ap.parse_args()
    cid, secret = local_credentials()
    live, dev = Shopify(LIVE, cid, secret), Shopify(DEV, cid, secret)
    plan = dev.query("query { shop { plan { partnerDevelopment } } }")["shop"]["plan"]
    if not plan["partnerDevelopment"] or dev.store == LIVE:
        print(f"{dev.store} isn't a development store: nothing is written", file=sys.stderr)
        return 2
    if args.check:
        check(dev)
        return 0
    ids = copy_models(live, dev)
    copy_materials(live, dev)
    test_collection(dev, ids)
    check(dev)
    return 0


if __name__ == "__main__":
    sys.exit(main())
