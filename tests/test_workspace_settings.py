"""Workspaces, step 2 (WORKSPACES_PLAN.md): who gets in and why not, tabs left open on another workspace, the platform
admin's page, and what each workspace sets for itself: its library folder, its review designs, its shops' names and
what its Shopify drafts claim. With the two shops of tests/test_workspaces.py, whose every route is tested there."""

import json

import cv2
import numpy as np
import pytest
from PIL import Image
from sqlalchemy import select

from api import admin, library, main, shopify_claims, shopify_draft
from api import db as dbmod
from api.library import sync_listing
from api.models import AuditLog, Mockup, Product, User, Workspace
from api.settings import get_settings
from api.shopify_claims import Claims
from api.shopify_text import seo_description
from tests.database import OWNER
from tests.test_library import TOKEN, env  # noqa: F401 - a fixture
from tests.test_shopify_text import good_answer
from tests.test_workspaces import (
    DESIGN,
    FUNKY,
    MEMBER,
    OTHER,
    QUEUED,
    ROUTES,
    SHOPS,
    TAGS,
    Drive,
    Reader,
    built,  # noqa: F401 - a fixture
    call,
    client,
    photo,
    run_queued,
    two,  # noqa: F401 - a fixture
)
from worker import jobs

SHOP = "shop@funky.example"  # the shop's account, which goes from platform admin to member


def row(ws: int = OTHER) -> Workspace:
    with dbmod.session(ws) as db:
        return db.get(Workspace, ws)


def change(ws: int = OTHER, **values) -> None:
    with dbmod.session(ws) as db:
        for k, v in values.items():
            setattr(db.get(Workspace, ws), k, v)


def history(ws: int = OTHER) -> list[tuple[str, str]]:
    with dbmod.session(ws) as db:
        return [(a.action, a.user_email) for a in db.scalars(select(AuditLog).order_by(AuditLog.id))]


# --- who gets in -----------------------------------------------------------------------------------------------------


def test_me_says_where_one_is(two):  # noqa: F811
    here = {"tag": TAGS[OTHER], "name": "Secret Shop"}
    assert two.member.get("/me").json() == {"email": MEMBER, "admin": False, "workspace": here}
    both = [{"tag": TAGS[FUNKY], "name": "Funky Designs"}, here]
    boss = {"email": OWNER, "admin": True, "workspace": None, "workspaces": both, "errors": 0}
    assert client(OWNER).get("/me").json() == boss
    opened = client(OWNER, opened=TAGS[OTHER]).get("/me").json()
    assert opened["workspace"] == here and opened["workspaces"] == both
    # a member goes nowhere else by asking
    assert client(MEMBER, opened=TAGS[FUNKY]).get("/me").json()["workspace"] == here


def test_a_platform_admin_has_what_they_opened(two):  # noqa: F811
    none = client(OWNER).get("/mockups")
    assert (none.status_code, none.headers["x-refused"]) == (409, "none-open")
    assert client(OWNER, opened="gone").get("/mockups").status_code == 409
    for ws, n in ((FUNKY, 7), (OTHER, 5)):
        assert client(OWNER, opened=TAGS[ws]).get("/mockups").json()["counts"]["all"] == n
    change(OTHER, paused=True)  # its members are kept out, but not the platform admin
    assert client(OWNER, opened=TAGS[OTHER]).get("/mockups").status_code == 200


def test_the_shops_account_goes_from_admin_to_member(two, monkeypatch):  # noqa: F811
    """The switch at step 2: no one is locked out in between."""

    def sees(**headers) -> int | None:
        r = client(SHOP, **headers).get("/mockups")
        return r.json()["counts"]["all"] if r.status_code == 200 else None

    monkeypatch.setenv("ADMIN_EMAILS", f"{SHOP},{OWNER}")
    get_settings.cache_clear()
    assert sees() is None and sees(opened=TAGS[OTHER]) == 5  # a platform admin, with nothing open yet
    admin.add_member(TAGS[FUNKY], SHOP.title(), OWNER)
    assert sees() == 7  # both: their own opens by itself
    assert client(SHOP).get("/admin/workspaces").status_code == 200
    monkeypatch.setenv("ADMIN_EMAILS", OWNER)
    get_settings.cache_clear()
    assert sees() == 7 and sees(opened=TAGS[OTHER]) == 7  # a member: only Funky's
    assert client(SHOP).get("/admin/workspaces").status_code == 404


@pytest.mark.parametrize(
    "name", [n for n, r in ROUTES.items() if n.split()[0] != "GET" and n != "POST /alerts" and not r.admins]
)
def test_a_tab_on_another_workspace_changes_nothing(two, name):  # noqa: F811
    """Every route that changes something, asked from a page opened in Funky's while the other shop is open: refused,
    whatever it asks, and so is a page that doesn't say where it was opened. Not the admin's page, which names the
    workspace it changes."""
    r = ROUTES[name]
    before = two.everything_of(FUNKY), two.everything_of(OTHER)
    for tab in (TAGS[FUNKY], ""):
        for who in (client(OWNER, tab=tab, opened=TAGS[OTHER]), client(MEMBER, tab=tab)):
            answer = call(who, name, r, r.own)
            assert (answer.status_code, answer.headers["x-refused"]) == (409, "other-open")
            assert answer.json()["detail"] == "This tab shows another workspace: reload it"
    assert (two.everything_of(FUNKY), two.everything_of(OTHER)) == before
    assert not QUEUED and not Drive.used and not SHOPS[OTHER].calls


def test_a_page_can_ask_whether_its_workspace_is_still_open(two):  # noqa: F811
    assert client(OWNER, tab=TAGS[OTHER], opened=TAGS[OTHER]).get("/setup").status_code == 200
    moved = client(OWNER, tab=TAGS[OTHER], opened=TAGS[FUNKY]).get("/setup")
    assert (moved.status_code, moved.headers["x-refused"]) == (409, "other-open")
    assert client(OWNER, opened=TAGS[FUNKY]).get("/setup").status_code == 200  # a page as it loads has no tab yet
    # what the pages that refresh themselves ask, every few seconds
    for tab, opened, status in ((OTHER, OTHER, 200), (OTHER, FUNKY, 409)):
        assert client(OWNER, tab=TAGS[tab], opened=TAGS[opened]).get("/me").status_code == status
    assert client(MEMBER, tab=TAGS[FUNKY]).get("/me").status_code == 409  # signed in as someone else since


# --- the platform admin's page ---------------------------------------------------------------------------------------


def test_the_admins_page_lists_every_workspace(two):  # noqa: F811
    listed = client(OWNER).get("/admin/workspaces").json()["workspaces"]
    assert [(w["name"], w["tag"], w["members"], w["photos"], w["approved"], w["products"]) for w in listed] == [
        ("Funky Designs", TAGS[FUNKY], [], 7, 5, 4),
        ("Secret Shop", TAGS[OTHER], [MEMBER], 5, 3, 3),
    ]
    assert all(w["drive"] and w["output"] and w["library"] and w["shopify"] and not w["paused"] for w in listed)
    ids = two.internal_ids() | {FUNKY, OTHER}
    assert not [n for w in listed for k, n in w.items() if type(n) is int and n in ids and k in ("id", "workspace")]


def test_a_workspace_is_made_and_renamed(two):  # noqa: F811
    boss = client(OWNER)
    made = boss.post("/admin/workspaces", json={"name": "  Third   Shop "}).json()["workspaces"][-1]
    tag = made.pop("tag")
    assert len(tag) == 16 and made == {
        "name": "Third Shop",
        "paused": False,
        "members": [],
        **dict.fromkeys(("drive", "output", "library", "shopify"), False),
        **dict.fromkeys(("photos", "approved", "products", "spent_usd"), 0),
        "cap_usd": None,
        "guides": {"etsy": False, "shopify": False},
    }
    for name in ("third SHOP", "Funky Designs", "  "):
        assert boss.post("/admin/workspaces", json={"name": name}).status_code == 409
    assert boss.put(f"/admin/workspaces/{tag}", json={"name": "THIRD shop"}).status_code == 200  # its own, respelled
    assert boss.put(f"/admin/workspaces/{tag}", json={"name": "Secret Shop"}).status_code == 409
    assert boss.put("/admin/workspaces/nope", json={"name": "X"}).status_code == 404
    assert [w["name"] for w in boss.get("/admin/workspaces").json()["workspaces"]][-1] == "THIRD shop"
    assert history(3) == [("workspace.create", OWNER), ("workspace.rename", OWNER)]


def test_members_come_and_go(two):  # noqa: F811
    boss, new = client(OWNER), "New.Person@Gmail.com"

    def add(tag: str, email: str):
        return boss.post(f"/admin/workspaces/{tag}/members", json={"email": email})

    assert client(new).get("/me").status_code == 403
    assert add(TAGS[OTHER], f" {new} ").json()["workspaces"][1]["members"] == [MEMBER, new.lower()]
    assert client(new).get("/me").json()["workspace"]["name"] == "Secret Shop"
    assert add(TAGS[OTHER], new.upper()).json()["detail"].endswith("is already a member of this workspace")
    assert add(TAGS[FUNKY], new).json()["detail"].endswith("is already a member of Secret Shop")  # one at a time
    for wrong in ("", "someone", "a@b", "a b@c.com", "a@c.com,b@c.com"):
        assert add(TAGS[OTHER], wrong).status_code == 409, wrong
    gone = boss.delete(f"/admin/workspaces/{TAGS[OTHER]}/members/{new.lower()}")
    assert gone.json()["workspaces"][1]["members"] == [MEMBER]
    assert client(new, tab=TAGS[OTHER]).get("/mockups").headers["x-refused"] == "no-access"  # at the next click
    assert boss.delete(f"/admin/workspaces/{TAGS[OTHER]}/members/{new.lower()}").status_code == 404
    assert boss.delete(f"/admin/workspaces/{TAGS[FUNKY]}/members/{MEMBER}").status_code == 404  # another's
    assert add(TAGS[FUNKY], new).status_code == 200  # free to join another now
    assert client(new).get("/me").json()["workspace"]["name"] == "Funky Designs"
    with dbmod.every_workspace("admin") as db:
        assert len(db.scalars(select(User).where(User.email == new.lower())).all()) == 1


def test_what_an_admin_does_shows_as_admin(two):  # noqa: F811
    """On approvals, fixes, exclusions, products and connections, also from before; the history has the address."""
    boss = client(OWNER, tab=TAGS[OTHER], opened=TAGS[OTHER])
    boss.post("/mockups/1/approve"), boss.post("/mockups/2/size-ok"), boss.post("/mockups/5/exclude", json={})
    boss.post("/drive/oauth", json={"code": "c", "redirect_uri": "https://x"})
    made = call(boss, "POST /products", ROUTES["POST /products"], None).json()["id"]
    two.member.post("/mockups/4/approve")

    def shown() -> list:
        get = lambda path: two.member.get(path).json()  # noqa: E731
        by = [get("/mockups/1")["approved_by"], get("/mockups/2")["fixed_by"], get("/mockups/5")["excluded_by"]]
        return [*by, get(f"/products/{made}")["created_by"], get("/drive")["connected_by"]]

    assert shown() == ["Admin"] * 5
    assert two.member.get("/mockups/4").json()["approved_by"] == MEMBER
    assert {p["created_by"] for p in two.member.get("/products").json()["products"]} == {"Admin"}
    for path in ("/mockups/1", "/mockups/2", "/products", "/drive", "/shopify"):
        assert OWNER not in two.member.get(path).text
    assert ("mockup.approve", OWNER) in history() and ("drive.connect", OWNER) in history()
    # a member taken out since is still named, as one of the shop's own
    admin.remove_member(TAGS[OTHER], MEMBER, OWNER)
    assert boss.get("/mockups/4").json()["approved_by"] == MEMBER


# --- the library folder ----------------------------------------------------------------------------------------------


def files_of(*numbers: int, extra: tuple[str, ...] = ()) -> list[dict]:
    """The other shop's own rooms by number, as Drive lists them, and more photos by their paths."""
    mine = [photo(f"secret-file-{n}", f"For murals/secret-{n}.png") for n in numbers]
    return mine + [photo(f"more-{path}", path) for path in extra]


def test_the_first_library_folder(two):  # noqa: F811
    with dbmod.session(OTHER) as db:
        for m in db.scalars(select(Mockup)):
            db.delete(m)
        db.get(Workspace, OTHER).library_folder_id = None
    me = two.member
    assert me.get("/setup").json()["library"] is False
    assert me.post("/library/check").json()["detail"] == "pick a folder first"
    picked = me.post("/library/folder", json={"folder_id": "photos-folder"}).json()
    assert picked["folder"] is None and picked["new_folder"] == {"id": "photos-folder", "name": "picked"}
    assert picked["robot"] == Reader.email and picked["subfolders"] == ["For murals", "For patterns", "Universal"]
    Reader.unshared.add("photos-folder")
    said = me.post("/library/check")
    assert said.status_code == 409 and Reader.email in said.json()["detail"] and row().library_folder_id is None
    Reader.unshared.clear()
    inside = ("For Murals/a.png", "for patterns/deep/b.png", "Universal/c.png")
    Reader.files["photos-folder"] = files_of(extra=(*inside, "d.png", "Old/For murals/e.png"))
    Reader.files["photos-folder"].append(photo("doc", "For murals/notes.txt") | {"mimeType": "text/plain"})
    found = me.post("/library/check").json()
    assert found["photos"] == {"For murals": 1, "For patterns": 1, "Universal": 1} and found["outside"] == 2
    assert found["switched"] and found["folder"] == {"id": "photos-folder", "name": "photos-folder name"}
    ws = row()
    assert (ws.library_folder_id, ws.library_folder_name, ws.new_folder_id) == (
        "photos-folder",
        *("photos-folder name", None),
    )
    assert [(j.function, j.workspace) for j in QUEUED] == [("worker.jobs.sync_drive", OTHER)]
    QUEUED.clear()
    jobs.sync_drive(workspace=OTHER)
    assert {m["name"] for m in me.get("/mockups").json()["mockups"]} == set(inside)  # those outside aren't offered
    again = me.post("/library/check").json()  # checking the library itself changes nothing
    assert (again["waiting"], again["switched"], again["leaving"]) == (False, False, 0)


def test_changing_the_library_folder_asks_first(two):  # noqa: F811
    me = two.member
    Reader.files["new-folder"] = files_of(1, 3, extra=("For patterns/x.png",))
    me.post("/library/folder", json={"folder_id": "new-folder"})
    assert row().library_folder_id == "secret-library"
    found = me.post("/library/check").json()
    assert (found["prepared"], found["leaving"], found["waiting"], found["switched"]) == (5, 3, True, False)
    assert row().library_folder_id == "secret-library" and not QUEUED  # nothing yet, and nothing deleted
    assert me.get("/mockups").json()["counts"]["all"] == 5

    def confirm(folder: str, leaving: int):
        return me.post("/library/confirm", json={"folder_id": folder, "leaving": leaving})

    assert confirm("another-folder", 3).status_code == 409
    Reader.files["new-folder"] = files_of(1)  # one was moved out since the check
    assert confirm("new-folder", 3).json()["detail"].startswith("the folder has changed since")
    Reader.files["new-folder"] = [photo("z", "elsewhere/z.png")]
    assert "no photos in its" in confirm("new-folder", 5).json()["detail"]
    assert row().library_folder_id == "secret-library" and not QUEUED
    Reader.files["new-folder"] = files_of(1, 3)
    assert confirm("new-folder", 3).json()["switched"]
    assert (row().library_folder_id, row().new_folder_id) == ("new-folder", None)
    assert [(j.function, j.workspace) for j in QUEUED] == [("worker.jobs.sync_drive", OTHER)]
    jobs.sync_drive(workspace=OTHER)
    assert sorted(m["id"] for m in me.get("/mockups").json()["mockups"]) == [1, 3]
    assert ("library.switch", MEMBER) in history()


def test_a_picked_folder_can_be_forgotten(two):  # noqa: F811
    two.member.post("/library/folder", json={"folder_id": "new-folder"})
    assert two.member.delete("/library/folder").json()["new_folder"] is None
    assert row().library_folder_id == "secret-library" and row().new_folder_id is None


def test_only_a_folder_ones_own_account_picked(two):  # noqa: F811
    """A folder typed in by its ID, such as another shop's, is refused: this Drive connection doesn't see it."""
    Drive.unseen.add("funky-library")
    pick = lambda folder: two.member.post("/library/folder", json={"folder_id": folder})  # noqa: E731
    refused = pick("funky-library")
    assert refused.status_code == 409 and "can't see that folder" in refused.json()["detail"]
    assert row().new_folder_id is None and not Reader.listed  # the robot account, which does see it, wasn't asked
    Drive.read_only.add("shared-folder")  # shared with the shop to look at only: fine for a library
    assert pick("shared-folder").status_code == 200
    assert two.member.post("/drive/folder", json={"folder_id": "shared-folder"}).status_code == 409
    # the folder products are saved to is never the library, nor the other way round
    assert "saved" in pick("secret-output").json()["detail"] and pick("secret-library").status_code == 409
    for folder in ("secret-library", "shared-folder"):
        assert "library folder" in two.member.post("/drive/folder", json={"folder_id": folder}).json()["detail"]
    two.member.delete("/drive")
    assert pick("some-folder").json()["detail"] == "connect Drive first"


def test_a_sync_under_way_leaves_a_library_switched_meanwhile(two, monkeypatch):  # noqa: F811
    listing = Reader.list_files

    def slow(self, folder):
        change(library_folder_id="new-folder")  # confirmed while Drive answers
        return listing(self, folder)

    monkeypatch.setattr(Reader, "list_files", slow)
    before = two.member.get("/mockups").json()["counts"]
    assert jobs.sync_drive(workspace=OTHER) == {} and two.member.get("/mockups").json()["counts"] == before


def test_photos_outside_the_subfolders_arent_taken_in(two):  # noqa: F811
    """They'd cost money to prepare and never be picked. A prepared room moved out stays, one not prepared goes."""
    with dbmod.session(OTHER) as db:
        by = {m.number: m for m in db.scalars(select(Mockup))}
        by[4].state, by[4].template_dir = "new", None
        moved = [photo("secret-file-1", "secret-1.png"), photo("secret-file-4", "secret-4.png")]
        r = sync_listing(db, files_of(2, 3, 5, extra=("e.png", "Old/f.png")) + moved, auto_prepare=True)
        left = sorted(m.number for m in db.scalars(select(Mockup)))
    assert (r.listed, r.outside, r.new, r.removed) == (7, 4, 0, 1) and left == [1, 2, 3, 5]
    assert set(r.to_prepare.values()) <= {2, 3, 5}  # their md5 is new here; never room 1, though it changed too


def test_the_folder_check_says_when_drive_is_down(two, monkeypatch):  # noqa: F811
    import httpx

    def broken(self, folder):
        raise httpx.ConnectError("no route")

    monkeypatch.setattr(Reader, "folder", broken)
    answer = two.member.post("/library/check")
    assert answer.status_code == 409 and "didn't answer" in answer.json()["detail"]
    monkeypatch.setattr(main, "load_service_account", lambda s: (_ for _ in ()).throw(FileNotFoundError("x")))
    assert two.member.post("/library/check").status_code == 503


# --- review designs --------------------------------------------------------------------------------------------------


def test_review_designs(two, monkeypatch):  # noqa: F811
    me, image = two.member, {"w": TAGS[OTHER]}
    seen = me.get("/review-designs").json()
    assert [d["name"] for d in seen["mural"]] == ["secret.png"] and seen["pattern"] == [] and seen["tag"] == TAGS[OTHER]

    def add(kind: str, name: str, data: bytes = DESIGN):
        return me.post(f"/review-designs/{kind}", params={"filename": name}, content=data)

    names = [d["name"] for d in add("pattern", "../../Blue leaves?.PNG").json()["pattern"]]
    assert names == ["Blue leaves.png"]
    assert [d["name"] for d in add("pattern", "blue LEAVES.png").json()["pattern"]] == [
        "Blue leaves.png",
        "blue LEAVES (2).png",
    ]
    home = two.data_dir / "workspaces" / str(OTHER) / "review_designs"
    assert sorted(p.name for p in (home / "pattern").iterdir()) == ["Blue leaves.png", "blue LEAVES (2).png"]
    for name, data in (("x.gif", DESIGN), ("x.png", b"not an image")):
        assert add("mural", name, data).status_code == 409
    small = me.get("/review-designs/pattern/Blue leaves.png", params=image)
    assert small.status_code == 200 and "immutable" in small.headers["cache-control"]
    assert max(cv2.imdecode(np.frombuffer(small.content, np.uint8), cv2.IMREAD_COLOR).shape) == 640
    assert me.get("/review-designs/pattern/Blue leaves.png", params={"w": TAGS[FUNKY]}).status_code == 404
    for name in ("funky.png", "..%2Fmural%2Fsecret.png", ".thumb-Blue leaves.png.jpg"):
        assert me.get(f"/review-designs/pattern/{name}", params=image).status_code == 404
    assert me.request("DELETE", "/review-designs/pattern/Blue leaves.png").json()["pattern"][0]["name"] == (
        "blue LEAVES (2).png"
    )
    assert [p.name for p in (home / "pattern").iterdir()] == ["blue LEAVES (2).png"]  # its thumbnail too
    assert me.request("DELETE", "/review-designs/pattern/Blue leaves.png").status_code == 404
    monkeypatch.setattr("api.review_designs.MOST", 1)
    assert add("pattern", "more.png").json()["detail"] == "there are 1 already: remove one first"


def test_a_review_design_is_read_like_an_uploaded_one(tmp_path, monkeypatch):
    """See-through, 16-bit and turned files came out black, white or on their side on the library cards."""
    (tmp_path / "w").mkdir()
    grey = np.full((40, 80, 4), 90, np.uint8)
    grey[..., 3] = 0  # all of it see-through: white, as a browser shows it
    clear = tmp_path / "w" / "clear.png"
    clear.write_bytes(cv2.imencode(".png", grey.astype(np.uint16) * 257)[1].tobytes())
    turned = tmp_path / "w" / "turned.jpg"
    exif = Image.Exif()
    exif[0x0112] = 6
    Image.new("RGB", (80, 40)).save(turned, exif=exif)
    seen = []

    class Rendered:
        image = np.zeros((4, 4, 3), np.uint8)

    monkeypatch.setattr(library, "render", lambda plate, tpl, design, kind: seen.append(design) or Rendered)
    monkeypatch.setattr(library.qa, "check", lambda *a: {"ok": True})
    prepared = type("P", (), {"plate": None, "template": None})
    library._review_renders(tmp_path, prepared, {"pattern": [clear], "mural": [turned]}, 1)
    assert seen[0].dtype == np.uint8 and seen[0].min() == 255 and seen[1].shape[:2] == (80, 40)


# --- names, and what a shop's drafts claim --------------------------------------------------------------------------


def test_each_shop_has_its_names(two):  # noqa: F811
    assert two.member.get("/products/1").json()["shops"] == {"etsy": "", "shopify": ""}
    kept = two.member.put("/settings", json={"etsy_shop_name": "Secret Walls", "shopify_shop_name": ""}).json()
    assert (kept["etsy_shop_name"], kept["shopify_shop_name"]) == ("Secret Walls", "")
    assert two.member.get("/products/1").json()["shops"] == {"etsy": "Secret Walls", "shopify": ""}
    funkys = {"etsy": "Lotus Wallpapers", "shopify": "Funky Designs"}
    assert two.admin.get("/products/1").json()["shops"] == funkys


def saved_draft(two, ws: int) -> tuple[dict, dict]:  # noqa: F811
    """The draft a Save of the shop's product 1 makes, and the texts of its images by key."""
    who, shop = (two.admin if ws == FUNKY else two.member), SHOPS[ws]
    who.post("/products/1/approve-all")
    who.post("/products/1/save")
    run_queued()
    p = who.get("/products/1").json()
    assert (p["status"], p["error"]) == ("saved", None)
    with dbmod.session(ws) as db:
        media = dbmod.by_number(db, Product, 1).shopify_json["media"]
    return shop.drafts()[0], {k: shop.files[m]["alt"] for k, m in media.items()}


FIELDS = {"methods": "wallpaper-application-method", "materials": "material", "sustainability": "sustainability"}


def claimed(shop, draft: dict) -> dict[str, list[str]]:
    said = {}
    for name, key in FIELDS.items():
        if ids := draft["metafields"].get(("shopify", key)):
            said[name] = [shop.entries[f"shopify--{key}"][i] for i in json.loads(ids)]
    return said


def test_a_shop_that_set_nothing_claims_nothing(two):  # noqa: F811
    """Funky's methods, "Responsibly sourced", 999 in stock and its tags were on every shop's drafts."""
    shop = SHOPS[OTHER]
    for levels in shop.levels.values():
        levels.update(dict.fromkeys(levels, 7))
    assert two.member.get("/shopify/claims").json() == {
        "set": False,
        "methods": [],
        "materials": [],
        "sustainability": [],
        "meta_ending": "",
        "stock": None,
        "tags": [],
        "tags_not_kids": [],
        "guide_alt": "",
        "spelling": None,
    }
    shop.products[shop.mural]["descriptionHtml"] += "<div>The colour of our mould-free paper</div>"
    draft, alts = saved_draft(two, OTHER)
    assert claimed(shop, draft) == {}  # the model product's own are taken off its copy too
    assert draft["seo"]["description"] == good_answer()["meta_sentence"]
    assert sorted(draft["tags"]) == ["Abstract", "Bathroom", "Blue", "Mural", "Red", "Wallpaper"]
    assert not shop.done("SetStock") and {shop.levels[v["item"]].popitem()[1] for v in draft["variants"]} == {7}
    assert {v["sku"] for v in draft["variants"]} == {"secret-1"}
    assert "The colour of our mould-free paper" in draft["descriptionHtml"]  # its own words, spelled as it has them
    assert "guide" not in alts or alts["guide"] == "How to measure your wall for wallpaper"


def test_each_shops_drafts_claim_what_it_set(two):  # noqa: F811
    mine = {
        "methods": ["Traditional"],
        "materials": ["paper", " Paper ", "Silk"],  # once; one the store hasn't is left out
        "sustainability": [],
        "meta_ending": "Paste the wall, hang and trim",
        "stock": 12,
        "tags": ["Art", "Gold"],
        "tags_not_kids": ["Office", "art"],
        "guide_alt": "Measuring a wall",
        "spelling": "uk",
    }
    kept = two.member.put("/shopify/claims", json=mine).json()
    assert kept["set"] and kept["materials"] == ["paper", "Silk"] and kept["tags_not_kids"] == ["Office"]
    assert kept["meta_ending"] == "Paste the wall, hang and trim."
    SHOPS[OTHER].tags.append("Art")
    SHOPS[OTHER].products[SHOPS[OTHER].mural]["descriptionHtml"] += "<div>Gray color</div>"
    entries = SHOPS[OTHER].entries["shopify--material"]
    entries[next(k for k, v in entries.items() if v == "Paper")] = "paper"
    draft, _ = saved_draft(two, OTHER)
    assert claimed(SHOPS[OTHER], draft) == {"methods": ["Traditional"], "materials": ["paper"]}
    assert draft["seo"]["description"] == f"{good_answer()['meta_sentence']} Paste the wall, hang and trim."
    assert {"Art", "Office"} <= set(draft["tags"]) and "Gold" not in draft["tags"]  # the store has no such tag
    assert not {"New", "Peel and Stick", "Pre-pasted", "Bedroom", "Livingroom"} & set(draft["tags"])
    assert {SHOPS[OTHER].levels[v["item"]].popitem()[1] for v in draft["variants"]} == {12}
    assert "Grey colour" in draft["descriptionHtml"]
    # and Funky's are what they always were
    funkys, alts = saved_draft(two, FUNKY)
    assert claimed(SHOPS[FUNKY], funkys)["sustainability"] == ["Responsibly sourced"]
    assert funkys["seo"]["description"].endswith(" Peel and stick, pre-pasted, vinyl or traditional.")
    assert {"New", "Peel and Stick", "Pre-pasted", "Bedroom", "Livingroom", "Office"} <= set(funkys["tags"])
    assert {SHOPS[FUNKY].levels[v["item"]].popitem()[1] for v in funkys["variants"]} == {999}
    assert alts["guide"].startswith("How to measure your wall for wallpaper: standard, multiple and sloped walls")


def test_a_claim_the_store_has_no_entry_for_is_left_out(two):  # noqa: F811
    """With none of a field's in the store, the copy kept the model product's, which the shop hadn't claimed."""
    shop = SHOPS[OTHER]
    assert {("shopify", FIELDS[k]) for k in ("methods", "materials")} <= set(shop.products[shop.mural]["metafields"])
    two.member.put("/shopify/claims", json={"methods": ["Magnetic"], "materials": ["Silk"], "spelling": "us"})
    draft, _ = saved_draft(two, OTHER)
    assert claimed(shop, draft) == {}


def test_claims_are_those_set_at_save(two):  # noqa: F811
    """A text written before a claim was taken back doesn't carry it to the draft."""
    claims = {"meta_ending": "Peel and stick.", "tags": ["New"], "spelling": "us"}
    two.member.put("/shopify/claims", json=claims)
    jobs.write_text(two.id(Product, 1), workspace=OTHER)
    two.member.put("/shopify/claims", json={"spelling": "us"})
    draft, _ = saved_draft(two, OTHER)
    assert "eel and stick" not in draft["seo"]["description"] and "New" not in draft["tags"]


def test_a_text_from_before_keeps_its_ending():
    old = {"seo_description": "Blue waves. Peel and stick, pre-pasted, vinyl or traditional."}
    assert seo_description(old, Claims(meta_ending="Paste the wall.")) == old["seo_description"]
    new = {"meta_sentence": "Blue waves."}
    assert [seo_description(new, Claims(meta_ending=e)) for e in ("Paste.", "")] == [
        "Blue waves. Paste.",
        "Blue waves.",
    ]


@pytest.mark.parametrize(
    ("wrong", "said"),
    [
        ({"meta_ending": "x" * 50}, "can have 49 characters"),
        ({"guide_alt": "x" * 126}, "can have 125 characters"),
        ({"stock": -1}, "between 0"),
        ({"tags": [str(n) for n in range(31)]}, "at most 30"),
        ({"materials": ["x" * 101]}, "too long"),
    ],
)
def test_claims_that_cant_be_kept(two, wrong, said):  # noqa: F811
    answer = two.member.put("/shopify/claims", json={"spelling": "us"} | wrong)
    assert answer.status_code == 409 and said in answer.json()["detail"]
    with dbmod.session(OTHER) as db:
        assert dbmod.setting_row(db, shopify_claims.KEY) is None


def test_the_store_says_what_can_be_claimed(two):  # noqa: F811
    lists = two.member.get("/shopify/lists").json()
    assert set(lists) == {"methods", "materials", "sustainability", "tags"} and "Vinyl" in lists["materials"]
    assert not SHOPS[FUNKY].calls and SHOPS[OTHER].calls
    two.member.delete("/shopify")
    assert two.member.get("/shopify/lists").status_code == 409


def test_a_shops_text_never_says_its_name(two):  # noqa: F811
    names = {}
    for ws in (FUNKY, OTHER):
        with dbmod.session(ws) as db:
            names[ws] = shopify_draft.facts_of(db, dbmod.by_number(db, Product, 1))["names"]
    assert names == {FUNKY: ["Funky Designs", "Lotus Wallpapers", "funky shop"], OTHER: ["Secret Shop", "secret shop"]}
    said = shopify_claims.said_name
    assert said(["Funky Designs"], "from FUNKYDESIGNS today") == "FUNKYDESIGNS" and not said(["Funky Designs"], "funky")
    assert said(["Bloom"], "Made by Bloom.") == "Bloom" and not said(["Bloom", "Mural"], "in full bloom, a Mural")
    assert said(["O'Neil & Co"], "by O'Neil & Co") and not said(["", "&"], "a & b")
