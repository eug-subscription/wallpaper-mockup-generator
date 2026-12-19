"""Shopify drafts on Save (SHOPIFY_PLAN.md, step 1): the client, the rules for the text and the images' order,
Settings › Shopify, and Save end to end against a fake shop (tests/fake_shopify.py) with the products' stand-in for
Drive. Nothing here reaches a real store."""

import json
import logging
from types import SimpleNamespace

import httpx
import pytest
from cryptography.fernet import Fernet

from api import db as dbmod
from api import products, shopify_connection, shopify_draft
from api import shopify as shopify_mod
from api.models import Product, ShopifyConnection
from api.shopify import Shopify, ShopifyError, ShopifyUnavailable, ShopifyUnknown, store_domain
from api.shopify_draft import DESIGN, GUIDE, MATERIALS, clean_text, fixed_blocks, placement, sequence
from tests.fake_shopify import FIXED, LOCATION, PUBLICATIONS, STORE, FakeShop
from tests.test_library import env  # noqa: F401 - a fixture
from tests.test_products import FakeDrive, app_env, connect_drive, new_product  # noqa: F401 - app_env is a fixture
from worker import jobs

SHOP_WIDE = ["Mural", "New", "Peel and Stick", "Pre-pasted", "Wallpaper"]


# --- the client ------------------------------------------------------------------------------------------------------


def client_on(handler, **kw) -> Shopify:
    return Shopify(
        "shop", "cid", "secret", client=httpx.Client(transport=httpx.MockTransport(handler)), sleep=lambda s: None, **kw
    )


def test_store_address():
    for value in (
        "ae2fac",
        "AE2FAC.myshopify.com",
        "https://ae2fac.myshopify.com/admin",
        "https://admin.shopify.com/store/ae2fac/products/1",
    ):
        assert store_domain(value) == "ae2fac.myshopify.com"
    with pytest.raises(ShopifyError, match="myshopify.com"):
        store_domain("myfunkydesigns.com")  # the shop's own domain: the token needs the myshopify.com one


def test_token_and_its_refusals(caplog):
    caplog.set_level(logging.INFO)
    seen = []

    def handler(request):
        if request.url.path.endswith("access_token"):
            seen.append(request)
            if len(seen) == 1:
                return httpx.Response(400, json={"error": "shop_not_permitted"})
            return httpx.Response(200, json={"access_token": "shpat_x", "scope": "write_products", "expires_in": 86399})
        return httpx.Response(200, json={"data": {"shop": {"name": "S"}}})

    shop = client_on(handler)
    with pytest.raises(ShopifyError, match="same Shopify organisation"):
        shop.query("query ShopName { shop { name } }")
    assert shop.query("query ShopName { shop { name } }") == {"shop": {"name": "S"}}
    assert shop.scopes == {"write_products"}
    # without Accept: application/json Shopify answers its errors as an HTML page
    assert seen[0].headers["accept"] == "application/json"
    assert "secret" not in caplog.text and "shpat_x" not in caplog.text and "ShopName" in caplog.text


def test_reads_retry_and_writes_dont():
    calls = []

    def handler(request):
        if request.url.path.endswith("access_token"):
            return httpx.Response(200, json={"access_token": f"t{len(calls)}", "scope": "", "expires_in": 86399})
        calls.append(request.headers["x-shopify-access-token"])
        n = len(calls)
        if n == 1:
            return httpx.Response(401)  # a token that ran out early: asked for again, then sent again
        if n == 2:
            return httpx.Response(200, json={"errors": [{"message": "x", "extensions": {"code": "THROTTLED"}}]})
        if n == 3:
            return httpx.Response(503)
        if n == 4:
            return httpx.Response(200, json={"data": {"ok": 1}})
        return httpx.Response(502)

    shop = client_on(handler)
    assert shop.query("query Q { ok }") == {"ok": 1} and calls[0] != calls[1]
    with pytest.raises(ShopifyUnknown):  # may or may not have been done: never sent twice
        shop.mutate("mutation M { m { userErrors { message } } }")
    assert len(calls) == 5


def test_a_mutation_refused():
    def handler(request):
        if request.url.path.endswith("access_token"):
            return httpx.Response(200, json={"access_token": "t", "scope": "", "expires_in": 86399})
        payload = {"job": None, "mediaUserErrors": [{"field": ["moves"], "message": "Media does not exist"}]}
        return httpx.Response(200, json={"data": {"productReorderMedia": payload}})

    with pytest.raises(ShopifyError, match="Media does not exist"):
        client_on(handler).mutate("mutation PlaceImages { x }", field="productReorderMedia")


def test_a_shop_that_doesnt_answer():
    def handler(request):
        raise httpx.ConnectError("no route", request=request)

    with pytest.raises(ShopifyUnavailable):
        client_on(handler).query("query Q { ok }")


# --- the rules -------------------------------------------------------------------------------------------------------


def test_the_images_order():
    media = {k: f"m{k}" for k in ("01", "03", "05", DESIGN, MATERIALS, GUIDE)}
    order = sequence("01", media)
    assert order == ["01", DESIGN, MATERIALS, GUIDE, "03", "05"]  # the first room, the design, the guides, the rest
    added = ["m01", "m03", "m05", f"m{DESIGN}", f"m{MATERIALS}", f"m{GUIDE}"]  # as attached, by slot
    moves = placement(added, order, media, list(media))
    out = list(added)
    for mv in moves:
        out.remove(mv["id"])
        out.insert(int(mv["newPosition"]), mv["id"])
    assert out == [media[k] for k in order]
    assert sequence(None, media) == [DESIGN, MATERIALS, GUIDE, "01", "03", "05"]
    assert sequence("02", {"01": 1, "02": 2}) == ["01", "02", DESIGN, MATERIALS, GUIDE]  # a room before the first

    # a later Save: 03 removed by hand, 05 moved first by hand; 02 and 04 come after the nearest one still there
    media |= {"02": "m02", "04": "m04"}
    now = ["m05", "m01", f"m{DESIGN}", f"m{MATERIALS}", f"m{GUIDE}", "m02", "m04"]
    moves = placement(now, sequence("01", media), media, ["02", "04"])
    for mv in moves:
        now.remove(mv["id"])
        now.insert(int(mv["newPosition"]), mv["id"])
    assert now == ["m05", "m01", f"m{DESIGN}", f"m{MATERIALS}", f"m{GUIDE}", "m02", "m04"]
    # with nothing before it, an image goes first; with no measuring guide, the rest move up
    assert placement(["m09", "m00"], sequence("09", {"09": 1, "00": 2}), {"09": "m09", "00": "m00"}, ["00"]) == [
        {"id": "m00", "newPosition": "0"}
    ]
    assert sequence("01", {"01": 1, DESIGN: 2, MATERIALS: 3, "02": 4})[:4] == ["01", DESIGN, MATERIALS, GUIDE]


def test_the_description_and_text():
    model = (
        '<p>This <strong>abstract</strong> one.</p><p>Second.</p><p> </p>\n<div class="p1">👉 PEEL</div>\n<h3>X</h3>'
    )
    assert fixed_blocks(model) == '<div class="p1">👉 PEEL</div>\n<h3>X</h3>'
    assert shopify_draft.split_description(model) == (2, "👉 PEEL")
    assert shopify_draft.paragraph_html("A **bold** <b> & co") == "<p>A <strong>bold</strong> &lt;b&gt; &amp; co</p>"

    lists = {
        "tags": ["Blue", "Sale", "Bestseller", "Mural", "Livingroom"],
        "colours": {"Blue": 1, "Gold": 2},
        "themes": {"Modern": 3},
        "methods": {},
    }
    raw = {
        "title": " Blue  Geometry Mural ",
        "colours": ["blue", "Purple", "Gold", "Blue"],  # Purple isn't the shop's: dropped, never made
        "themes": ["Space", "modern"],
        "tags": ["Blue", "Sale", "Bestseller", "A new tag", "Mural", "livingroom"],
        "subtitle": "word " * 30,
        "alts": {"01": "A room with a sofa.", "02": "A room with a sofa", "design": "x" * 200},
    }
    text = clean_text(raw, lists, {"name": "n"})
    assert text["title"] == "Blue Geometry Mural"
    assert (text["colours"], text["themes"]) == (["Blue", "Gold"], ["Modern"])
    assert text["tags"] == ["Blue", "Livingroom"]  # never Sale, Bestseller or a new one; shop-wide come from the model
    assert len(text["subtitle"]) <= 70 and text["alts"]["01"] == "A room with a sofa"
    assert "02" not in text["alts"] and len(text["alts"]["design"]) <= 125  # each different from the others

    stand_in = shopify_draft.stand_in_text
    assert stand_in({"name": "Desert Dunes", "kind": "mural"}, lists)["title"] == "Desert Dunes Mural Wallpaper"
    assert stand_in({"name": "Dark Fern Pattern", "kind": "pattern"}, lists)["title"] == "Dark Fern Wallpaper"


# --- Save end to end -------------------------------------------------------------------------------------------------


@pytest.fixture
def shop(app_env, monkeypatch):  # noqa: F811
    client, run, data_dir, _, key = app_env
    fake = FakeShop()
    monkeypatch.setattr(shopify_draft, "POLL", 0)
    monkeypatch.setattr(shopify_mod, "http_client", fake.client)
    monkeypatch.setattr(
        shopify_connection,
        "client_for",
        lambda conn: Shopify(conn.store, conn.client_id, "secret", client=fake.client(), sleep=lambda s: None),
    )
    drive = FakeDrive()
    monkeypatch.setattr(products, "writer_for", lambda conn: drive)
    connect_drive(key)
    return SimpleNamespace(client=client, run=run, data_dir=data_dir, key=key, fake=fake, drive=drive)


def connect_shopify(key: str, fake: FakeShop) -> None:
    with dbmod.session() as s:
        s.add(
            ShopifyConnection(
                store=STORE,
                client_id="cid",
                client_secret_enc=Fernet(key.encode()).encrypt(b"secret").decode(),
                shop_name="Fake Designs",
                models_json={
                    "mural": {"id": fake.mural, "title": "Bauhaus"},
                    "pattern": {"id": fake.pattern, "title": "Mosaic"},
                },
                materials_json={"id": fake.materials, "name": "FunkyDesignsmaterials.jpg"},
                connected_by="owner@example.com",
            )
        )


def approve(shop, p, slots) -> list[dict]:
    chosen = [r for r in p["renders"] if r["slot"] in slots]
    for r in chosen:
        assert shop.client.post(f"/renders/{r['id']}/decision", json={"decision": "approved"}).status_code == 200
    return chosen


def save(shop, pid) -> dict:
    r = shop.client.post(f"/products/{pid}/save")
    assert r.status_code == 200, r.text
    shop.run()
    return shop.client.get(f"/products/{pid}").json()


def sj(pid) -> dict:
    with dbmod.session() as s:
        return dict(s.get(Product, pid).shopify_json)


def test_first_save_makes_a_draft(shop):
    connect_shopify(shop.key, shop.fake)
    p = new_product(shop.client, shop.run)
    pid = p["id"]
    approve(shop, p, (1, 3, 5))
    p = save(shop, pid)
    assert p["status"] == "saved" and p["error"] is None
    assert [d["title"] for d in shop.fake.drafts()] == ["Waves Mural Wallpaper"]
    d = shop.fake.drafts()[0]
    assert d["handle"] == "waves-mural-wallpaper"  # named by the copy's title, as on the dev store
    assert d["descriptionHtml"] == FIXED  # the model's paragraphs gone (no text until step 2), its fixed blocks kept
    assert sorted(d["tags"]) == SHOP_WIDE and d["seo"] == {"title": "", "description": ""}
    method = json.loads(d["metafields"][("shopify", "wallpaper-application-method")])
    names = shop.fake.entries["shopify--wallpaper-application-method"]
    assert [names[m] for m in method] == ["Peel & stick", "Pre-pasted", "Vinyl", "Traditional"]  # the four (owner)
    # the model's short description, subtitle, colour, theme and reviews removed; its other values kept
    assert set(d["metafields"]) == {("shopify", "wallpaper-application-method"), ("shopify", "material")}
    assert [shop.fake.collections[c]["title"] for c in d["collections"]] == ["Blue"]  # out of Bestsellers
    assert d["publications"] == PUBLICATIONS
    assert len(d["variants"]) == 68 and {(v["sku"], v["tracked"]) for v in d["variants"]} == {("EM1", True)}
    assert {shop.fake.levels[v["item"]][LOCATION] for v in d["variants"]} == {999}
    assert len(shop.fake.done("DraftStock")) == 2  # read in pages (68 variants, 50 a page)

    media = sj(pid)["media"]
    order = ["01", DESIGN, MATERIALS, GUIDE, "03", "05"]
    assert d["media"] == [media[k] for k in order] and media[MATERIALS] == shop.fake.materials
    staged = [c["input"][0]["filename"] for c in shop.fake.done("StageImage")]
    assert staged == [
        "EM1-01-living-room-wide.webp",
        "EM1-03-living-room-detail.webp",
        "EM1-05-hallway-person.webp",
        "EM1-00-design.webp",
        "EM1-11-how-to-measure.webp",
    ]
    assert all(f["key"] for f in shop.fake.upload_fields)  # every parameter Shopify gave sent with the file
    assert p["shopify"] == {
        "url": f"https://admin.shopify.com/store/fake-shop/products/{d['id'].rsplit('/', 1)[1]}",
        "status": "DRAFT",
        "error": None,
        "pending": False,
        "left_alone": False,
    }
    assert len(shop.fake.done("CopyModel")) == 1
    assert shop.client.post(f"/products/{pid}/save").status_code == 409  # nothing left to save


def test_a_later_save_adds_its_images(shop):
    connect_shopify(shop.key, shop.fake)
    p = new_product(shop.client, shop.run)
    pid = p["id"]
    approve(shop, p, (1, 3, 5))
    save(shop, pid)
    d = shop.fake.drafts()[0]
    media = sj(pid)["media"]
    d["media"].remove(media["03"])  # removed by hand
    d["media"].remove(media["05"])
    d["media"].insert(0, media["05"])  # moved first by hand
    updates = len(shop.fake.done("UpdateDraft"))

    approve(shop, p, (2, 4))
    p = save(shop, pid)
    media = sj(pid)["media"]
    assert p["status"] == "saved" and p["error"] is None and len(shop.fake.drafts()) == 1
    assert d["media"] == [media[k] for k in ("05", "01", DESIGN, MATERIALS, GUIDE, "02", "04")]  # 03 not back
    assert len(shop.fake.done("UpdateDraft")) == updates  # title, text and SEO untouched


def test_save_again_finishes_a_draft_without_a_second_copy(shop):
    connect_shopify(shop.key, shop.fake)
    p = new_product(shop.client, shop.run)
    pid = p["id"]
    approve(shop, p, (1, 2))
    shop.fake.fail["UpdateDraft"] = ["down"]  # Shopify fails right after the copy
    p = save(shop, pid)
    assert p["status"] == "saved" and "Shopify draft isn't finished" in p["error"]  # Drive saved all the same
    assert p["shopify"]["pending"] and p["shopify"]["url"] and p["shopify"]["error"]
    d = shop.fake.drafts()[0]
    assert ("descriptors", "subtitle") in d["metafields"] and "Art" in d["tags"]  # the model's values still there
    uploads = len(shop.drive.uploads)

    p = save(shop, pid)  # Save again: only what's missing
    assert p["status"] == "saved" and p["error"] is None and not p["shopify"]["pending"]
    assert len(shop.fake.done("CopyModel")) == 1 and len(shop.fake.drafts()) == 1
    assert len(shop.drive.uploads) == uploads  # nothing new for Drive
    assert sorted(d["tags"]) == SHOP_WIDE and d["descriptionHtml"] == FIXED
    # the model's text, colour, theme, short description and subtitle replaced or gone: no theme fits, none is left
    assert set(d["metafields"]) == {("shopify", "wallpaper-application-method"), ("shopify", "material")}
    assert len(d["media"]) == 5


def test_a_lost_answer_never_makes_a_second_draft(shop, monkeypatch):
    connect_shopify(shop.key, shop.fake)
    p = new_product(shop.client, shop.run)
    pid = p["id"]
    approve(shop, p, (1,))
    shop.fake.fail["CopyModel"] = ["lost"]  # Shopify copied it, but the answer never came
    p = save(shop, pid)
    assert "isn't finished" in p["error"] and len(shop.fake.drafts()) == 1
    p = save(shop, pid)
    assert p["error"] is None and len(shop.fake.drafts()) == 1 and len(shop.fake.done("CopyModel")) == 1

    # a copy still running when Save stops waiting: the next Save waits on the same one
    monkeypatch.setattr(shopify_draft, "COPY_WAIT", 0.5)
    shop.fake.copy_polls = 10
    other = new_product(shop.client, shop.run, sku="EM2", name="Dunes")
    approve(shop, other, (1,))
    q = save(shop, other["id"])
    assert "still copying" in q["error"] and q["shopify"]["pending"]
    q = save(shop, other["id"])
    assert q["error"] is None and len(shop.fake.done("CopyModel")) == 2 and len(shop.fake.drafts()) == 2


def test_a_copy_waits_for_another_one(shop, monkeypatch):
    # two products saved together: Shopify copies the model for one at a time
    connect_shopify(shop.key, shop.fake)
    p = new_product(shop.client, shop.run)
    approve(shop, p, (1,))
    monkeypatch.setattr(shopify_draft, "COPY_WAIT", 0.5)
    shop.fake.busy = 50
    p = save(shop, p["id"])
    assert "busy copying the model product" in p["error"] and not shop.fake.drafts()
    shop.fake.busy = 3
    p = save(shop, p["id"])
    assert p["error"] is None and len(shop.fake.drafts()) == 1


def test_a_lost_copy_is_never_mistaken_for_another_products_draft(shop):
    # two products of the same name, the second one's copy refused: the first one's draft isn't taken for it
    connect_shopify(shop.key, shop.fake)
    ids = []
    for sku in ("EM1", "EM2"):
        p = new_product(shop.client, shop.run, sku=sku)
        approve(shop, p, (1,))
        ids.append(p["id"])
    save(shop, ids[0])
    shop.fake.fail["CopyModel"] = ["down"]
    assert save(shop, ids[1])["shopify"]["pending"]
    assert save(shop, ids[1])["error"] is None
    drafts = {d["id"]: {v["sku"] for v in d["variants"]} for d in shop.fake.drafts()}
    assert [drafts[sj(i)["product_id"]] for i in ids] == [{"EM1"}, {"EM2"}]


def test_a_draft_made_active_before_it_was_finished(shop):
    connect_shopify(shop.key, shop.fake)
    p = new_product(shop.client, shop.run)
    approve(shop, p, (1,))
    shop.fake.fail["SetSkus"] = ["down"]
    save(shop, p["id"])
    shop.fake.drafts()[0]["status"] = "ACTIVE"
    p = save(shop, p["id"])  # left as it is, and the page says it isn't finished
    assert "active now, before the app had finished it" in p["error"] and not p["shopify"]["pending"]
    assert len(shop.fake.done("SetSkus")) == 0


def test_an_active_product_is_left_alone(shop):
    connect_shopify(shop.key, shop.fake)
    p = new_product(shop.client, shop.run)
    pid = p["id"]
    approve(shop, p, (1,))
    save(shop, pid)
    shop.fake.drafts()[0]["status"] = "ACTIVE"  # published by hand in Shopify
    calls = len(shop.fake.calls)
    approve(shop, p, (2,))
    p = save(shop, pid)
    assert p["status"] == "saved" and "active now, so the new images weren't added" in p["error"]
    assert p["renders"][1]["saved"]  # in Drive
    assert [n for n, _ in shop.fake.calls[calls:]] == ["DraftStatus"]  # nothing changed in Shopify
    assert not p["shopify"]["pending"] and p["shopify"]["left_alone"]
    assert shop.client.post(f"/products/{pid}/save").status_code == 409


def test_a_failed_reorder_on_a_later_save_can_be_finished(shop):
    # the new image was on the draft but not in its place, and Save said there was nothing left to do
    connect_shopify(shop.key, shop.fake)
    p = new_product(shop.client, shop.run)
    pid = p["id"]
    approve(shop, p, (1, 3))
    save(shop, pid)
    approve(shop, p, (2,))
    shop.fake.fail["PlaceImages"] = ["down"]
    p = save(shop, pid)
    assert "Save again to finish it" in p["error"] and p["shopify"]["pending"] and p["shopify"]["error"]
    p = save(shop, pid)
    media = sj(pid)["media"]
    assert p["error"] is None and not p["shopify"]["pending"]
    assert shop.fake.drafts()[0]["media"] == [media[k] for k in ("01", DESIGN, MATERIALS, GUIDE, "02", "03")]


def test_kept_text_is_checked_against_the_shop_again(shop):
    # a draft made again with the text kept from the first: what the shop no longer has is dropped, never made anew
    connect_shopify(shop.key, shop.fake)
    p = new_product(shop.client, shop.run)
    pid = p["id"]
    approve(shop, p, (1,))
    save(shop, pid)
    with dbmod.session() as s:
        row = s.get(Product, pid)
        text = row.shopify_json["text"] | {"colours": ["Gold"], "themes": ["Modern"], "tags": ["Blue", "Floral"]}
        row.shopify_json = {"store": STORE, "text": text}
    colours = shop.fake.entries["shopify--color-pattern"]
    del colours[next(k for k, v in colours.items() if v == "Gold")]
    shop.fake.tags.remove("Floral")
    assert shopify_draft.run(pid, shop.data_dir, shopify_connection.client_for) is None
    d = shop.fake.products[sj(pid)["product_id"]]
    assert ("shopify", "color-pattern") not in d["metafields"]  # removed, not set to an empty list
    assert ("shopify", "theme") in d["metafields"]
    assert sorted(d["tags"]) == sorted(SHOP_WIDE + ["Blue"])


def test_a_deleted_draft_is_made_again(shop):
    connect_shopify(shop.key, shop.fake)
    p = new_product(shop.client, shop.run)
    pid = p["id"]
    approve(shop, p, (1, 3))
    save(shop, pid)
    first = shop.fake.drafts()[0]
    del shop.fake.products[first["id"]]  # deleted in Shopify
    approve(shop, p, (2,))
    p = save(shop, pid)
    again = shop.fake.drafts()
    assert p["error"] is None and len(again) == 1 and again[0]["id"] != first["id"]
    assert again[0]["title"] == first["title"]  # the text kept from the first
    media = sj(pid)["media"]
    assert again[0]["media"] == [media[k] for k in ("01", DESIGN, MATERIALS, GUIDE, "02", "03")]


def test_a_deleted_model_product(shop):
    connect_shopify(shop.key, shop.fake)
    del shop.fake.products[shop.fake.mural]
    p = new_product(shop.client, shop.run)
    approve(shop, p, (1,))
    p = save(shop, p["id"])
    assert p["status"] == "saved" and p["renders"][0]["saved"]  # Drive first, whatever Shopify says
    assert "the mural model product (Bauhaus) isn't in Shopify any more" in p["error"]
    assert "Settings › Shopify" in p["error"] and p["shopify"]["pending"] and not shop.fake.drafts()


def test_stock_where_the_copy_has_none(shop):
    connect_shopify(shop.key, shop.fake)
    model = shop.fake.products[shop.fake.mural]
    for v in model["variants"][5:7]:  # two variants not stocked at the model's location
        shop.fake.levels[v["item"]] = {}
    p = new_product(shop.client, shop.run)
    approve(shop, p, (1,))
    save(shop, p["id"])
    d = shop.fake.drafts()[0]
    assert len(shop.fake.done("StockAt")) == 2
    assert {shop.fake.levels[v["item"]][LOCATION] for v in d["variants"]} == {999}


def test_a_save_stopped_in_its_shopify_step_stays_saved(shop):
    # killed (out of memory, a deploy) after Drive: the product is saved, and Save again finishes the draft
    connect_shopify(shop.key, shop.fake)
    p = new_product(shop.client, shop.run)
    pid = p["id"]
    approve(shop, p, (1,))
    shop.fake.fail["UpdateDraft"] = ["down"]
    save(shop, pid)
    with dbmod.session() as s:
        s.get(Product, pid).status = "saving"
    jobs.on_save_failure(SimpleNamespace(args=(pid,)), None, RuntimeError, RuntimeError("killed"), None)
    p = shop.client.get(f"/products/{pid}").json()
    assert p["status"] == "saved" and "killed" in p["error"] and p["shopify"]["pending"]
    assert save(shop, pid)["error"] is None


def test_a_product_saved_before_shopify_gets_no_draft(shop):
    p = new_product(shop.client, shop.run)
    pid = p["id"]
    approve(shop, p, (1,))
    save(shop, pid)
    connect_shopify(shop.key, shop.fake)
    approve(shop, p, (2,))
    p = save(shop, pid)
    assert p["status"] == "saved" and p["shopify"] is None and not shop.fake.calls


def test_text_picks_only_from_the_shop(shop):
    # step 2's writer stands in here: what it says is kept to the shop's lists before it reaches the draft
    connect_shopify(shop.key, shop.fake)
    p = new_product(shop.client, shop.run)
    pid = p["id"]
    approve(shop, p, (1,))
    shop.fake.fail["CopyModel"] = ["down"]  # the stand-in's text goes; this product's draft is made below
    save(shop, pid)
    with dbmod.session() as s:
        s.get(Product, pid).shopify_json = {"store": STORE}

    def writer(facts, lists):
        assert facts["kind"] == "mural" and facts["images"]["01"]["room_type"] == "living"
        return {
            "title": "Blue Geometry Mural Wallpaper",
            "paragraphs": ["A **bold** <design>."],
            "seo_title": "Blue Geometry Mural",
            "colours": ["blue", "Purple", "Gold"],
            "themes": ["Modern", "Space"],
            "tags": ["Blue", "Sale", "Bestseller", "Brand new", "Geometric", "livingroom"],
            "short_description": "Short.",
            "subtitle": "Sub",
            "alts": {"01": "A living room with blue geometric wallpaper.", DESIGN: "The design"},
        }

    client_for = shopify_connection.client_for
    assert shopify_draft.run(pid, shop.data_dir, client_for, write_text=writer) is None
    d = shop.fake.drafts()[0]
    entries = shop.fake.entries
    colour = json.loads(d["metafields"][("shopify", "color-pattern")])
    assert [entries["shopify--color-pattern"][x] for x in colour] == ["Blue", "Gold"]
    assert [entries["shopify--theme"][x] for x in json.loads(d["metafields"][("shopify", "theme")])] == ["Modern"]
    assert sorted(d["tags"]) == sorted(SHOP_WIDE + ["Blue", "Geometric", "Livingroom"])
    assert d["descriptionHtml"] == "<p>A <strong>bold</strong> &lt;design&gt;.</p>" + FIXED
    assert d["metafields"][("descriptors", "subtitle")] == "Sub" and d["seo"]["title"] == "Blue Geometry Mural"
    media = sj(pid)["media"]
    assert shop.fake.files[media["01"]]["alt"] == "A living room with blue geometric wallpaper"
    assert shop.fake.files[media[GUIDE]]["alt"] == ""


# --- Settings › Shopify ----------------------------------------------------------------------------------------------


def test_settings_connect_check_disconnect(shop):
    c, fake = shop.client, shop.fake
    assert c.get("/shopify").json() == {"configured": True, "connected": False}
    number = fake.mural.rsplit("/", 1)[1]
    body = {
        "store": "fake-shop",
        "client_id": "cid",
        "client_secret": "secret",
        "mural_model": f"https://admin.shopify.com/store/fake-shop/products/{number}",
        "pattern_model": "EV164",  # its SKU works too
        "materials": "https://cdn.fake/files/FunkyDesignsmaterials.jpg?v=1",
    }
    wrong = c.put("/shopify", json=body | {"client_secret": "nope"})
    assert wrong.status_code == 409 and "refused the client secret" in wrong.json()["detail"]
    missing = c.put("/shopify", json=body | {"pattern_model": "EV999"})
    assert missing.status_code == 409 and "the pattern model product: not found" in missing.json()["detail"]
    assert not c.get("/shopify").json()["connected"]  # nothing saved

    for status in ("DRAFT", "ARCHIVED"):  # others with the model's SKU: the Active one is meant
        copy = dict(fake.products[fake.pattern], id=fake.next("Product"), handle=f"copy-{status}", status=status)
        fake.products[copy["id"]] = copy
    got = c.put("/shopify", json=body)
    assert got.status_code == 200, got.text
    assert got.json()["models"]["pattern"]["id"] == fake.pattern
    v = got.json()
    assert v["connected"] and v["store"] == STORE and v["shop_name"] == "Fake Designs"
    assert v["models"]["mural"]["id"] == fake.mural and v["models"]["pattern"]["sku"] == "EV164"
    assert v["models"]["mural"]["url"].endswith(f"/store/fake-shop/products/{number}")
    assert v["materials"]["id"] == fake.materials
    check = v["check"]["models"]["mural"]
    assert (check["variants"], check["paragraphs"], check["fixed_starts"]) == (68, 2, "👉 PEEL AND STICK WALLPAPER")
    assert "secret" not in json.dumps(v)  # never sent back
    with dbmod.session() as s:
        stored = s.query(ShopifyConnection).one()
        assert "secret" not in stored.client_secret_enc

    again = c.put("/shopify", json=body | {"client_secret": ""})  # left empty: the stored secret is kept
    assert again.status_code == 200
    assert c.post("/shopify/check").json()["check"]["ok"]
    del fake.products[fake.pattern]
    checked = c.post("/shopify/check").json()["check"]
    assert not checked["ok"] and "not found in the shop" in checked["models"]["pattern"]["error"]
    assert c.delete("/shopify").json() == {"configured": True, "connected": False}
