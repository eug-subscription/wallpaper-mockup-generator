"""Shopify drafts on Save (SHOPIFY_PLAN.md, steps 1 and 2): the client, the images' order, Settings › Shopify, and Save
end to end against a fake shop (tests/fake_shopify.py) with the products' stand-in for Drive and a stand-in for the chat
model. The listing rules are in tests/test_shopify_text.py. Nothing here reaches a real store or a paid model."""

import json
import logging
import re
from datetime import timedelta
from itertools import count
from types import SimpleNamespace

import httpx
import pytest
from cryptography.fernet import Fernet

from api import cleanup, products, queue, shopify_connection, shopify_draft
from api import db as dbmod
from api import shopify as shopify_mod
from api.models import Alert, Mockup, Product, Render, ShopifyConnection, now
from api.settings import get_settings
from api.shopify import Shopify, ShopifyError, ShopifyUnavailable, ShopifyUnknown, store_domain
from api.shopify_draft import DESIGN, GUIDE, MATERIALS, fixed_blocks, placement, sequence
from api.shopify_text import copy_provider
from engine.ai import AIUnavailable
from tests.database import FUNKYS_CLAIMS
from tests.fake_shopify import FIXED, LOCATION, PUBLICATIONS, STORE, FakeShop
from tests.test_library import env  # noqa: F401 - a fixture
from tests.test_products import FakeDrive, app_env, connect_drive, new_product  # noqa: F401 - app_env is a fixture
from tests.test_shopify_text import NAMES, good_answer
from worker import jobs

SHOP_WIDE = ["Mural", "New", "Peel and Stick", "Pre-pasted", "Wallpaper"]
TITLE = "Blue Wave Mural Wallpaper with Red Sun"
TAGS = ["Abstract", "Bathroom", "Bedroom", "Blue", "Livingroom", "Office", "Red"]  # the model's, the rooms, the colours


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


def test_the_description():
    model = (
        '<p>This <strong>abstract</strong> one.</p><p>Second.</p><p> </p>\n<div class="p1">👉 PEEL</div>\n<h3>X</h3>'
    )
    assert fixed_blocks(model) == '<div class="p1">👉 PEEL</div>\n<h3>X</h3>'
    assert shopify_draft.split_description(model) == (["This abstract one.", "Second."], "👉 PEEL")
    assert shopify_draft.paragraph_html("A **bold** <b> & co") == "<p>A <strong>bold</strong> &lt;b&gt; &amp; co</p>"


# --- Save end to end -------------------------------------------------------------------------------------------------


class CopyAI:
    """Stands in for the chat model that writes the text and the photos' endings: `changes` changes what the text says,
    `down` makes it fail. `squares` has the pictures it was asked to describe, each given a number of its own."""

    def __init__(self):
        self.prompts, self.sides, self.asked, self.changes, self.down = [], [], [], {}, False
        self.squares, self.number = [], count(1)

    def describe(self, image, prompt, schema, reasoning_effort=None):
        assert reasoning_effort == "low"
        if self.down:
            raise AIUnavailable("The AI service is temporarily unavailable")
        if "alt_tail" in schema["properties"]:
            self.squares.append(image)
            room = re.search(r"down as a (.+?)\. Its plain", prompt)[1]
            return {"alt_tail": f"behind sofa {next(self.number)} in a {room}"}
        self.prompts.append(prompt)
        self.sides.append(max(image.shape[:2]))
        return good_answer() | self.changes

    def ask(self, prompt, schema, reasoning_effort=None):
        keys = list(schema["properties"]["alts"]["properties"])
        self.asked.append(keys)
        return {"alts": {k: f"Blue wave mural in a later room, number {k}." for k in keys}}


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
    ai = CopyAI()
    monkeypatch.setattr(jobs, "copy_provider", lambda ws, meter: ai)
    connect_drive(key)
    return SimpleNamespace(client=client, run=run, data_dir=data_dir, key=key, fake=fake, drive=drive, ai=ai)


def connect_shopify(key: str, fake: FakeShop) -> None:
    with dbmod.session(1) as s:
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
    with dbmod.session(1) as s:
        return dict(s.get(Product, pid).shopify_json)


def test_first_save_makes_a_draft(shop):
    connect_shopify(shop.key, shop.fake)
    p = new_product(shop.client, shop.run)
    pid = p["id"]
    approve(shop, p, (1, 3, 5))
    p = save(shop, pid)
    assert p["status"] == "saved" and p["error"] is None
    assert [d["title"] for d in shop.fake.drafts()] == [TITLE]
    d = shop.fake.drafts()[0]
    assert d["handle"] == "blue-wave-mural-wallpaper-red-sun" == sj(pid)["handle"]  # the title's keywords, no SKU
    body, said = d["descriptionHtml"], good_answer()
    assert (
        body.endswith("</p>" + FIXED) and body.count("<p>") == 4 and "The model's" not in body
    )  # its fixed blocks kept
    assert "<strong>blue wave mural wallpaper</strong>" in body and "**" not in body
    assert d["seo"] == {
        "title": said["seo_title"],
        "description": f"{said['meta_sentence']} {FUNKYS_CLAIMS['meta_ending']}",
    }
    assert sorted(d["tags"]) == sorted(SHOP_WIDE + TAGS)
    fields, entries = d["metafields"], shop.fake.entries
    assert fields[("custom", "product_short_description")] == said["short_description"]
    assert fields[("descriptors", "subtitle")] == said["subtitle"]
    colours = json.loads(fields[("shopify", "color-pattern")])
    assert [entries["shopify--color-pattern"][x] for x in colours] == ["Blue", "Red"]
    assert [entries["shopify--theme"][x] for x in json.loads(fields[("shopify", "theme")])] == ["Modern"]

    def labels(key: str, entry_type: str) -> list[str]:
        return [entries[entry_type][x] for x in json.loads(fields[("shopify", key)])]

    # the same on every product (owner), whatever the model has; what the shop hasn't (Polyester) left out
    assert labels("wallpaper-application-method", "shopify--wallpaper-application-method") == [
        "Peel & stick",
        "Pre-pasted",
        "Vinyl",
        "Traditional",
        "Requires paste",
    ]
    assert labels("material", "shopify--material") == ["Vinyl", "Paper"]
    assert labels("sustainability", "shopify--sustainability") == ["Responsibly sourced"]
    assert not {ns for ns, _ in fields} & {"reviews", "loox"}  # the model's reviews removed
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
    alts = {k: shop.fake.files[m]["alt"] for k, m in media.items()}
    joined = [re.fullmatch(r"(.+) (behind sofa \d+ in a .+)", alts[k]) for k in ("01", "03", "05")]
    assert [m[1] for m in joined] == NAMES[:3] and len({m[2] for m in joined}) == 3  # each room's own ending
    assert joined[0][2].endswith("in a living room") and alts[DESIGN] == said["design_alt"]
    assert (
        alts[GUIDE] == FUNKYS_CLAIMS["guide_alt"] and alts[MATERIALS] == "The materials guide"
    )  # fixed; the file's own
    # one call, and never the full design
    assert len(shop.ai.prompts) == 1 and not shop.ai.asked and shop.ai.sides[0] <= 1024
    assert p["shopify"] == {
        "url": f"https://admin.shopify.com/store/fake-shop/products/{d['id'].rsplit('/', 1)[1]}",
        "status": "DRAFT",
        "error": None,
        "pending": False,
        "left_alone": False,
        "gone": False,
        "text_problems": [],
    }
    assert len(shop.fake.done("CopyModel")) == 1
    assert shop.client.post(f"/products/{pid}/save").status_code == 409  # nothing left to save


def endings(pid) -> dict[int, dict]:
    """Each image's Shopify square and the endings stored for its room and for itself."""
    with dbmod.session(1) as s:
        out = {}
        for r in s.query(Render).filter_by(product_id=pid):
            room = s.get(Mockup, r.mockup_id) if r.mockup_id else None
            out[r.slot] = {
                "id": r.id,
                "box": products.crops_of(r, False)[1].get("shopify"),
                "room": (room.descriptor_json.get("shopify_crops") or {}) if room else {},
                "detail": r.crop is not None,
                "own": r.params_json.get("shopify_alt_tail"),
            }
        return out


def test_the_text_is_written_before_save(shop):
    connect_shopify(shop.key, shop.fake)
    p = new_product(shop.client, shop.run)
    pid = p["id"]
    # once the rooms are picked, before anything is approved: kept in the app only, and no store set (non-negotiable 3)
    assert sj(pid)["text"]["title"] == TITLE and list(sj(pid)) == ["text"] and p["shopify"] is None
    assert {name for name, _ in shop.fake.calls} == {"ShopTags", "ShopEntries", "ShopTexts"}  # read, never written
    assert len(shop.ai.prompts) == 1 and not shop.drive.folders

    approve(shop, p, (1, 3))
    asked = len(shop.ai.squares)
    p = save(shop, pid)
    assert p["error"] is None and shop.fake.drafts()[0]["title"] == TITLE
    assert len(shop.ai.prompts) == 1 and len(shop.ai.squares) == asked  # Save asked the chat model for nothing
    assert sj(pid)["store"] == STORE


def test_the_first_save_keeps_a_text_written_meanwhile(shop, monkeypatch):
    # the background finishes while Save is making the Drive folder: the store is added to it, not put in its place
    connect_shopify(shop.key, shop.fake)
    monkeypatch.setattr(jobs, "enqueue_text", lambda ws, pid, n: None)
    p = new_product(shop.client, shop.run)
    pid = p["id"]
    assert sj(pid) == {}
    approve(shop, p, (1,))
    make = shop.drive.create_folder

    def create_folder(name, parent):
        if not sj(pid):
            jobs.write_text(pid, workspace=1)
        return make(name, parent)

    monkeypatch.setattr(shop.drive, "create_folder", create_folder)
    p = save(shop, pid)
    assert p["error"] is None and len(shop.ai.prompts) == 1
    assert sj(pid)["store"] == STORE and sj(pid)["text"]["title"] == TITLE


def test_shopify_failing_early_keeps_a_text_written_meanwhile(shop, monkeypatch):
    # the background finishes after Save's Shopify step has read the product, and then the shop doesn't answer: noting
    # the error wiped the text (review R3)
    connect_shopify(shop.key, shop.fake)
    monkeypatch.setattr(jobs, "enqueue_text", lambda ws, pid, n: None)
    p = new_product(shop.client, shop.run)
    pid = p["id"]
    approve(shop, p, (1,))
    answers = shopify_connection.client_for

    def no_answer(conn):
        monkeypatch.setattr(shopify_connection, "client_for", answers)
        assert jobs.write_text(pid, workspace=1)
        raise ShopifyUnavailable("Shopify isn't answering")

    monkeypatch.setattr(shopify_connection, "client_for", no_answer)
    p = save(shop, pid)
    assert "isn't answering" in p["error"] and sj(pid)["text"]["title"] == TITLE and sj(pid)["store"] == STORE
    p = save(shop, pid)
    assert p["error"] is None and len(shop.ai.prompts) == 1 and shop.fake.drafts()[0]["title"] == TITLE


def test_a_damaged_room_never_blocks_a_draft(shop, monkeypatch):
    # its image is in Drive already, so Save again couldn't put it right: the alt text names the room alone
    connect_shopify(shop.key, shop.fake)
    p = new_product(shop.client, shop.run)
    pid = p["id"]
    approve(shop, p, (1, 2, 4))
    rooms = [r["mockup_id"] for r in p["renders"] if r["slot"] in (1, 2, 4)]
    with dbmod.session(1) as s:
        for mid in rooms:  # never described: prepared before the endings existed
            m = s.get(Mockup, mid)
            m.descriptor_json = {k: v for k, v in m.descriptor_json.items() if k != "shopify_crops"}
    folder, run = shop.data_dir / "mockups", shopify_draft.run

    def damaged(*args):  # once Save has made its exports
        (folder / str(rooms[0]) / "preview_plate.jpg").write_bytes(b"not a picture")
        (folder / str(rooms[1]) / "template.npz").write_bytes(b"PK not a template")
        return run(*args)

    monkeypatch.setattr(shopify_draft, "run", damaged)
    p = save(shop, pid)
    media = sj(pid)["media"]
    alts = {k: shop.fake.files[media[k]]["alt"] for k in ("01", "02", "04")}
    assert p["error"] is None and alts["01"] == f"{NAMES[0]} in a living room"
    assert re.search(r" behind sofa \d+ in a ", alts["02"]) and re.search(r" behind sofa \d+ in a ", alts["04"])


def test_no_text_without_a_draft_to_come(shop):
    p = new_product(shop.client, shop.run)  # Shopify isn't connected
    approve(shop, p, (1,))
    save(shop, p["id"])
    connect_shopify(shop.key, shop.fake)
    assert (
        jobs.write_text(p["id"], workspace=1) is False
    )  # saved to Drive before Shopify was connected: it gets no draft
    assert sj(p["id"]) == {} and not shop.ai.prompts and not shop.ai.squares and not shop.fake.calls


def test_two_unsaved_products_get_different_titles(shop):
    connect_shopify(shop.key, shop.fake)
    new_product(shop.client, shop.run)
    other = new_product(shop.client, shop.run, sku="EM2")
    # the first one's title isn't in the shop yet, but it's taken: the second is told so
    assert len(shop.ai.prompts) == 3
    for field in ("title", "seo_title", "meta_sentence"):
        assert f"{field}: another product in the shop has this one" in shop.ai.prompts[2]
    assert sj(other["id"])["text"]["unfixed"]


def test_a_title_taken_since_is_put_right_at_save(shop):
    connect_shopify(shop.key, shop.fake)
    p = new_product(shop.client, shop.run)
    pid = p["id"]
    assert sj(pid)["text"]["unfixed"] == [] and len(shop.ai.prompts) == 1
    shop.fake.products[shop.fake.pattern]["title"] = TITLE.upper()  # the shop has it by now
    approve(shop, p, (1,))
    shop.ai.changes = {"title": "Rolling Blue Wave Mural Wallpaper in Blue and Red"}
    p = save(shop, pid)
    assert p["error"] is None and len(shop.ai.prompts) == 2 and f"- {TITLE}" in shop.ai.prompts[1]  # told why
    assert [d["title"] for d in shop.fake.drafts()] == ["Rolling Blue Wave Mural Wallpaper in Blue and Red"]
    assert sj(pid)["text"]["unfixed"] == []
    # once the draft is made its text never changes, whatever the shop's other products are called
    shop.fake.products[shop.fake.mural]["title"] = "Rolling Blue Wave Mural Wallpaper in Blue and Red"
    approve(shop, p, (2,))
    assert save(shop, pid)["error"] is None and len(shop.ai.prompts) == 2


@pytest.mark.parametrize("finishes", [True, False])
def test_save_waits_for_the_background_text(shop, monkeypatch, finishes):
    # running when Save gets to it: its text is used; failed, or not started (settle_text takes it off the queue): Save
    # writes it itself
    connect_shopify(shop.key, shop.fake)
    monkeypatch.setattr(jobs, "enqueue_text", lambda ws, pid, n: None)
    p = new_product(shop.client, shop.run)
    settled = []

    def settle(pid, sleep):
        settled.append((pid, len(shop.ai.prompts)))
        if finishes:
            jobs.write_text(pid, workspace=1)

    monkeypatch.setattr(queue, "settle_text", settle)
    approve(shop, p, (1,))
    q = save(shop, p["id"])
    assert settled == [(p["id"], 0)]  # before Save asked the chat model for anything
    assert q["error"] is None and len(shop.ai.prompts) == 1 and shop.fake.drafts()[0]["title"] == TITLE


def test_each_room_is_described_once(shop):
    connect_shopify(shop.key, shop.fake)
    first = new_product(shop.client, shop.run)["id"]
    for slot, e in endings(first).items():
        if e["box"] is None:
            continue  # an empty slot
        # the squares the code works out from the room alone are the ones the renders were framed with
        mine = e["room"]["detail" if e["detail"] else "default"]
        assert mine["box"] == pytest.approx(e["box"], abs=1e-6), slot
        assert e["own"] is None
    rooms = len({json.dumps(e["room"], sort_keys=True) for e in endings(first).values() if e["room"]})
    assert len(shop.ai.squares) == 2 * rooms  # the whole room's square and its close-up's
    grey = {int(image[0, image.shape[1] // 2].mean()) for image in shop.ai.squares}
    assert all(image.shape[0] == image.shape[1] for image in shop.ai.squares) and len(grey) > 1  # bare walls
    new_product(shop.client, shop.run, sku="EM2")
    assert len(shop.ai.squares) == 2 * rooms  # another product, the same rooms


def test_a_square_of_its_own_gets_its_own_ending(shop):
    """Moved by hand, or framed before the room's default changed: never the room's stored ending, which may name what
    this square cuts out."""
    connect_shopify(shop.key, shop.fake)
    p = new_product(shop.client, shop.run)
    pid = p["id"]
    approve(shop, p, (1, 2))
    before, asked = endings(pid), len(shop.ai.squares)
    x, y, w, h = before[1]["box"]
    move = {"crop": {"platform": "shopify", "x": 0.0 if x > 0.1 else x + 0.1, "y": y}}
    assert shop.client.post(f"/renders/{before[1]['id']}/adjust", json=move).status_code == 200
    shop.run()  # described straight away, in the background
    now = endings(pid)
    assert now[1]["own"]["box"] == now[1]["box"] != before[1]["box"] and len(shop.ai.squares) == asked + 1
    etsy = {"crop": {"platform": "etsy", "x": 0.0, "y": 0.0}}
    assert shop.client.post(f"/renders/{before[1]['id']}/adjust", json=etsy).status_code == 200
    shop.run()
    assert len(shop.ai.squares) == asked + 1  # only the Shopify square counts

    with dbmod.session(1) as s:  # slot 2's room was described again once its dog was found, so its default square moved
        room = s.get(Mockup, s.get(Render, before[2]["id"]).mockup_id)
        dog = {"kind": "dog", "box": [0.8, 0.8, 0.15, 0.15]}
        rest = {k: v for k, v in room.descriptor_json.items() if k != "shopify_crops"}
        room.descriptor_json = rest | {"subjects": [dog]}
    p = save(shop, pid)
    now, media = endings(pid), sj(pid)["media"]
    assert p["error"] is None
    assert now[2]["room"]["default"]["box"] != pytest.approx(now[2]["box"], abs=0.01)  # with the dog; slot 2 without
    assert now[2]["own"]["box"] == now[2]["box"]
    stored = {c["alt_tail"] for e in now.values() for c in e["room"].values()}
    for slot in (1, 2):
        alt = shop.fake.files[media[f"{slot:02d}"]]["alt"]
        assert alt.endswith(now[slot]["own"]["alt_tail"]) and not any(alt.endswith(t) for t in stored)


def test_a_text_without_names_gets_its_new_alts_from_a_small_call(shop):
    # LW555 and the others drafted before 19 Dec 2026's change: a room added later
    connect_shopify(shop.key, shop.fake)
    p = new_product(shop.client, shop.run)
    pid = p["id"]
    approve(shop, p, (1,))
    save(shop, pid)
    with dbmod.session(1) as s:
        row = s.get(Product, pid)
        text = {k: v for k, v in row.shopify_json["text"].items() if k != "alt_names"}
        row.shopify_json = row.shopify_json | {"text": text}
    first = shop.fake.files[sj(pid)["media"]["01"]]["alt"]
    approve(shop, p, (2, 4))
    p = save(shop, pid)
    media = sj(pid)["media"]
    assert p["error"] is None and shop.ai.asked == [["02", "04"]] and len(shop.ai.prompts) == 1
    assert shop.fake.files[media["02"]]["alt"] == "Blue wave mural in a later room, number 02"
    assert shop.fake.files[media["01"]]["alt"] == first == sj(pid)["text"]["alts"]["01"]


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
    assert len(shop.ai.prompts) == 1 and not shop.ai.asked  # joined from the names and the rooms' endings
    alts = {k: shop.fake.files[media[k]]["alt"] for k in ("01", "02", "03", "04", "05")}
    assert len(set(alts.values())) == 5 and alts["02"].startswith(NAMES[3]) and alts["04"].startswith(NAMES[0])


def test_save_again_finishes_a_draft_without_a_second_copy(shop):
    connect_shopify(shop.key, shop.fake)
    shop.ai.changes = {"themes": []}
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
    assert sorted(d["tags"]) == sorted(SHOP_WIDE + TAGS) and "The model's" not in d["descriptionHtml"]
    # the model's text, colour, theme, short description and subtitle replaced or gone: no theme fits, none is left
    assert ("shopify", "theme") not in d["metafields"]
    assert "model" not in d["metafields"][("descriptors", "subtitle")]
    assert len(d["media"]) == 5 and len(shop.ai.prompts) == 1  # the text kept, not written again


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
    with dbmod.session(1) as s:
        row = s.get(Product, pid)
        text = row.shopify_json["text"] | {"colours": ["Gold"], "themes": ["Modern"], "tags": ["Blue", "Floral"]}
        text["title"] = "Another Mural Wallpaper"
        row.shopify_json = {"store": STORE, "text": text, "remade_at": "2026-12-19T12:00:00+00:00"}
    colours = shop.fake.entries["shopify--color-pattern"]
    del colours[next(k for k, v in colours.items() if v == "Gold")]
    shop.fake.tags.remove("Floral")
    assert (
        shopify_draft.run(1, pid, shop.data_dir, shopify_connection.client_for, writer=None) is None
    )  # nothing to write
    d = shop.fake.products[sj(pid)["product_id"]]
    assert ("shopify", "color-pattern") not in d["metafields"]  # removed, not set to an empty list
    assert ("shopify", "theme") in d["metafields"]
    assert sorted(d["tags"]) == sorted([*SHOP_WIDE, "Bedroom", "Livingroom", "Office", "Blue"])  # the shop's, at Save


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


def look(shop, pid) -> tuple[bool, dict]:
    """The product page opening: whether anything changed, and what the page then shows of the draft."""
    r = shop.client.post(f"/products/{pid}/shopify/look")
    assert r.status_code == 200, r.text
    return r.json()["changed"], shop.client.get(f"/products/{pid}").json()["shopify"]


def test_a_deleted_draft_with_nothing_else_to_save(shop):
    # every image was saved, so Save was refused ("approve another image first") and the draft couldn't be made again
    connect_shopify(shop.key, shop.fake)
    p = new_product(shop.client, shop.run)
    pid = p["id"]
    approve(shop, p, range(1, 11))
    save(shop, pid)
    assert look(shop, pid)[0] is False  # still there
    first = shop.fake.drafts()[0]
    del shop.fake.products[first["id"]]
    before = shop.drive.uploads[:]
    changed, seen = look(shop, pid)
    assert changed and seen["gone"] and seen["pending"] and seen["url"] is None and seen["text_problems"] == []
    assert look(shop, pid)[0] is False  # told once
    p = save(shop, pid)
    again = shop.fake.drafts()
    assert p["status"] == "saved" and p["error"] is None and len(again) == 1 and again[0]["id"] != first["id"]
    assert len(again[0]["media"]) == len(first["media"]) == 13 and shop.drive.uploads == before  # nothing new in Drive
    assert (
        not p["shopify"]["gone"] and not p["shopify"]["pending"] and p["shopify"]["url"].endswith(again[0]["id"][-4:])
    )
    assert shop.client.post(f"/products/{pid}/save").status_code == 409  # and nothing is left to save


def test_looking_for_a_draft_never_gets_in_the_way(shop):
    connect_shopify(shop.key, shop.fake)
    p = new_product(shop.client, shop.run)
    pid = p["id"]
    assert look(shop, pid) == (False, None)  # not saved yet
    approve(shop, p, (1,))
    save(shop, pid)
    draft = shop.fake.drafts()[0]
    asked = len(shop.fake.done("DraftStatus"))
    shop.fake.fail["DraftStatus"] = ["down"] * 9
    assert look(shop, pid)[0] is False  # Shopify not answering says nothing about the draft
    shop.fake.fail["DraftStatus"] = []
    draft["status"] = "ACTIVE"
    changed, seen = look(shop, pid)
    assert changed and seen["status"] == "ACTIVE" and not seen["left_alone"] and not seen["pending"]
    with dbmod.session(1) as s:
        s.get(Product, pid).status = "saving"
    asked = len(shop.fake.done("DraftStatus"))
    del shop.fake.products[draft["id"]]
    assert look(shop, pid)[0] is False and len(shop.fake.done("DraftStatus")) == asked  # Save looks for itself
    assert shop.client.post("/products/999/shopify/look").status_code == 404


def test_the_clean_up_waits_for_an_unfinished_draft(shop):
    # its images were deleted after 30 days and Save refused, so the half-made draft could never be finished
    connect_shopify(shop.key, shop.fake)
    p = new_product(shop.client, shop.run)
    pid = p["id"]
    approve(shop, p, (1, 2))
    shop.fake.fail["SetSkus"] = ["down"]
    assert "isn't finished" in save(shop, pid)["error"]
    later = now() + timedelta(days=31)
    for _ in range(2):  # every day, but told once
        with dbmod.session(1) as s:
            assert cleanup.clear_old(s, shop.data_dir, at=later) == {"cleared": [], "kept": [pid], "freed_mb": 0}
    with dbmod.session(1) as s:
        a = s.query(Alert).one()
        assert a.title == "EM1's Shopify draft isn't finished" and a.link == f"/products/{pid}" and a.count == 1
        assert "press Save. The last Save stopped at: Shopify answered 500 to SetSkus." in a.message
    p = save(shop, pid)
    assert p["error"] is None and not p["shopify"]["pending"] and len(shop.fake.drafts()) == 1
    with dbmod.session(1) as s:
        assert cleanup.clear_old(s, shop.data_dir, at=now() + timedelta(days=31))["cleared"] == [pid]


def test_a_draft_that_cant_be_finished_doesnt_hold_up_the_clean_up(shop):
    connect_shopify(shop.key, shop.fake)
    p, q = (new_product(shop.client, shop.run, sku=sku) for sku in ("EM1", "EM2"))
    for x in (p, q):
        approve(shop, x, (1,))
    shop.fake.fail["SetSkus"] = ["down"]
    save(shop, p["id"])
    save(shop, q["id"])
    gone = next(d for d in shop.fake.drafts() if d["id"] == sj(q["id"])["product_id"])
    del shop.fake.products[gone["id"]]
    assert look(shop, q["id"])[1]["gone"]  # deleted on purpose, for all the app knows: it isn't kept for that
    shop.client.delete("/shopify")
    with dbmod.session(1) as s:
        done = cleanup.clear_old(s, shop.data_dir, at=now() + timedelta(days=31))
    assert sorted(done["cleared"]) == [p["id"], q["id"]] and not done["kept"]
    connect_shopify(shop.key, shop.fake)
    v = shop.client.get(f"/products/{p['id']}").json()
    assert "never finished" in v["error"] and "by hand in Shopify" in v["error"] and "Save again" not in v["error"]
    assert not v["shopify"]["pending"]
    v = shop.client.get(f"/products/{q['id']}").json()
    assert v["error"] is None and v["shopify"]["url"] is None  # no link to a draft that's gone


def test_the_page_says_what_the_text_still_gets_wrong(shop):
    connect_shopify(shop.key, shop.fake)
    shop.ai.changes = {"title": "Blue Mural", "tags": ["Abstract", "Beach"]}  # twice
    p = new_product(shop.client, shop.run)
    approve(shop, p, (1,))
    assert shop.client.get(f"/products/{p['id']}").json()["shopify"] is None  # no draft yet
    p = save(shop, p["id"])
    assert shop.fake.drafts()[0]["title"] == "Blue Mural" and p["error"] is None
    # not the tag: it was dropped, so the draft is fine there
    assert p["shopify"]["text_problems"] == ["Title: 10 characters, it must have 35 to 60: make it longer"]
    shop.fake.drafts()[0]["status"] = "ACTIVE"
    assert look(shop, p["id"])[1]["text_problems"] == []


def test_a_model_whose_fixed_text_would_be_lost(shop):
    # the opening paragraphs are replaced on each draft: fixed text turned into ordinary paragraphs went without a word
    c, fake = shop.client, shop.fake
    connect_shopify(shop.key, fake)
    assert c.post("/shopify/check").json()["check"]["models"]["mural"]["paragraphs"] == 2
    model = fake.products[fake.mural]
    whole = model["descriptionHtml"]
    sizes = '<div class="p1">SIZES</div>'
    model["descriptionHtml"] = "<p>The design.</p><p>Its rooms.</p><p>Delivered in 5 days.</p>" + sizes
    p = new_product(c, shop.run)
    pid = p["id"]
    approve(shop, p, (1,))
    p = save(shop, pid)
    assert p["status"] == "saved" and p["shopify"]["pending"] and not fake.drafts()  # in Drive, and no draft made
    assert "the mural model product's description has changed since the last Check" in p["error"]
    assert "“Delivered in 5 days.”" in p["error"] and "press Check in Settings › Shopify" in p["error"]

    model["descriptionHtml"] = "<p>The design.</p><p>Delivered in 5 days.</p>"
    assert "has no fixed text" in save(shop, pid)["error"] and not fake.drafts()
    checked = c.post("/shopify/check").json()["check"]
    assert not checked["ok"] and "no fixed text" in checked["models"]["mural"]["error"]

    model["descriptionHtml"] = whole  # put back
    assert save(shop, pid)["error"] is None and fake.drafts()[0]["descriptionHtml"].endswith(FIXED)


def test_check_accepts_a_model_changed_on_purpose(shop):
    c, fake = shop.client, shop.fake
    connect_shopify(shop.key, fake)
    c.post("/shopify/check")
    fake.products[fake.mural]["descriptionHtml"] = "<p>A.</p><p>B.</p><p>C.</p><div>SIZES</div>"
    fake.fail["ShopName"] = ["down"] * 9
    down = c.post("/shopify/check").json()["check"]
    assert not down["ok"] and down["models"]["mural"]["paragraphs"] == 2  # what it found before is kept
    fake.fail["ShopName"] = []
    m = c.post("/shopify/check").json()["check"]["models"]["mural"]
    assert m["ok"] and "“C.”" in m["warnings"][0] and (m["paragraphs"], m["last_paragraph"]) == (3, "C.")
    p = new_product(c, shop.run)
    approve(shop, p, (1,))
    assert save(shop, p["id"])["error"] is None
    assert fake.drafts()[0]["descriptionHtml"].endswith("</p><div>SIZES</div>")


@pytest.mark.parametrize(
    ("now_says", "loses"),
    [
        ("<p>One</p><p>Two</p><div>PEEL</div><div>SIZES</div>", False),  # as Check found it
        ("<p>One</p><p>Two</p><div>PEEL AND STICK</div>", False),  # its first line reworded
        ("<p>1</p><p>2</p><p>3</p><div>PEEL</div>", False),  # another paragraph about the design
        ("<p>One</p><div>SIZES</div>", False),  # the owner took a block out
        ("<p>One</p><p>Two</p><p>PEEL</p><div>SIZES</div>", True),
        ("<p><b>PEEL</b></p><div>SIZES</div>", True),  # no more paragraphs than before, and still lost
        ("<p>One</p><p>Two</p><p>PEEL</p>", True),
        ("", True),
    ],
)
def test_when_a_models_text_is_lost(now_says, loses):
    read = {"paragraphs": 2, "fixed_starts": "PEEL"}
    assert bool(shopify_draft.lost_text(now_says, read)) == loses
    assert bool(shopify_draft.lost_text(now_says, {})) == ("<div>" not in now_says)  # never checked: only when none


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
    with dbmod.session(1) as s:
        s.get(Product, pid).status = "saving"
    jobs.on_save_failure(
        SimpleNamespace(args=(pid,), kwargs={"workspace": 1}), None, RuntimeError, RuntimeError("killed"), None
    )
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


def test_the_chat_model_down_leaves_drive_saved(shop, monkeypatch):
    connect_shopify(shop.key, shop.fake)
    monkeypatch.setattr(jobs, "enqueue_text", lambda ws, pid, n: None)  # its job failed too
    p = new_product(shop.client, shop.run)
    pid = p["id"]
    approve(shop, p, (1,))
    shop.ai.down = True
    p = save(shop, pid)
    assert p["status"] == "saved" and p["renders"][0]["saved"] and not shop.fake.drafts()
    assert "The AI service is temporarily unavailable" in p["error"] and p["shopify"]["pending"]
    shop.ai.down = False
    p = save(shop, pid)
    assert p["error"] is None and len(shop.fake.drafts()) == 1 and not p["shopify"]["pending"]


def test_a_missing_ai_key_leaves_drive_saved(shop, monkeypatch):
    # the provider is made only once there's something to write: without a key it can't be made at all
    connect_shopify(shop.key, shop.fake)
    monkeypatch.setattr(jobs, "enqueue_text", lambda ws, pid, n: None)  # its job failed too
    monkeypatch.setattr(jobs, "copy_provider", copy_provider)
    monkeypatch.setenv("KIE_API_KEY", "")
    get_settings.cache_clear()
    p = new_product(shop.client, shop.run)
    approve(shop, p, (1,))
    p = save(shop, p["id"])
    assert p["status"] == "saved" and p["renders"][0]["saved"] and "KIE_API_KEY is not set" in p["error"]


def test_a_taken_url_never_blocks_a_draft(shop):
    connect_shopify(shop.key, shop.fake)
    shop.fake.products[shop.fake.pattern]["handle"] = "blue-wave-mural-wallpaper-red-sun"
    p = new_product(shop.client, shop.run)
    approve(shop, p, (1,))
    p = save(shop, p["id"])
    d = shop.fake.drafts()[0]
    assert p["error"] is None and d["handle"] == "blue-wave-mural-wallpaper-with-red-sun"  # Shopify's own, of the title
    assert "The model's" not in d["descriptionHtml"]


def test_a_title_the_shop_has_is_asked_for_again(shop):
    connect_shopify(shop.key, shop.fake)
    shop.fake.products[shop.fake.pattern]["title"] = "Blue  Wave Mural Wallpaper with Red Sun"
    p = new_product(shop.client, shop.run)
    approve(shop, p, (1,))
    p = save(shop, p["id"])
    asked = shop.ai.prompts
    assert "title: another product in the shop has this one" in asked[1]
    assert len(asked) == 4 and f"- {TITLE}" in asked[2]  # Save checks again, and asks for another by name
    assert p["error"] is None and sj(p["id"])["text"]["unfixed"]  # made all the same: the draft is checked by hand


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
    with dbmod.session(1) as s:
        stored = s.query(ShopifyConnection).one()
        assert "secret" not in stored.client_secret_enc

    again = c.put("/shopify", json=body | {"client_secret": ""})  # left empty: the stored secret is kept
    assert again.status_code == 200
    assert c.post("/shopify/check").json()["check"]["ok"]
    del fake.products[fake.pattern]
    checked = c.post("/shopify/check").json()["check"]
    assert not checked["ok"] and "not found in the shop" in checked["models"]["pattern"]["error"]
    assert c.delete("/shopify").json() == {"configured": True, "connected": False}
