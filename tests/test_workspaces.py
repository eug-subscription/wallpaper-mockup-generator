"""Two workspaces side by side (WORKSPACES_PLAN.md, "How the separation holds"): Funky's, and another shop's whose
member must never see, change or learn of anything of Funky's, nor Funky of theirs.

Every API route and every background job has its line here (`ROUTES`, `JOBS`), and a new one without a line fails.
Records' numbers start at 1 in both, and never equal their internal ids: on the live app Funky's are the same, so an
internal id that leaked wouldn't show there."""

import hashlib
import json
import re
import shutil
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np
import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from rq.results import Result
from sqlalchemy import delete, event, func, insert, select, text, update

from api import admin, alerts, library_folder, main, products, queue, shopify_connection, workspaces
from api import db as dbmod
from api import shopify as shopify_mod
from api.drive_write import DriveWriteError
from api.main import app
from api.models import (
    AICall,
    Alert,
    AuditLog,
    DriveConnection,
    Mockup,
    Numbered,
    Owned,
    Product,
    Render,
    Setting,
    ShopifyConnection,
    User,
    Workspace,
    now,
)
from api.settings import get_settings
from api.shopify import Shopify
from api.storage import without_folders
from engine.imaging import content_hash
from engine.prep.record import Record, RecordedAI
from tests.database import OWNER
from tests.fake_shopify import FakeShop
from tests.test_alerts import KILLED, TRACE, fake_rq, job
from tests.test_library import TOKEN, env  # noqa: F401 - a fixture
from tests.test_products import FakeAI, H, W, design_png, room, synthetic_room
from tests.test_shopify_text import good_answer
from worker import jobs

FUNKY, OTHER = 1, 2
MEMBER = "member@secret.example"
STORES = {FUNKY: "funky-store.myshopify.com", OTHER: "fake-shop.myshopify.com"}
TAGS = {FUNKY: "funkytag", OTHER: "othertag"}
ROOMS = {FUNKY: 7, OTHER: 5}  # numbers 6 and 7 are only Funky's
# what each room is for: a plain one, one with only its size to confirm, one whose blank wall is to be checked
SIZE_ROOM, CHECK_ROOM = 2, 3


def owned() -> list[type]:
    return [m.class_ for m in Workspace.registry.mappers if issubclass(m.class_, Owned)]


# --- the two shops ---------------------------------------------------------------------------------------------------


def first_id(ws: int) -> int:
    return 100_000 * (6 + ws)  # internal ids far from the numbers


def products_of(ws: int) -> dict[int, str]:
    """Its products' internal ids and what state each is in: number 4 is only Funky's."""
    states = ("review", "failed", "saved", *(["review"] * (ws == FUNKY)))
    return {first_id(ws) + 11 + k: state for k, state in enumerate(states)}


def room_of(ws: int, slot: int) -> int:
    return first_id(ws) + (1 if slot == 1 else 4)


@pytest.fixture(scope="module")
def built(tmp_path_factory) -> SimpleNamespace:
    """Both shops' files, made once and copied for each test, and what their slots' previews came out as."""
    root, slots = tmp_path_factory.mktemp("built"), {}
    workspaces.bring_funkys_files(root)
    guides = root / "workspaces" / str(OTHER) / "guides"
    guides.mkdir(parents=True)
    (guides / "etsy.png").write_bytes((root / "workspaces" / "1" / "guides" / "etsy.png").read_bytes())
    for ws in (FUNKY, OTHER):
        murals = root / "workspaces" / str(ws) / "review_designs" / "mural"
        murals.mkdir(parents=True)
        (murals / f"{'funky' if ws == FUNKY else 'secret'}.png").write_bytes(DESIGN)
        for n in range(1, ROOMS[ws] + 1):
            directory = root / "mockups" / str(first_id(ws) + n)
            synthetic_room(directory, 200 - n)
            cv2.imwrite(str(directory / "thumb.jpg"), np.zeros((48, 64, 3), np.uint8))
        for pid, state in products_of(ws).items():
            for folder in ("designs", "renders"):
                (root / folder / str(pid)).mkdir(parents=True)
            (root / "designs" / str(pid) / "design.png").write_bytes(DESIGN)
            for slot in (1, 2, 3) if state == "review" else ():
                room_dir = root / "mockups" / str(room_of(ws, slot))
                out = slots[pid, slot] = products.preview(room_dir, READ, "mural", None, slot, {})
                cv2.imwrite(str(root / "renders" / str(pid) / f"{pid * 10 + slot}-v1.jpg"), out.pop("image"))
    return SimpleNamespace(root=root, slots=slots)


def furnish(ws: int, data_dir: Path, word: str, key: str, slots: dict) -> None:
    """A shop with rooms, a product in review with three slots, one saved and one whose picking failed, its own
    connections, settings, costs and errors. `word` is in every name, so a trace of it elsewhere shows."""
    first = first_id(ws)
    ready = {"state": "ready", "approved_at": now(), "approved_by": f"{word}@example.com", "prepared_at": now()}
    with dbmod.session(ws) as db:
        for n in range(1, ROOMS[ws] + 1):
            m = Mockup(
                id=first + n,
                drive_file_id=f"{word}-file-{n}",
                drive_md5=hashlib.md5(DESIGN).hexdigest(),  # what Reader downloads
                name=f"For murals/{word}-{n}.png",
                width=W,
                height=H,
                issues_json=[],
                descriptor_json={"room": room(summary=f"a {word} room"), "subjects": []},
                metrics_json={},
                template_dir=f"mockups/{first + n}",
                template_version=99,
                plate_kind="clean",
                error=f"FileNotFoundError: '{data_dir}/mockups/{first + n}/plate.png'",
                **ready,
            )
            if n in (SIZE_ROOM, CHECK_ROOM):
                m.state, m.approved_at = "needs_fix", None
                m.issues_json = ["ceiling_estimated"] if n == SIZE_ROOM else ["plate_changed_room"]
            db.add(m)
        for k, (pid, status) in enumerate(products_of(ws).items(), 1):
            p = Product(
                id=pid,
                sku=f"{word}-{k}",
                name=f"{word} waves",
                kind="mural",
                design_file=f"designs/{pid}/design.png",
                design_w=450,
                design_h=900,
                status=status,
                created_by=f"{word}@example.com",
                design_json={"subject": word},
            )
            db.add(p)
            db.flush()
            if status == "saved":
                p.drive_json = {"folder_id": f"{word}-folder", "folder_name": word}
                p.shopify_json = {
                    "store": STORES[ws],
                    "product_id": "gid://shopify/Product/1",
                    "done": True,
                    "text": good_answer() | {"title": f"{word} title"},
                }
            if status != "review":
                continue
            for slot in (1, 2, 3):
                r = Render(
                    id=pid * 10 + slot,
                    product_id=pid,
                    slot=slot,
                    need="wide",
                    label="Wide room",
                    mockup_id=room_of(ws, slot),
                    room_type="living",
                    alternatives_json=[first + 1, first + 4, first + 5],
                    status="done",
                    params_json=slots[pid, slot]["params"],
                    placement_json=slots[pid, slot]["placement"],
                    qa_json={"ok": True},
                )
                db.add(r)
                db.flush()
        db.add(Setting(key="pattern_repeat_in", value_json=20.0 + ws))
        db.add(
            DriveConnection(
                google_email=f"{word}-drive@example.com",
                refresh_token_enc=Fernet(key.encode()).encrypt(f"{word}-token".encode()).decode(),
                output_folder_id=f"{word}-output",
                output_folder_name=f"{word} output",
                connected_by=f"{word}@example.com",
            )
        )
        shop = SHOPS[ws]
        db.add(
            ShopifyConnection(
                store=STORES[ws],
                client_id=f"{word}-client",
                client_secret_enc=Fernet(key.encode()).encrypt(b"secret").decode(),
                shop_name=f"{word} shop",
                models_json={k: {"id": getattr(shop, k), "title": k} for k in ("mural", "pattern")},
                materials_json={"id": shop.materials, "name": "FunkyDesignsmaterials.jpg".replace("Funky", word)},
                connected_by=f"{word}@example.com",
            )
        )
        db.add(AuditLog(user_email=f"{word}@example.com", action="product.saved", entity="product", data_json={}))
        db.add(AICall(provider="kie", kind="image", model=f"{word}-model", cost_usd=ws, purpose="prepare"))
        for n in range(1, 3 + (ws == FUNKY)):
            a = alerts.record(db, ws, "job", f"job:{n}", f"{word} error {n}", word, f"/data/mockups/{first + n}")
            a.id = first + 50 + n  # still to be written with that id: record() flushed it, so it's moved
        db.flush()


SHOPS: dict[int, FakeShop] = {}
DESIGN = design_png()
READ = cv2.imdecode(np.frombuffer(DESIGN, np.uint8), cv2.IMREAD_COLOR)


class FakeQueue:
    """RQ, with its jobs kept instead of run. A job without its workspace fails the test."""

    def __init__(self, name: str, connection=None):
        self.name = name

    def enqueue(self, function: str, *args, workspace: int, meta: dict | None = None, **options):
        rqs = {"job_id", "job_timeout", "result_ttl", "failure_ttl", "on_failure", "description"}
        kwargs = {k: v for k, v in options.items() if k not in rqs}
        QUEUED.append(SimpleNamespace(function=function, args=args, workspace=workspace, meta=meta, kwargs=kwargs))
        done = SimpleNamespace(type=Result.Type.SUCCESSFUL, return_value={"listed": 1})
        return SimpleNamespace(latest_result=lambda: done)


QUEUED: list[SimpleNamespace] = []


def photo(file_id: str, path: str) -> dict:
    return {"id": file_id, "path": path, "md5Checksum": "1", "mimeType": "image/png"}


class Drive:
    """The writer on one connection, which it says it's on. It sees only the folders its Google account picked."""

    used: list[str] = []
    unseen: set[str] = set()
    read_only: set[str] = set()

    def __init__(self, conn: DriveConnection):
        self.used.append(conn.google_email)

    def access_token(self):
        return "token", 3600

    def folder(self, folder_id):
        if folder_id in self.unseen:
            raise DriveWriteError("Drive answered 404", 404)
        folder = {"id": folder_id, "name": "picked", "mimeType": "application/vnd.google-apps.folder"}
        return folder | {"capabilities": {"canAddChildren": folder_id not in self.read_only}}

    def child_names(self, parent):
        self.used.append(parent)
        return set()

    def create_folder(self, name, parent):
        return f"in-{parent}"

    def upload(self, name, parent, data, mime="image/jpeg"):
        return f"file-{name}"


class Reader:
    """The robot account: it lists the folder it's asked for. `files`: what's in each, else one new photo."""

    listed: list[str] = []
    files: dict[str, list[dict]] = {}
    unshared: set[str] = set()
    email = "robot@project.example"

    def __init__(self, _account):
        pass

    def folder(self, folder):
        return None if folder in self.unshared else {"id": folder, "name": f"{folder} name"}

    def list_files(self, folder):
        self.listed.append(folder)
        return self.files.get(folder, [photo("new", "For murals/new.png")])

    def download(self, file_id):
        return DESIGN


class Copy:
    """The chat model for the Shopify text and the alt texts."""

    def describe(self, image, prompt, schema, reasoning_effort=None):
        if "alt_tail" in schema["properties"]:
            return {"alt_tail": f"behind a sofa {len(prompt) % 7} in a living room"}
        return good_answer()

    def ask(self, prompt, schema, reasoning_effort=None):
        return {"alts": dict.fromkeys(schema["properties"]["alts"]["properties"], "Blue wave mural in a room.")}


@dataclass
class Two:
    data_dir: Path
    member: TestClient
    admin: TestClient
    providers: list[int] = field(default_factory=list)  # the workspaces whose saved answers were used

    def id(self, model: type[Numbered], number: int, ws: int = OTHER) -> int:
        with dbmod.session(ws) as db:
            return dbmod.by_number(db, model, number).id

    def everything_of(self, ws: int) -> dict:
        """The workspace's every record and file: the same before and after, nothing was touched."""
        with dbmod.every_workspace("admin") as db:
            rows = {
                m.__tablename__: sorted(map(repr, db.execute(select(m.__table__).where(m.workspace_id == ws))))
                for m in owned()
            }
            rows["workspaces"] = repr(db.execute(select(Workspace.__table__).where(Workspace.id == ws)).one())
            ids = {str(i) for m in (Mockup, Product) for i in db.scalars(select(m.id).where(m.workspace_id == ws))}
        files = {}
        for p in sorted(self.data_dir.rglob("*")):
            top, name, *_ = (*p.relative_to(self.data_dir).parts, "")
            if p.is_file() and (name in ids or (top == "workspaces" and name == str(ws))):
                files[str(p)] = (p.stat().st_size, p.stat().st_mtime_ns)
        return {"rows": rows, "files": files}

    def internal_ids(self) -> set[int]:
        with dbmod.every_workspace("admin") as db:
            numbered = [m for m in owned() if issubclass(m, Numbered)]
            return {i for m in numbered for i in db.scalars(select(m.id))}


@pytest.fixture
def two(env, built, monkeypatch):  # noqa: F811
    key = Fernet.generate_key().decode()
    for name, value in {"APP_ENCRYPTION_KEY": key, "KIE_API_KEY": "test", "FAL_KEY": "test"}.items():
        monkeypatch.setenv(name, value)
    get_settings.cache_clear()
    monkeypatch.setattr("api.costs.kie_balance", lambda: None)  # never ask the real kie.ai
    data_dir = env / "data"
    for kept in (QUEUED, Drive.used, Drive.unseen, Drive.read_only, Reader.listed, Reader.files, Reader.unshared):
        kept.clear()
    SHOPS.update({FUNKY: FakeShop(), OTHER: FakeShop()})
    guide = SHOPS[OTHER].files[SHOPS[OTHER].materials]
    guide |= {k: guide[k].replace("Funky", "") for k in ("name", "url")}
    shutil.copytree(built.root, data_dir)
    with dbmod.every_workspace("admin") as db:
        db.add(Workspace(name="Secret Shop", tag=TAGS[OTHER], library_folder_id="secret-library"))
        db.flush()
        db.add(User(workspace_id=OTHER, email=MEMBER))
    furnish(FUNKY, data_dir, "funky", key, built.slots)
    furnish(OTHER, data_dir, "secret", key, built.slots)  # later, so whatever took "the newest" would take the other's
    with dbmod.every_workspace("admin") as db:
        if db.bind.dialect.name == "postgresql":  # its ids carry on from ours, as SQLite's do
            for table in ("mockups", "products", "renders", "alerts"):
                db.execute(text(f"SELECT setval(pg_get_serial_sequence('{table}', 'id'), max(id)) FROM {table}"))

    monkeypatch.setattr(queue, "Queue", FakeQueue)
    monkeypatch.setattr(queue, "redis", lambda: SimpleNamespace(hdel=lambda *a: None))
    for module in (queue, jobs):
        monkeypatch.setattr(module, "job_status", lambda job_id: None)
    monkeypatch.setattr(queue, "settle_text", lambda product_id, sleep: None)
    monkeypatch.setattr(products, "writer_for", Drive)
    for module in (jobs, main):
        monkeypatch.setattr(module, "DriveReader", Reader)
    for module in (jobs, main, library_folder):
        monkeypatch.setattr(module, "load_service_account", lambda s: {"client_email": Reader.email})
    monkeypatch.setattr(
        main, "exchange_code", lambda *a: {"refresh_token": "t", "email": "new@secret.example", "access_token": "a"}
    )
    monkeypatch.setattr("api.shopify_draft.POLL", 0)
    monkeypatch.setattr(shopify_mod, "http_client", lambda: SHOPS[OTHER].client())  # what Settings › Shopify reaches
    shop_of = {store: SHOPS[ws] for ws, store in STORES.items()}
    monkeypatch.setattr(
        shopify_connection,
        "client_for",
        lambda conn: Shopify(conn.store, "cid", "secret", client=shop_of[conn.store].client(), sleep=lambda s: None),
    )

    t = Two(data_dir, client(MEMBER, tab=TAGS[OTHER]), client(OWNER, tab=TAGS[FUNKY], opened=TAGS[FUNKY]))

    def paid(answers: Callable, ws: int, meter: Callable):
        """A provider that records which workspace's it is, and one paid call."""
        t.providers.append(ws)
        meter({"provider": "kie", "kind": "chat", "model": "m", "credits": 0.2, "usd": 0.001})
        return answers()

    for module in (jobs, main.choose):
        monkeypatch.setattr(module, "ai_provider", lambda ws, meter: paid(FakeAI, ws, meter))
    monkeypatch.setattr(jobs, "copy_provider", lambda ws, meter, allow=None: paid(Copy, ws, meter))
    return t


def client(email: str, tab: str = "", opened: str = "") -> TestClient:
    """The web app for someone signed in: from a page opened in workspace `tab`, with `opened` open (an admin's)."""
    who = {"Authorization": f"Bearer {TOKEN}", "X-User-Email": email, "X-Tab": tab, "X-Workspace": opened}
    return TestClient(app, headers=who)


def leaks(answer, internal: set[int], theirs: str) -> list[str]:
    """What an answer says that it shouldn't: an internal id, on its own or in a text, or the other shop's word."""
    body = answer.text if hasattr(answer, "text") else json.dumps(answer)
    found = [f"internal id {n}" for n in map(int, re.findall(r"(?<!\d)\d+(?!\d)", body)) if n in internal]
    return found + ([f"“{theirs}”"] if theirs in body.lower() else [])


# --- every API route -------------------------------------------------------------------------------------------------


@dataclass
class Route:
    """How the other shop's member calls a route: the number of one of its own records, and one only Funky has."""

    own: int | None = None
    funkys: int | None = None
    body: dict | None = None
    query: dict = field(default_factory=dict)
    path: dict = field(default_factory=dict)  # the rest of the path's parameters
    admins: bool = False  # the platform admin's: for a member, there's no such route
    status: int = 200
    content: bytes | None = None


MOCKUP = {"own": 1, "funkys": 7}
PRODUCT = {"own": 1, "funkys": 4}
RENDER = {"own": 2, "funkys": 5}
IMAGE = {"query": {"w": TAGS[OTHER]}}
MODELS = {"mural_model": "EV181", "pattern_model": "EV164", "materials": "Designsmaterials.jpg"}
ROUTES = {
    "GET /health": Route(),
    "GET /me": Route(),
    "GET /setup": Route(),
    "GET /mockups": Route(),
    "GET /mockups/{number}": Route(**MOCKUP),
    "GET /mockups/{number}/files/{name}": Route(**MOCKUP, **IMAGE, path={"name": "thumb.jpg"}),
    "POST /mockups/{number}/approve": Route(**MOCKUP),
    "POST /mockups/{number}/size-ok": Route(own=SIZE_ROOM, funkys=7),
    "POST /mockups/{number}/room-ok": Route(own=CHECK_ROOM, funkys=7),
    "POST /mockups/{number}/exclude": Route(**MOCKUP, body={"reason": "not ours"}),
    "POST /mockups/{number}/prepare": Route(**MOCKUP),
    "POST /mockups/{number}/fix": Route(**MOCKUP, body={"ceiling_in": 100}),
    "POST /mockups/prepare": Route(body={"ids": [1, 7]}),
    "POST /mockups/sync": Route(),
    "GET /settings": Route(),
    "PUT /settings": Route(body={"auto_prepare": True, "pattern_repeat_in": 30}),
    "POST /choose": Route(body={"kind": "mural", "image": "DESIGN"}),
    "GET /about": Route(),
    "GET /library/gaps": Route(),
    "GET /costs": Route(query={"period": "all"}),
    "GET /alerts": Route(),
    "POST /alerts/seen": Route(body={"ids": [1, 2, 3, -1]}),
    "POST /alerts": Route(body={"key": "/x:E", "title": "Page error"}),
    "POST /products": Route(query={"kind": "mural", "sku": "N1", "name": "New", "filename": "n.png"}, content=DESIGN),
    "GET /products": Route(),
    "GET /products/{number}": Route(**PRODUCT),
    "GET /products/{number}/files/{name}": Route(**PRODUCT, **IMAGE, path={"name": "1-v1.jpg"}),
    "GET /products/{number}/design": Route(**PRODUCT, **IMAGE),
    "GET /products/{number}/thumb": Route(**PRODUCT, **IMAGE),
    "GET /products/{number}/guide/{platform}": Route(**PRODUCT, **IMAGE, path={"platform": "etsy"}),
    "POST /products/{number}/approve-all": Route(**PRODUCT),
    "POST /products/{number}/rename": Route(**PRODUCT, body={"sku": "S9", "name": "Renamed"}),
    "POST /products/{number}/retry": Route(own=2, funkys=4),
    "POST /products/{number}/save": Route(own=1, funkys=4, status=409),  # nothing approved: test_a_save covers it
    "POST /products/{number}/shopify/look": Route(own=3, funkys=4),
    "POST /renders/{number}/decision": Route(**RENDER, body={"decision": "approved"}),
    "POST /renders/{number}/swap": Route(**RENDER, body={"mockup_id": 5}),
    "GET /renders/{number}/choices": Route(**RENDER, query={"all": True}),
    "POST /renders/{number}/try": Route(**RENDER, body={"mockup_ids": [5]}),
    "POST /renders/{number}/adjust": Route(**RENDER, body={"crop": {"platform": "shopify", "x": 0.01, "y": 0.0}}),
    "POST /renders/{number}/full": Route(**RENDER),
    "GET /drive": Route(),
    "POST /drive/oauth": Route(body={"code": "c", "redirect_uri": "https://x"}),
    "POST /drive/token": Route(),
    "POST /drive/folder": Route(body={"folder_id": "picked-folder"}),
    "DELETE /drive": Route(),
    "GET /shopify": Route(),
    "PUT /shopify": Route(body={"store": STORES[OTHER], "client_id": "cid", "client_secret": "secret"} | MODELS),
    "POST /shopify/check": Route(),
    "DELETE /shopify": Route(),
    "GET /shopify/claims": Route(),
    "PUT /shopify/claims": Route(body={"materials": ["Paper"], "stock": 5, "tags": ["Art"], "spelling": "uk"}),
    "GET /shopify/lists": Route(),
    "GET /library/folder": Route(),
    "POST /library/folder": Route(body={"folder_id": "picked-folder"}),
    "DELETE /library/folder": Route(),
    "POST /library/check": Route(),
    "POST /library/confirm": Route(body={"folder_id": "none-waits", "leaving": 0}, status=409),  # its own tests below
    "GET /review-designs": Route(),
    "POST /review-designs/{kind}": Route(path={"kind": "mural"}, query={"filename": "new.png"}, content=DESIGN),
    "GET /review-designs/{kind}/{name}": Route(path={"kind": "mural", "name": "secret.png"}, **IMAGE),
    "DELETE /review-designs/{kind}/{name}": Route(path={"kind": "mural", "name": "secret.png"}),
    "GET /admin/workspaces": Route(admins=True),
    "GET /admin/costs": Route(admins=True, query={"period": "all"}),
    "GET /admin/errors": Route(admins=True),
    "POST /admin/errors/seen": Route(admins=True, body={"ids": [-1, 1]}),
    "GET /admin/server": Route(admins=True),
    "POST /admin/cache/clear": Route(admins=True),  # its job, which is no workspace's: tests/test_saved_twice.py
    "PUT /admin/workspaces/{tag}/cap": Route(admins=True, path={"tag": TAGS[OTHER]}, body={"usd": None}),
    "PUT /admin/workspaces/{tag}/pause": Route(admins=True, path={"tag": TAGS[FUNKY]}, body={"paused": True}),
    "PUT /admin/workspaces/{tag}/guides/{platform}": Route(
        admins=True, path={"tag": TAGS[OTHER], "platform": "shopify"}, content=DESIGN
    ),
    "DELETE /admin/workspaces/{tag}/guides/{platform}": Route(
        admins=True, path={"tag": TAGS[OTHER], "platform": "etsy"}
    ),
    "POST /admin/workspaces": Route(admins=True, body={"name": "Mine"}),
    "PUT /admin/workspaces/{tag}": Route(admins=True, path={"tag": TAGS[OTHER]}, body={"name": "Mine"}),
    "POST /admin/workspaces/{tag}/members": Route(
        admins=True, path={"tag": TAGS[FUNKY]}, body={"email": "me@secret.example"}
    ),
    "DELETE /admin/workspaces/{tag}/members/{email}": Route(
        admins=True, path={"tag": TAGS[FUNKY], "email": "shop@funky.example"}
    ),
}


def call(client: TestClient, name: str, r: Route, number: int | None):
    import base64

    method, path = name.split(" ")
    body = r.body
    if body and body.get("image") == "DESIGN":
        body = body | {"image": base64.b64encode(DESIGN).decode()}
    url = path.format(number=number, **r.path)
    return client.request(method, url, params=r.query, **({"content": r.content} if r.content else {"json": body}))


def test_every_route_is_tested_here():
    routers = main.router, main.anywhere, main.no_one
    routes = {f"{m} {r.path}" for router in routers for r in router.routes for m in r.methods - {"HEAD"}}
    assert routes | {"GET /health"} == set(ROUTES)


@pytest.mark.parametrize("name", ROUTES)
def test_a_route_stays_in_its_workspace(two, name):
    r = ROUTES[name]
    before, internal, mine = two.everything_of(FUNKY), two.internal_ids(), two.everything_of(OTHER)
    if r.funkys:  # one only Funky has is answered just as one no one ever had, and nothing comes of it
        theirs, nobodys = call(two.member, name, r, r.funkys), call(two.member, name, r, 999)
        assert theirs.status_code == 404 and (theirs.status_code, theirs.text) == (nobodys.status_code, nobodys.text)
        assert not QUEUED
    answer = call(two.member, name, r, r.own)
    if r.admins:  # as an address that no route has, and nothing comes of it
        nowhere = two.member.get("/no/such/page")
        assert (answer.status_code, answer.text) == (404, nowhere.text)
        assert (two.everything_of(FUNKY), two.everything_of(OTHER)) == (before, mine)
        return
    assert answer.status_code == r.status, answer.text
    if answer.headers["content-type"] == "application/json":
        assert not leaks(answer, internal | two.internal_ids(), "funky")
    assert two.everything_of(FUNKY) == before
    assert {j.workspace for j in QUEUED} <= {OTHER}
    assert not {who for who in Drive.used if "funky" in who} and not SHOPS[FUNKY].calls


# a platform admin can open any workspace, so these name them all
OF_ALL = {"GET /me", *(n for n, r in ROUTES.items() if r.admins)}
SAY_NO_NAME = ("GET /about", "GET /library/gaps", "GET /setup", "GET /shopify/claims", "GET /shopify/lists")


@pytest.mark.parametrize("name", [n for n in ROUTES if n.startswith("GET") and n != "GET /health" and n not in OF_ALL])
def test_funky_never_reads_the_others(two, name):
    r = ROUTES[name]
    query = r.query | ({"w": TAGS[FUNKY]} if "w" in r.query else {})
    path = r.path | ({"name": "funky.png"} if r.path.get("name") == "secret.png" else {})
    answer = call(two.admin, name, Route(**r.__dict__ | {"query": query, "path": path}), r.own)
    assert answer.status_code == 200, answer.text
    if answer.headers["content-type"] != "application/json":
        return
    said = answer.json()
    assert "funky" in json.dumps(said).lower() or name in SAY_NO_NAME
    assert not leaks(said, two.internal_ids(), "secret")


def test_each_sees_only_its_own(two):
    for client, n_rooms, n_products, repeat, usd in ((two.admin, 7, 4, 21.0, 1), (two.member, 5, 3, 22.0, 2)):
        listed = client.get("/mockups").json()
        assert listed["counts"]["all"] == n_rooms == len(listed["mockups"])
        assert sorted(m["id"] for m in listed["mockups"]) == list(range(1, n_rooms + 1))
        assert [p["id"] for p in client.get("/products").json()["products"]] == list(range(n_products, 0, -1))
        assert client.get("/settings").json()["pattern_repeat_in"] == repeat
        done = {k: client.get("/setup").json()[k] for k in ("photos", "approved", "products")}
        assert done == {"photos": n_rooms, "approved": n_rooms - 2, "products": n_products}
        gaps = client.get("/library/gaps").json()["For murals"]  # two of its rooms are still to be checked
        assert (gaps["rows"][0]["have"], gaps["to_review"], gaps["products"]) == (n_rooms - 2, 2, n_products - 2)
        costs = client.get("/costs", params={"period": "all"}).json()
        assert costs["total_usd"] == usd and costs["activity"]["products"] == n_products


def test_a_longer_list_asks_no_more_of_the_database(two):
    """The tag on every card was read from the database for each one."""
    asked = []
    count = lambda *a: asked.append(1)  # noqa: E731
    event.listen(dbmod.get_engine(), "before_cursor_execute", count)
    for path in ("/mockups", "/products"):
        for client in (two.admin, two.member):  # Funky's lists are longer
            client.get(path)
            asked.append(None)
    event.remove(dbmod.get_engine(), "before_cursor_execute", count)
    each = [len(run) for run in "".join("." if a else "|" for a in asked).split("|")]
    # the workspace a platform admin has open is one more to look up, however long the list
    assert each[0] <= each[1] + 1 and each[2] <= each[3] + 1 and max(each) < 9, each


def test_the_rooms_offered_and_prepared_are_ones_own(two):
    p = two.member.get("/products/1").json()
    assert {r["mockup_id"] for r in p["renders"]} == {1, 4}
    assert [c["mockup_id"] for c in two.member.get("/renders/2/choices").json()["choices"]] == [5]
    for path, body in (("swap", {"mockup_id": 7}), ("try", {"mockup_ids": [5, 7]})):  # 7 is only Funky's
        assert two.member.post(f"/renders/2/{path}", json=body).status_code == 409
    assert two.member.post("/mockups/prepare", json={"ids": [1, 7]}).json() == {"queued": [1]}
    assert [(j.args, j.meta) for j in QUEUED] == [((two.id(Mockup, 1),), {"mockup": 1})]


def test_the_picks_go_to_the_model_by_number(two, monkeypatch):
    asked = []
    ask = FakeAI.ask
    monkeypatch.setattr(FakeAI, "ask", lambda self, prompt, schema: asked.append(prompt) or ask(self, prompt, schema))
    answer = call(two.member, "POST /choose", ROUTES["POST /choose"], None).json()
    assert answer["rooms"] == 3 and {p["mockup_id"] for p in answer["picks"]} <= {1, 4, 5, None}
    # its reasons are shown, so what it's told can't have internal ids, or the other's rooms
    assert len(asked) == 1 and not leaks(asked[0], two.internal_ids(), "funky")
    assert two.providers == [OTHER]


# --- image addresses -------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("path", ["/mockups/1/files/thumb.jpg", "/products/1/files/1-v1.jpg", "/products/1/design"])
def test_an_images_address_is_its_workspaces(two, path):
    mine = two.member.get(path, params={"w": TAGS[OTHER]})
    assert mine.status_code == 200 and "immutable" in mine.headers["cache-control"]
    left_open = two.member.get(path, params={"w": TAGS[FUNKY]})  # a tab from another workspace
    assert left_open.status_code == 404 and left_open.headers["cache-control"] == "no-store"
    # an address from before workspaces is Funky's: it still works there, and nowhere else
    assert two.member.get(path).status_code == 404 and two.admin.get(path).status_code == 200


def test_answers_carry_the_tag(two):
    for client, tag in ((two.member, TAGS[OTHER]), (two.admin, TAGS[FUNKY])):
        assert {m["tag"] for m in client.get("/mockups").json()["mockups"]} == {tag}
        assert {p["tag"] for p in client.get("/products").json()["products"]} == {tag}
        assert client.get("/products/1").json()["tag"] == client.get("/mockups/1").json()["tag"] == tag


def test_a_products_files_are_found_through_the_product(two):
    names = two.member.get("/products/1").json()["renders"]
    assert [r["preview"] for r in names] == ["1-v1.jpg", "2-v1.jpg", "3-v1.jpg"]
    on_disk = two.id(Render, 1)
    for name in (f"{on_disk}-v1.jpg", "4-v1.jpg", "1-v2.jpg", "..%2F1-v1.jpg", "try-1-5-m.jpg"):
        assert two.member.get(f"/products/1/files/{name}", params={"w": TAGS[OTHER]}).status_code == 404
    assert two.member.get("/products/3/files/1-v1.jpg", params={"w": TAGS[OTHER]}).status_code == 404  # not its slot
    two.member.post("/renders/2/try", json={"mockup_ids": [5]})
    run_queued()
    tried = two.member.get("/renders/2/choices").json()["choices"][0]["try"]
    assert tried == "try-2-5-m.jpg"
    assert two.member.get(f"/products/1/files/{tried}", params={"w": TAGS[OTHER]}).status_code == 200


# --- who gets in -----------------------------------------------------------------------------------------------------


def test_an_address_without_a_workspace_is_refused(two, monkeypatch):
    def status(email: str | None) -> tuple[int, str | None]:
        headers = {"Authorization": f"Bearer {TOKEN}"} | ({"X-User-Email": email} if email is not None else {})
        answer = TestClient(app, headers=headers | {"X-Workspace": TAGS[FUNKY]}).get("/mockups")
        return answer.status_code, answer.headers.get("x-refused")

    fine, refused = (200, None), (403, "no-access")
    asked = [status(e) for e in (OWNER.upper(), MEMBER, "stranger@example.com", "", None)]
    assert asked == [fine, fine, refused, refused, refused]
    with dbmod.session(OTHER) as db:
        db.get(Workspace, OTHER).paused = True
    assert status(MEMBER) == (403, "paused") and status(OWNER) == fine
    with dbmod.session(OTHER) as db:
        db.get(Workspace, OTHER).paused = False
        db.scalars(select(User)).one().email = "Member@Secret.example"  # as Google may write it
    assert status(MEMBER) == fine
    with dbmod.session(OTHER) as db:
        db.scalars(select(User)).one().active = False
    assert status(MEMBER) == refused
    monkeypatch.setenv("ADMIN_EMAILS", "")
    get_settings.cache_clear()
    assert status(OWNER)[0] == 503  # said plainly, rather than refusing everyone


# --- errors under the bell -------------------------------------------------------------------------------------------


def test_an_error_is_its_workspaces(two, monkeypatch):
    def broken(db):
        raise RuntimeError(f"no such file {two.data_dir}/mockups/{two.id(Mockup, 1)}/x.png\n[parameters: (700001,)]")

    monkeypatch.setattr(main.choose, "gaps", broken)
    quiet = TestClient(app, headers=two.member.headers, raise_server_exceptions=False)
    assert quiet.get("/library/gaps").status_code == 500
    two.member.post("/alerts", json={"key": "/x:E", "title": "Page error on /x"})  # the web app's own: no one's
    mine = two.member.get("/alerts").json()
    assert (mine["unread"], [a["id"] for a in mine["alerts"]]) == (3, [3, 2, 1])
    assert (mine["alerts"][0]["title"], mine["alerts"][0]["message"]) == (
        "Something went wrong in the library",
        alerts.UNSURE,
    )
    funkys = two.admin.get("/alerts").json()  # a platform admin sees what the shop's members do, and no more
    assert funkys["unread"] == 3 and "Page error on /x" not in {a["title"] for a in funkys["alerts"]}
    assert not [a for a in mine["alerts"] + funkys["alerts"] if "detail" in a]  # the traceback has internal ids
    # all of them are on /admin, each with its workspace, in full
    full = two.admin.get("/admin/errors").json()
    whose = {(a["title"], a["workspace"] and a["workspace"]["name"]) for a in full["errors"]}
    assert {("Page error on /x", None), ("Server error on GET /library/gaps", "Secret Shop")} <= whose
    assert len(full["errors"]) == 7 and full["unread"] == two.admin.get("/me").json()["errors"] == 1
    raised = next(a for a in full["errors"] if a["title"].startswith("Server error on GET"))
    assert (
        raised["message"].startswith(f"RuntimeError: no such file {two.data_dir}") and "Traceback" in raised["detail"]
    )
    of = lambda which: two.admin.get("/admin/errors", params={"of": which}).json()["errors"]  # noqa: E731
    assert [len(of(w)) for w in ("server", TAGS[FUNKY], TAGS[OTHER])] == [1, 3, 3]
    assert two.admin.get("/admin/errors", params={"of": "nope"}).status_code == 404

    servers = of("server")[0]["id"]
    assert servers < 0
    assert two.member.post("/alerts/seen", json={"ids": [servers, 3]}).json() == {"seen": 1}
    # a platform admin's look leaves the workspace's own unread for its members; the server's are theirs, on /admin
    assert two.admin.post("/alerts/seen", json={"ids": [servers, 3]}).json() == {"seen": 0}
    assert two.admin.post("/admin/errors/seen", json={"ids": [servers, 3, 1]}).json() == {"seen": 1}
    assert two.admin.get("/me").json()["errors"] == 0
    assert two.admin.get("/alerts?limit=0").json()["unread"] == 3
    admin.add_member(TAGS[FUNKY], OWNER, OWNER)
    assert two.admin.post("/alerts/seen", json={"ids": [servers, 3]}).json() == {"seen": 1}
    assert two.admin.get("/alerts?limit=0").json()["unread"] == 2


@pytest.mark.parametrize(
    ("error", "said"),
    [
        ("No such file: '/data/mockups/700011/plate.png'", "No such file: 'plate.png'"),
        ("Permission denied: '/data/renders/700011'", "Permission denied: 'a folder'"),
        ("can't list /data/exports/700011/.", "can't list a folder."),
        ("/data/renders/700011/7000111-v2.jpg is missing", "a preview is missing"),
        ("'/data/renders/7/.ab12cd34-try-7000111-700004-m.jpg'", "'a preview'"),
        ("'/data/exports/700011/Etsy/04-living-room.webp'", "'04-living-room.webp'"),  # named by its slot
        ("/data/mockups/7/a.png,see/https://example.com/help", "a.png,see/https://example.com/help"),
        ("'/data/a/1/b.png' -> '/data/a/2/c.png'", "'b.png' -> 'c.png'"),
        ("read /mnt/data/x.png", "read /mnt/data/x.png"),  # not ours
    ],
)
def test_an_error_names_no_folder(error, said):
    assert without_folders(Path("/data"), error) == said


def test_failed_jobs_are_told_to_their_shop_by_its_numbers(two, monkeypatch):
    gone = two.id(Mockup, 5)
    with dbmod.session(OTHER) as db:
        db.delete(db.get(Mockup, gone))  # it has left Drive since
        saving = dbmod.by_number(db, Product, 1)
        saving.status = "saving"
        pid = saving.id
    failed = [
        job("a", "worker.jobs.prepare", (gone,), TRACE, workspace=OTHER, meta={"mockup": 5}),
        job("b", "worker.jobs.sync_drive", (), TRACE, workspace=OTHER),
        job("c", "worker.jobs.sync_drive", (), TRACE, workspace=FUNKY),
        job("d", "worker.jobs.save_product", (pid,), KILLED, workspace=OTHER, meta={"product": 1}),
        job("e", "worker.jobs.sync_all", (), TRACE),
        job("f", "worker.jobs.prepare", (3,), TRACE, workspace=FUNKY, meta={"mockup": 3}),
    ]
    fake_rq(monkeypatch, {"default": failed})
    monkeypatch.setattr(alerts.shutil, "disk_usage", lambda p: SimpleNamespace(free=50 * 1024**3))
    before = two.everything_of(FUNKY)["rows"]
    assert jobs.watch()["uncalled"] == [("save_product", (pid,), OTHER)]
    listed = [c.get("/alerts").json()["alerts"] for c in (two.member, two.admin)]
    of_jobs, funkys = ([a for a in shown if " error " not in a["title"]] for shown in listed)
    told = {a["title"]: a["link"] for a in of_jobs}
    assert told == {
        "Preparing mockup #5 failed": "/library/5",
        "The check of Drive for new mockups failed": "/library",
        "Saving to Drive failed for secret-1": "/products/1",
    }
    assert {a["title"]: a["link"] for a in funkys} == {
        "The check of Drive for new mockups failed": "/library",  # the same error, told to each
        "Preparing mockup #3 failed": "/library/3",
    }
    servers = two.admin.get("/admin/errors", params={"of": "server"}).json()["errors"]
    assert [a["title"] for a in servers] == ["Starting the check of Drive for new mockups failed"]
    assert two.member.get("/products/1").json()["status"] == "review"  # put right in its own workspace
    after = two.everything_of(FUNKY)["rows"]
    assert {t for t in after if after[t] != before[t]} == {"alerts", "workspaces"}  # its own two, and their count
    assert jobs.watch()["jobs"] == 0  # each told once


def test_a_stuck_product_is_told_to_its_shop(two):
    with dbmod.session(OTHER) as db:
        p = dbmod.by_number(db, Product, 1)
        p.status, p.updated_at = "rendering", datetime.now(UTC) - timedelta(hours=1)
    with dbmod.every_workspace("watch") as db:
        assert alerts.stuck_products(db) == 1
    assert two.member.get("/alerts").json()["alerts"][0]["link"] == "/products/1"
    assert two.admin.get("/alerts").json()["unread"] == 3


# --- every background job --------------------------------------------------------------------------------------------


def run_queued() -> list[str]:
    """Run what was queued, and what that queues, each in its own workspace. Returns the jobs' names."""
    ran = []
    while QUEUED:
        j = QUEUED.pop(0)
        ran.append(j.function.rsplit(".", 1)[-1])
        getattr(jobs, ran[-1])(*j.args, workspace=j.workspace, **j.kwargs)
    return ran


# each job's arguments, from a shop's internal ids: a mockup's, a product's and one of its renders'
JOBS = {
    "sync_drive": lambda m, p, r: (),
    "clean_up": lambda m, p, r: (),
    "thumbnails": lambda m, p, r: (),
    "prepare": lambda m, p, r: (m,),
    "select_product": lambda m, p, r: (p,),
    "write_text": lambda m, p, r: (p,),
    "describe_squares": lambda m, p, r: (p,),
    "describe_rooms": lambda m, p, r: (),
    "render_slot": lambda m, p, r: (r, 1, False),
    "try_room": lambda m, p, r: (r, m),
    "save_product": lambda m, p, r: (p,),
}


def test_every_job_is_tested_here():
    assert {n for n, f in vars(jobs).items() if getattr(f, "of_workspace", False)} == set(JOBS)
    assert set(jobs.ON_FAILURE) <= set(JOBS)


def ready_for(name: str, two: Two) -> None:
    """The other shop's product 1 in the state the job works on, with something for it to do; and Funky's too, for the
    jobs that look for their work themselves, which must leave it."""
    for ws in (FUNKY, OTHER):
        if name == "thumbnails":
            (two.data_dir / "mockups" / str(room_of(ws, 1)) / "thumb.jpg").unlink()
        if name == "clean_up":
            with dbmod.session(ws) as db:
                long_ago = datetime.now(UTC) - timedelta(days=40)
                db.execute(update(Product).values(updated_at=long_ago))
                db.execute(update(Render).values(updated_at=long_ago))
    with dbmod.session(OTHER) as db:
        p = dbmod.by_number(db, Product, 1)
        if name == "select_product":
            db.execute(delete(Render).where(Render.product_id == p.id))
            p.status = "selecting"
        if name == "save_product":
            p.status = "saving"
            for r in products.renders_of(db, p.id):
                r.decision = "approved"


@pytest.mark.parametrize("name", JOBS)
def test_a_job_stays_in_its_workspace(two, monkeypatch, name):
    if name == "prepare":  # the preparation itself is tests/test_library.py's; here, whose room, answers and costs

        def prepare_one(ws, mockup_id, *, ai, sam, copy_ai, **rest):
            for provider in (ai, sam):
                assert provider.cache_dir.is_relative_to(two.data_dir / "workspaces" / str(OTHER) / "cache")
                provider._meter({"provider": "kie", "kind": "chat", "model": "m", "credits": 1, "usd": 0.005})
            copy_ai()
            with dbmod.session(ws) as db:
                db.get(Mockup, mockup_id).state = "ready"

        monkeypatch.setattr(jobs, "prepare_one", prepare_one)
    ready_for(name, two)
    before, mine = two.everything_of(FUNKY), two.everything_of(OTHER)
    ids = two.id(Mockup, 5), two.id(Product, 1), None if name == "select_product" else two.id(Render, 1)
    getattr(jobs, name)(*JOBS[name](*ids), workspace=OTHER)
    ran = run_queued() if name != "sync_drive" else []
    assert two.everything_of(FUNKY) == before
    assert two.everything_of(OTHER) != mine or name in ("prepare", "render_slot"), "nothing was done"
    assert set(two.providers) <= {OTHER} and {j.workspace for j in QUEUED} <= {OTHER}
    assert not SHOPS[FUNKY].calls and not [u for u in Drive.used if "funky" in u]
    if name == "sync_drive":
        assert Reader.listed == ["secret-library"]
    if name == "select_product":
        assert ran.count("render_slot") and {"write_text", "describe_squares"} <= set(ran)
        with dbmod.session(OTHER) as db:
            rooms = set(db.scalars(select(Render.mockup_id)))
            assert rooms - {None} <= set(db.scalars(select(Mockup.id)))
    if name == "save_product":
        assert Drive.used == ["secret-drive@example.com", "secret-output"] and SHOPS[OTHER].drafts()


def test_a_rooms_edited_photos_are_saved_once(two, monkeypatch):
    """In its own record, which it's prepared again from; not in the workspace's saved answers too (28 Dec 2026)."""
    paid, plates = [], []

    def prepare_one(ws, mockup_id, *, ai, **rest):
        monkeypatch.setattr(ai, "_upload", lambda jpg: "https://kie.example/photo.jpg")
        monkeypatch.setattr(ai, "_run_task", lambda asked: paid.append(asked) or {})
        monkeypatch.setattr(ai, "_download", lambda task: np.full((30, 40, 3), 90 + len(paid), np.uint8))
        record = Record(two.data_dir / "mockups" / str(mockup_id) / "record")
        plates.append(RecordedAI(ai, record).edit_image(np.zeros((30, 40, 3), np.uint8), "clean the wall"))

    monkeypatch.setattr(jobs, "prepare_one", prepare_one)
    for _ in range(2):
        jobs.prepare(two.id(Mockup, 5), workspace=OTHER)
    assert len(paid) == 1 and np.array_equal(*plates)
    assert not list((two.data_dir / "workspaces" / str(OTHER) / "cache").rglob("*.png"))


@pytest.mark.parametrize("name", [n for n in JOBS if JOBS[n](1, 1, 1)])
def test_a_job_given_the_others_record_does_nothing(two, name):
    """Were a job ever queued with the wrong shop's record, it would find none."""
    ids = two.id(Mockup, 5, FUNKY), two.id(Product, 1, FUNKY), two.id(Render, 1, FUNKY)
    before = two.everything_of(FUNKY)
    try:
        done = getattr(jobs, name)(*JOBS[name](*ids), workspace=OTHER)
    except LookupError:
        done = None
    assert done in (None, 0, False, "stale", "gone")
    if name in jobs.ON_FAILURE:
        failed = SimpleNamespace(args=JOBS[name](*ids), kwargs={"workspace": OTHER})
        jobs.ON_FAILURE[name](failed, None, RuntimeError, "killed", None)
    assert two.everything_of(FUNKY) == before and not QUEUED


def test_a_swap_preview_never_shows_the_others_room(two):
    """Its two records are given apart: with one's own slot and the other's room, the room was read from disk."""
    render, product = two.id(Render, 1), two.id(Product, 1)
    assert jobs.try_room(render, two.id(Mockup, 6, FUNKY), workspace=OTHER) == "gone"
    assert not list((two.data_dir / "renders" / str(product)).glob("*try-*"))
    assert jobs.try_room(render, two.id(Mockup, 5), workspace=OTHER) == "done"


def test_a_save_uses_ones_own_drive_and_store(two):
    """Funky's connections are older than the other's, and Save used to take the newest."""
    two.member.put("/shopify/claims", json={"stock": 5, "spelling": "us"})
    for client, word, ws in ((two.admin, "funky", FUNKY), (two.member, "secret", OTHER)):
        Drive.used.clear()
        client.post("/products/1/approve-all")
        assert client.post("/products/1/save").json()["status"] == "saving"
        run_queued()
        p = client.get("/products/1").json()
        assert (p["status"], p["error"]) == ("saved", None)
        assert Drive.used == [f"{word}-drive@example.com", f"{word}-output"]
        assert len(SHOPS[ws].drafts()) == 1 and STORES[ws].split(".")[0] in p["shopify"]["url"]
    # the other has a template for Etsy alone, so it gets that guide and no other
    assert (two.admin.get("/products/1").json()["guides"], p["guides"]) == (
        {"etsy": True, "shopify": True},
        {"etsy": True},
    )
    sent = [v["input"]["referenceDocumentUri"] for n, v in SHOPS[OTHER].calls if n == "SetStock"]
    assert set(sent) == {"mockup-generator://products/1"}  # to the shop's own store, but still its number


def test_a_shop_without_guide_templates_gets_none(two):
    (two.data_dir / "workspaces" / str(OTHER) / "guides" / "etsy.png").unlink()
    assert two.member.get("/products/1").json()["guides"] is None
    assert two.member.get("/products/1/guide/etsy", params={"w": TAGS[OTHER]}).status_code == 404
    two.member.post("/products/1/approve-all")
    two.member.post("/products/1/save")
    run_queued()
    p = two.member.get("/products/1").json()
    assert (p["status"], p["error"], p["guides"]) == ("saved", None, None)


def test_the_scheduled_jobs_start_one_per_workspace(two):
    with dbmod.every_workspace("admin") as db:
        db.add_all([Workspace(name="No library"), Workspace(name="Paused", library_folder_id="x", paused=True)])
    assert (jobs.sync_all(), jobs.clean_up_all()) == ([1, 2], [1, 2, 3, 4])
    assert [(j.function, j.workspace) for j in QUEUED] == [("worker.jobs.sync_drive", w) for w in (1, 2)] + [
        ("worker.jobs.clean_up", w) for w in (1, 2, 3, 4)
    ]


def test_a_job_without_a_workspace_is_refused(two):
    """It was taken for Funky's while some queued before workspaces could be left."""
    with pytest.raises(TypeError, match="workspace"):
        jobs.sync_drive()
    assert not Reader.listed


def test_nothing_is_synced_without_a_library_folder(two):
    with dbmod.session(OTHER) as db:
        db.get(Workspace, OTHER).library_folder_id = None
    before = two.everything_of(OTHER)
    assert two.member.post("/mockups/sync").status_code == 409 and not QUEUED
    assert jobs.sync_drive(workspace=OTHER) == {} and not Reader.listed
    assert two.everything_of(OTHER) == before


# --- the database layer ----------------------------------------------------------------------------------------------


def test_a_query_that_forgets_the_workspace_finds_only_its_own(two):
    theirs = two.id(Mockup, 1, FUNKY)
    with dbmod.session(OTHER) as db:
        assert db.get(Mockup, theirs) is None
        assert db.scalar(select(func.count()).select_from(Mockup)) == 5
        assert db.scalar(select(func.sum(AICall.cost_usd))) == 2
        assert {w for (w,) in db.execute(select(Render.workspace_id).join(Product))} == {OTHER}
        assert db.scalars(select(Workspace.id)).all() == [OTHER]
        assert db.execute(update(Mockup).values(state="failed")).rowcount == 5
        assert db.execute(delete(Alert)).rowcount == 2
        assert db.execute(delete(Mockup).where(Mockup.id == theirs)).rowcount == 0
    with dbmod.session(FUNKY) as db:
        assert db.scalar(select(func.count()).select_from(Mockup).where(Mockup.state == "failed")) == 0
        assert db.scalar(select(func.count()).select_from(Alert)) == 3
    with dbmod._sessions()() as db:  # one no one named a workspace for
        assert not db.scalars(select(Mockup)).all() and not db.scalars(select(Workspace)).all()


def test_a_session_refuses_what_gets_past_its_filter(two):
    with dbmod.session(OTHER) as db:
        for q in (text("SELECT 1"), select(Mockup.__table__), insert(Setting).values(key="k", value_json=1)):
            with pytest.raises(RuntimeError, match="ORM queries"):
                db.execute(q)
    for wrong in (None, "1", True):  # True is 1, Funky's
        with pytest.raises(TypeError):
            dbmod.session(wrong)
    with pytest.raises(ValueError):
        dbmod.every_workspace("just this once")


def test_nothing_is_written_for_another_workspace(two):
    with pytest.raises(RuntimeError, match="workspace 1"), dbmod.session(OTHER) as db:
        db.add(Setting(workspace_id=FUNKY, key="auto_prepare", value_json=True))
    with pytest.raises(RuntimeError, match="workspace 1"), dbmod.session(OTHER) as db:
        dbmod.by_number(db, Product, 1).workspace_id = FUNKY
    with pytest.raises(RuntimeError, match="without a workspace"), dbmod.every_workspace("watch") as db:
        db.add(Setting(key="auto_prepare", value_json=True))


def test_a_number_is_never_used_twice(two):
    def add(n: int) -> list[int]:
        with dbmod.session(OTHER) as db:
            new = [
                Mockup(drive_file_id=content_hash(str(k), str(n), str(now())), name="x", issues_json=[])
                for k in range(n)
            ]
            db.add_all(new)
            db.flush()
            assert [m.id for m in new] == sorted(m.id for m in new)
            return [m.number for m in new]

    assert add(2) == [6, 7]
    with dbmod.session(OTHER) as db:
        db.delete(dbmod.by_number(db, Mockup, 7))  # it has left Drive
    assert add(1) == [8]
    with dbmod.session(FUNKY) as db:
        assert db.get(Workspace, FUNKY).last_mockup == 7


def test_only_those_named_work_across_workspaces():
    """The plan's list: the sign-in lookup, the launchers, the errors watch and the platform admin's. And no raw SQL or
    bare tables, which get past the filter (CLAUDE.md)."""
    root = Path(__file__).resolve().parents[1]
    across, bare = {}, []
    for path in [*(root / "api").glob("*.py"), *(root / "worker").glob("*.py")]:
        source = path.read_text()
        for why in re.findall(r"every_workspace\((.*?)\)", source):
            across.setdefault(path.name, set()).add(why.strip('"'))
        if path.name != "db.py" and re.search(r"\btext\(\"|__table__\b(?!_)|\.connection\(\)|import text\b", source):
            bare.append(path.name)
    across.pop("db.py")
    assert across == {
        "workspaces.py": {"sign-in", "launcher"},
        "jobs.py": {"watch"},
        "admin.py": {"admin"},
        "main.py": {"admin"},
    }
    assert not bare


# --- Funky's files ---------------------------------------------------------------------------------------------------


def test_funkys_files_are_brought_under_its_workspace(tmp_path):
    old = {
        "cache/ai/a.json": b"answer",
        "cache/ai/b.png": b"edited",
        "cache/sam3/c.npz": b"mask",
        "review_designs/mural/m.jpg": b"mural",
        "review_designs/pattern/p.jpg": b"pattern",
    }
    for name, data in old.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_bytes(data)
    home = tmp_path / "workspaces" / "1"
    assert workspaces.bring_funkys_files(tmp_path) == {"answers": 3, "designs": 2, "guides": 2}
    assert {n: (home / n).read_bytes() for n in old} == old == {n: (tmp_path / n).read_bytes() for n in old}
    assert (home / "guides" / "etsy.png").read_bytes() == workspaces.FUNKYS["etsy"].read_bytes()
    assert workspaces.bring_funkys_files(tmp_path) == {"answers": 0, "designs": 0, "guides": 0}  # every start runs it

    (home / "cache" / "ai" / "new.json").write_bytes(b"since")
    (home / "review_designs" / "mural" / "m.jpg").unlink()  # taken out since: it doesn't come back
    (tmp_path / "cache" / "ai" / "back.json").write_bytes(b"saved by the version before, after a way back")
    (home / "guides" / "etsy.png").write_bytes(b"an older template")
    (home / "guides" / "shopify.png").unlink()  # taken out on /admin
    assert workspaces.bring_funkys_files(tmp_path) == {"answers": 1, "designs": 0, "guides": 0}
    assert not (home / "review_designs" / "mural" / "m.jpg").exists()
    assert [p.name for p in (home / "guides").iterdir()] == ["etsy.png"]
    assert (home / "guides" / "etsy.png").read_bytes() == b"an older template"  # uploaded since: it stays
    assert (home / "cache" / "ai" / "new.json").exists() and not list(home.rglob(".*"))


def test_funkys_files_are_copied_where_they_cant_be_linked(tmp_path, monkeypatch):
    (tmp_path / "cache" / "ai").mkdir(parents=True)
    for name in ("a.json", "unreadable.json"):
        (tmp_path / "cache" / "ai" / name).write_bytes(b"answer")
    copy = workspaces.shutil.copy2

    def copy2(src, dst):
        if src.name == "unreadable.json":
            dst.write_bytes(b"ans")  # it stops halfway
            raise PermissionError(src)
        return copy(src, dst)

    monkeypatch.setattr(workspaces.os, "link", lambda *a: (_ for _ in ()).throw(OSError("another disk")))
    monkeypatch.setattr(workspaces.shutil, "copy2", copy2)
    assert workspaces.bring_funkys_files(tmp_path)["answers"] == 1  # the one that can't be read doesn't stop the start
    answers = tmp_path / "workspaces" / "1" / "cache" / "ai"
    assert {p.name: p.read_bytes() for p in answers.iterdir()} == {"a.json": b"answer"}  # no half copy left
