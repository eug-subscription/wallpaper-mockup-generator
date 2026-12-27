"""A fake Shopify store for the tests (SHOPIFY_PLAN.md, step 1): it answers the app's GraphQL operations by name, as
the dev store did on 19 Dec 2026, and keeps what was done in memory. Unknown operations fail the test.

`fail[name]` makes an operation go wrong, once per entry: "down" (HTTP 500, nothing done), "lost" (done, but the
answer never arrives) or "throttled" (Shopify's THROTTLED error, nothing done).
"""

import json
import re
from datetime import UTC, datetime, timedelta

import httpx

STORE = "fake-shop.myshopify.com"
LOCATION = "gid://shopify/Location/1"
PUBLICATIONS = ["gid://shopify/Publication/1", "gid://shopify/Publication/2"]
COLOURS = ["Blue", "Red", "Yellow", "Gold", "Geometric", "Multicolor"]
THEMES = ["Art", "Modern", "Floral", "Botanical"]
METHODS = ["Peel & stick", "Pre-pasted", "Other", "Vinyl", "Traditional", "Requires paste"]  # Other: the dev store's
MATERIALS = ["Canvas", "Paper", "Vinyl"]  # no Polyester, as on the live shop on 19 Dec 2026
TAGS = [
    "Abstract",
    "Art",
    "Bathroom",
    "Bedroom",
    "Bestseller",
    "Blue",
    "Botanical",
    "Floral",
    "Geometric",
    "Livingroom",
    "Modern",
    "Mural",
    "New",
    "Office",
    "Peel and Stick",
    "Pre-pasted",
    "Red",
    "Sale",
    "Wallpaper",
    "Yellow",
]
FIXED = '<div class="p1">👉 PEEL AND STICK WALLPAPER</div>\n<div class="p1">✔️ PVC free</div>\n'
MODEL_TEXT = "<p>This <strong>abstract wallpaper</strong> is the model's.</p><p>Its second paragraph.</p><p> </p>\n"
OPERATION = re.compile(r"^\s*(query|mutation)\s+(\w+)")


def gid(kind: str, n: int) -> str:
    return f"gid://shopify/{kind}/{n}"


class FakeShop:
    def __init__(self, page_size: int = 50, copy_polls: int = 1):
        self.n = 1000
        self.calls: list[tuple[str, dict]] = []
        self.fail: dict[str, list[str]] = {}
        self.page_size = page_size  # variants come in pages this long
        self.copy_polls = copy_polls  # polls before a copy is COMPLETE
        self.products: dict[str, dict] = {}
        self.collections = {
            gid("Collection", 1): {"manual": True, "title": "Bestsellers"},
            gid("Collection", 2): {"manual": False, "title": "Blue"},
        }
        self.files: dict[str, dict] = {}
        self.entries = {
            "shopify--color-pattern": {gid("Metaobject", 100 + i): x for i, x in enumerate(COLOURS)},
            "shopify--theme": {gid("Metaobject", 200 + i): x for i, x in enumerate(THEMES)},
            "shopify--wallpaper-application-method": {gid("Metaobject", 300 + i): x for i, x in enumerate(METHODS)},
            "shopify--material": {gid("Metaobject", 400 + i): x for i, x in enumerate(MATERIALS)},
            "shopify--sustainability": {gid("Metaobject", 500): "Responsibly sourced"},
        }
        self.tags = list(TAGS)
        self.levels: dict[str, dict[str, int]] = {}  # inventory item -> location -> available
        self.operations: dict[str, dict] = {}
        self.staged: dict[str, bytes | None] = {}  # resourceUrl -> the uploaded file
        self.upload_fields: list[dict] = []
        self.keys: dict[str, dict] = {}  # idempotency keys used
        self.refuse_shopify_delete = False
        self.busy = 0  # how many more copies are refused because another is running
        self.materials = self.add_file("FunkyDesignsmaterials.jpg", "The materials guide")
        self.mural = self.add_model("Bauhaus Mural Wallpaper", "Mural", "EV181", variants=68)
        self.pattern = self.add_model("Blue and Gold Floral Mosaic Wallpaper", "Pattern", "EV164", variants=64)

    # --- set-up --------------------------------------------------------------------------------------------------

    def next(self, kind: str) -> str:
        self.n += 1
        return gid(kind, self.n)

    def add_file(self, name: str, alt: str) -> str:
        fid = self.next("MediaImage")
        self.files[fid] = {"name": name, "alt": alt, "url": f"https://cdn.fake/files/{name}?v=1", "status": "READY"}
        return fid

    def add_model(self, title: str, kind: str, sku: str, variants: int) -> str:
        pid = self.next("Product")
        colour, theme, method, material, _ = (list(self.entries[t]) for t in self.entries)
        self.products[pid] = {
            "id": pid,
            "title": title,
            "handle": re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-") + f"-{sku.lower()}",
            "status": "ACTIVE",
            "productType": kind,
            "descriptionHtml": MODEL_TEXT + FIXED,
            "tags": ["Wallpaper", "New", "Peel and Stick", "Pre-pasted", "Blue", "Geometric", "Art"]
            + (["Mural"] if kind == "Mural" else []),
            "seo": {"title": f"{title} | SEO", "description": "The model's meta description."},
            "metafields": {
                ("custom", "product_short_description"): "The model's short description.",
                ("descriptors", "subtitle"): "The model's subtitle",
                ("shopify", "color-pattern"): json.dumps(colour[:2]),
                ("shopify", "theme"): json.dumps(theme[:1]),
                ("shopify", "wallpaper-application-method"): json.dumps(method[:2]),
                ("shopify", "material"): json.dumps(material[:1]),  # and no sustainability, as EV164 on 19 Dec 2026
                ("reviews", "rating"): "5.0",
                ("loox", "num_reviews"): "4",
            },
            "collections": [gid("Collection", 1), gid("Collection", 2)],
            "publications": list(PUBLICATIONS),
            "media": [],
            "variants": [],
            "createdAt": (datetime.now(UTC) - timedelta(days=2)).isoformat().replace("+00:00", "Z"),
        }
        for _ in range(variants):
            item = self.next("InventoryItem")
            self.levels[item] = {LOCATION: 999}
            self.products[pid]["variants"].append(
                {"id": self.next("ProductVariant"), "sku": sku, "item": item, "tracked": True}
            )
        return pid

    def drafts(self) -> list[dict]:
        return [p for p in self.products.values() if p["status"] == "DRAFT"]

    def done(self, name: str) -> list[dict]:
        return [v for n, v in self.calls if n == name]

    # --- transport -----------------------------------------------------------------------------------------------

    def client(self) -> httpx.Client:
        return httpx.Client(transport=httpx.MockTransport(self.handle))

    def handle(self, request: httpx.Request) -> httpx.Response:
        url = request.url
        if url.path == "/admin/oauth/access_token":
            assert request.headers["accept"] == "application/json"
            body = json.loads(request.content)
            if body["client_secret"] != "secret":
                return httpx.Response(400, json={"error": "invalid_request"})  # the dev store's answer, 19 Dec 2026
            scope = "write_products,write_files,write_inventory,read_metaobjects,write_publications"
            return httpx.Response(200, json={"access_token": "shpat_fake", "scope": scope, "expires_in": 86399})
        if url.host == "uploads.fake":
            text = request.read().decode("latin-1")
            fields = dict(re.findall(r'name="([^"]+)"\r\n\r\n([^\r]*)', text))
            self.upload_fields.append(fields)
            self.staged[f"https://uploads.fake/r/{fields['key']}"] = request.content
            return httpx.Response(201)
        assert url.path.endswith("/graphql.json") and request.headers["x-shopify-access-token"] == "shpat_fake"
        body = json.loads(request.content)
        name = OPERATION.match(body["query"]).group(2)
        variables = body.get("variables") or {}
        if name == "CopyModel" and self.busy:  # one copy of a product at a time (dev store, 19 Dec 2026)
            self.busy -= 1
            msg = "Another operation already in progress. Please wait until current one is finished."
            refused = {"newProduct": None, "productDuplicateOperation": None, "userErrors": [{"message": msg}]}
            return httpx.Response(200, json={"data": {"productDuplicate": refused}})
        how = (self.fail.get(name) or [None]).pop(0) if self.fail.get(name) else None
        if how == "down":
            return httpx.Response(500)
        if how == "throttled":
            return httpx.Response(200, json={"errors": [{"message": "Throttled", "extensions": {"code": "THROTTLED"}}]})
        self.calls.append((name, variables))
        handler = getattr(self, f"op_{name}", None)
        assert handler is not None, f"the fake shop has no {name}"
        if name == "CopyModel":
            assert "newStatus: DRAFT" in body["query"] and "includeImages: false" in body["query"]
        if name == "SetStock":
            assert "@idempotent(key: $key)" in body["query"]
        data = handler(**variables)
        if how == "lost":
            raise httpx.ReadTimeout("the answer was lost", request=request)
        return httpx.Response(200, json={"data": data})

    # --- reads ---------------------------------------------------------------------------------------------------

    def product(self, id: str) -> dict | None:
        return self.products.get(id)

    def op_ShopName(self):
        return {"shop": {"name": "Fake Designs"}}

    def op_DraftStatus(self, id):
        p = self.product(id)
        return {"product": p and {"id": p["id"], "status": p["status"]}}

    def _product_fields(self, p):
        return {
            "id": p["id"],
            "title": p["title"],
            "handle": p["handle"],
            "status": p["status"],
            "productType": p["productType"],
            "variantsCount": {"count": len(p["variants"])},
            "descriptionHtml": p["descriptionHtml"],
            "variants": {
                "nodes": [
                    {
                        "sku": v["sku"],
                        "inventoryItem": {
                            "inventoryLevels": {"nodes": [{"location": {"id": loc}} for loc in self.levels[v["item"]]]}
                        },
                    }
                    for v in p["variants"][:1]
                ]
            },
            "resourcePublicationsV2": {
                "nodes": [{"isPublished": True, "publication": {"id": x}} for x in p["publications"]]
            },
        }

    def op_ModelProduct(self, id):
        p = self.product(id)
        return {"product": p and self._product_fields(p)}

    op_ModelById = op_ModelProduct

    def op_ModelByHandle(self, h):
        p = next((p for p in self.products.values() if p["handle"] == h), None)
        return {"productByIdentifier": p and self._product_fields(p)}

    def op_ModelBySku(self, q):
        sku = q.removeprefix("sku:").removesuffix(" AND status:active")
        active = [p for p in self.products.values() if p["status"] == "ACTIVE"]
        found = [p for p in active if any(v["sku"] == sku for v in p["variants"])]
        return {"products": {"nodes": [self._product_fields(p) for p in found]}}

    def _file(self, fid):
        f = self.files[fid]
        return {
            "id": fid,
            "alt": f["alt"],
            "fileStatus": f["status"],
            "image": {"url": f["url"], "width": 1881, "height": 1881},
        }

    def op_GuideById(self, id):
        return {"node": self._file(id) if id in self.files else None}

    def op_GuideByName(self, q):
        name = q.removeprefix("filename:")
        return {"files": {"nodes": [self._file(f) for f, x in self.files.items() if x["name"].startswith(name)]}}

    def op_ShopTags(self, after=None):
        return {"productTags": {"nodes": self.tags, "pageInfo": {"hasNextPage": False, "endCursor": None}}}

    def op_ShopEntries(self, type, after=None):  # noqa: A002 - Shopify's name
        nodes = [{"id": i, "displayName": x} for i, x in self.entries.get(type, {}).items()]
        return {"metaobjects": {"nodes": nodes, "pageInfo": {"hasNextPage": False, "endCursor": None}}}

    def op_ShopTexts(self, after=None):
        page, info = self._page(list(self.products.values()), after)
        nodes = [{"title": p["title"], "seo": p["seo"]} for p in page]
        return {"products": {"nodes": nodes, "pageInfo": info}}

    def op_CopyOperation(self, id):
        op = self.operations.get(id)
        if op is None:
            return {"productOperation": None}
        op["polls"] += 1
        if op["polls"] < self.copy_polls:
            return {"productOperation": {"status": "ACTIVE", "newProduct": None, "userErrors": []}}
        new = self.products[op["product"]]
        return {
            "productOperation": {
                "status": "COMPLETE",
                "newProduct": {"id": new["id"], "handle": new["handle"]},
                "userErrors": [],
            }
        }

    def op_RecentProducts(self):
        found = sorted(self.products.values(), key=lambda p: p["createdAt"], reverse=True)
        keys = ("id", "handle", "title", "status", "createdAt")
        nodes = [
            {k: p[k] for k in keys} | {"variants": {"nodes": [{"sku": v["sku"]} for v in p["variants"][:1]]}}
            for p in found
        ]
        return {"products": {"nodes": nodes[:20]}}

    def op_DraftText(self, id):
        p = self.products[id]
        return {"product": {"descriptionHtml": p["descriptionHtml"], "tags": sorted(p["tags"])}}

    def op_DraftMetafields(self, id):
        p = self.products[id]
        return {"product": {"metafields": {"nodes": [{"namespace": n, "key": k} for n, k in p["metafields"]]}}}

    def op_DraftCollections(self, id):
        p = self.products[id]
        nodes = [
            {"id": c, "ruleSet": None if self.collections[c]["manual"] else {"appliedDisjunctively": False}}
            for c in p["collections"]
        ]
        return {"product": {"collections": {"nodes": nodes}}}

    def _page(self, items, after):
        start = int(after or 0)
        page = items[start : start + self.page_size]
        more = start + self.page_size < len(items)
        return page, {"hasNextPage": more, "endCursor": str(start + self.page_size) if more else None}

    def op_DraftVariants(self, id, after=None):
        page, info = self._page(self.products[id]["variants"], after)
        return {"product": {"variants": {"nodes": [{"id": v["id"]} for v in page], "pageInfo": info}}}

    def op_DraftStock(self, id, loc, after=None):
        page, info = self._page(self.products[id]["variants"], after)
        nodes = [
            {
                "inventoryItem": {
                    "id": v["item"],
                    "inventoryLevel": {"id": "level"} if loc in self.levels[v["item"]] else None,
                }
            }
            for v in page
        ]
        return {"product": {"variants": {"nodes": nodes, "pageInfo": info}}}

    def op_DraftMedia(self, id):
        return {"product": {"media": {"nodes": [{"id": m} for m in self.products[id]["media"]]}}}

    def op_ReorderJob(self, id):
        return {"job": {"done": True}}

    # --- writes --------------------------------------------------------------------------------------------------

    def op_CopyModel(self, id, title):
        model = self.products[id]
        pid = self.next("Product")
        variants = []
        for v in model["variants"]:
            item = self.next("InventoryItem")
            self.levels[item] = dict(self.levels[v["item"]])  # the copy keeps the stock (dev store, 19 Dec 2026)
            variants.append({"id": self.next("ProductVariant"), "sku": v["sku"], "item": item, "tracked": True})
        self.products[pid] = model | {
            "id": pid,
            "title": title,
            "handle": re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-"),
            "status": "DRAFT",
            "tags": list(model["tags"]),
            "metafields": dict(model["metafields"]),
            "collections": list(model["collections"]),  # manual ones too (dev store, 19 Dec 2026)
            # the model's channels: unpublished while a draft, live once Active (dev store, 19 Dec 2026)
            "publications": [],
            "pending_publications": list(model["publications"]),
            "media": [],
            "variants": variants,
            "createdAt": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        }
        op = self.next("ProductDuplicateOperation")
        self.operations[op] = {"product": pid, "polls": 0}
        return {
            "productDuplicate": {
                "newProduct": None,
                "productDuplicateOperation": {"id": op, "status": "CREATED"},
                "userErrors": [],
            }
        }

    def op_UpdateDraft(self, p):
        prod = self.products[p["id"]]
        if any(x["handle"] == p.get("handle") and x is not prod for x in self.products.values()):
            msg = f"Handle '{p['handle']}' already in use. Please provide a new handle."  # dev store, 19 Dec 2026
            return {"productUpdate": {"product": None, "userErrors": [{"field": ["handle"], "message": msg}]}}
        for k in ("descriptionHtml", "tags", "seo", "title", "handle"):
            if k in p:
                prod[k] = p[k]
        for c in p.get("collectionsToLeave") or []:
            prod["collections"].remove(c)
        return {"productUpdate": {"product": {"id": prod["id"], "handle": prod["handle"]}, "userErrors": []}}

    def op_SetSkus(self, id, v):
        by_id = {x["id"]: x for x in self.products[id]["variants"]}
        for change in v:
            by_id[change["id"]]["sku"] = change["inventoryItem"]["sku"]
            by_id[change["id"]] |= {k: v for k, v in change["inventoryItem"].items() if k == "tracked"}
        return {"productVariantsBulkUpdate": {"userErrors": []}}

    def op_SetMetafields(self, m):
        assert len(m) <= 25
        for x in m:
            self.products[x["ownerId"]]["metafields"][(x["namespace"], x["key"])] = x["value"]
        return {"metafieldsSet": {"metafields": [{"id": "m"} for _ in m], "userErrors": []}}

    def op_DeleteMetafields(self, m):
        if self.refuse_shopify_delete and any(x["namespace"] == "shopify" for x in m):
            msg = "Access to this namespace and key on Metafields for this resource type is not allowed."
            return {"metafieldsDelete": {"deletedMetafields": None, "userErrors": [{"field": None, "message": msg}]}}
        for x in m:
            self.products[x["ownerId"]]["metafields"].pop((x["namespace"], x["key"]), None)
        return {"metafieldsDelete": {"deletedMetafields": [{"key": x["key"]} for x in m], "userErrors": []}}

    def op_StockAt(self, item, loc):
        self.levels[item].setdefault(loc, 0)
        return {"inventoryActivate": {"inventoryLevel": {"id": "level"}, "userErrors": []}}

    def op_SetStock(self, input, key):  # noqa: A002 - Shopify's name
        if key in self.keys:
            assert self.keys[key] == input, "an idempotency key used again with other lines"
            return {"inventorySetQuantities": {"inventoryAdjustmentGroup": {"id": "same"}, "userErrors": []}}
        self.keys[key] = input
        for q in input["quantities"]:
            assert q["locationId"] in self.levels[q["inventoryItemId"]], "not stocked at that location"
            self.levels[q["inventoryItemId"]][q["locationId"]] = q["quantity"]
        return {"inventorySetQuantities": {"inventoryAdjustmentGroup": {"id": "g"}, "userErrors": []}}

    def op_PublishDraft(self, id, input):  # noqa: A002 - Shopify's name
        p = self.products[id]
        p["publications"] = sorted(set(p["publications"]) | {x["publicationId"] for x in input})
        return {"publishablePublish": {"userErrors": []}}

    def op_StageImage(self, input):
        n = self.next("Staged").rsplit("/", 1)[-1]
        self.staged[f"https://uploads.fake/r/{n}"] = None
        params = [
            {"name": "key", "value": n},
            {"name": "policy", "value": "signed"},
            {"name": "Content-Type", "value": input[0]["mimeType"]},
        ]
        target = {"url": "https://uploads.fake/", "resourceUrl": f"https://uploads.fake/r/{n}", "parameters": params}
        return {"stagedUploadsCreate": {"stagedTargets": [target], "userErrors": []}}

    def op_AttachImage(self, p, m):
        prod = self.products[p["id"]]
        for x in m:
            assert self.staged.get(x["originalSource"]), "attached before it was uploaded"
            fid = self.next("MediaImage")
            self.files[fid] = {
                "name": x["originalSource"],
                "alt": x["alt"],
                "url": x["originalSource"],
                "status": "READY",
            }
            prod["media"].append(fid)
        return {
            "productUpdate": {"product": {"media": {"nodes": [{"id": i} for i in prod["media"]]}}, "userErrors": []}
        }

    def op_AttachFile(self, f):
        for x in f:
            for pid in x["referencesToAdd"]:
                if x["id"] not in self.products[pid]["media"]:
                    self.products[pid]["media"].append(x["id"])
        return {"fileUpdate": {"files": [{"id": x["id"]} for x in f], "userErrors": []}}

    def op_PlaceImages(self, id, moves):
        media = self.products[id]["media"]
        for mv in moves:  # in order, each from where the last left things, as Shopify does
            media.remove(mv["id"])
            media.insert(int(mv["newPosition"]), mv["id"])
        return {"productReorderMedia": {"job": {"id": "gid://shopify/Job/1", "done": False}, "mediaUserErrors": []}}
