"""Products (Phase 4) end to end on SQLite with synthetic rooms and a stand-in for Drive: upload -> picks ->
renders -> review actions -> Save, and a Save retried after a failed upload. Jobs run inline, in the order the API
queued them."""

import io
import shutil
import tempfile
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np
import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from PIL import Image, ImageOps
from sqlalchemy import select
from sqlalchemy.orm import Session

from api import db as dbmod
from api import products, queue, workspaces
from api.drive_write import DriveWriteError, encrypt
from api.main import app
from api.models import AuditLog, DriveConnection, Mockup, Product, Render, now
from api.settings import get_settings
from engine import choose as ch
from engine.ai import AIError
from engine.template import Template
from tests.test_library import TOKEN, add, env  # noqa: F401 - env is a fixture
from worker import jobs

W, H = 800, 600


BUILT = tempfile.TemporaryDirectory(prefix="rooms-")  # each synthetic room, made once a run and copied


def synthetic_room(directory, grey: int) -> None:
    """A frontal wall from (100, 50) to (700, 550), 8 ft high, with a sofa in front: template, plate, preview."""
    built = Path(BUILT.name) / str(grey)
    if not built.is_dir():
        build_room(built, grey)
    shutil.copytree(built, directory, dirs_exist_ok=True)


def build_room(directory, grey: int) -> None:
    directory.mkdir(parents=True)
    plate = np.full((H, W, 3), 90, np.uint8)
    plate[50:550, 100:700] = grey
    alpha = np.zeros((H, W), np.float32)
    alpha[50:550, 100:700] = 1.0
    alpha[400:550, 250:550] = 0.0
    plate[400:550, 250:550] = (60, 80, 120)
    ppi = 500 / 96
    Template(
        alpha=alpha,
        B=np.full((H, W, 3), grey, np.float32),
        S=np.ones((H, W, 3), np.float32),
        protect=np.zeros((H, W), bool),
        corners_px=np.float32([[100, 50], [700, 50], [700, 550], [100, 550]]),
        wall_w_in=600 / ppi,
        wall_h_in=96.0,
        px_per_in=ppi,
        px_per_in_max=ppi,
        area_in=(0.0, 0.0, 600 / ppi, 96.0),
        size=(W, H),
    ).save(directory)
    cv2.imwrite(str(directory / "plate.png"), plate)
    cv2.imwrite(str(directory / "preview_plate.jpg"), plate)


def room(**kw) -> dict:
    raw = {"room_type": "living", "style": ["modern"], "theme_tags": [], "palette_hex": ["#808080"]}
    raw |= {"light": "neutral", "shot_type": "wide", "candid": False, "people": 0, "pets": [], "summary": "a room"}
    return ch.normalise_room(raw | kw)


class FakeAI:
    def __init__(self):
        self.design_sides = []

    def describe(self, image, prompt, schema):
        self.design_sides.append(max(image.shape[:2]))
        return {"subject": "waves", "style": ["abstract"], "theme_tags": [], "audience": "any", "palette_hex": []}

    def ask(self, prompt, schema):
        ids = [int(line.split(":")[0]) for line in prompt.splitlines() if line[:1].isdigit()]
        return {"ratings": [{"id": i, "score": 0.9 - i / 100, "themed": True, "reason": "fits"} for i in ids]}


class FakeDrive:
    """Records what Save asked of Drive. It has only the writer's create and upload calls, so a test fails if
    Save ever tries anything else."""

    def __init__(self, fail_upload_at: int | None = None):
        self.folders, self.uploads, self.fail_at = [], [], fail_upload_at

    def child_names(self, parent):
        return {name for name, p in self.folders if p == parent} | {"EM1 – Waves"}  # a folder of that name exists

    def create_folder(self, name, parent):
        self.folders.append((name, parent))
        return f"folder-{len(self.folders)}"

    def upload(self, name, parent, data, mime="image/jpeg"):
        if self.fail_at is not None and len(self.uploads) == self.fail_at:
            self.fail_at = None
            raise DriveWriteError("Drive answered 500")
        self.uploads.append((name, parent, len(data), mime))
        return f"file-{len(self.uploads)}"


@pytest.fixture
def app_env(env, monkeypatch):  # noqa: F811
    key = Fernet.generate_key().decode()
    monkeypatch.setenv("APP_ENCRYPTION_KEY", key)
    get_settings.cache_clear()
    jobs_queued = []
    monkeypatch.setattr(queue, "enqueue_select", lambda ws, pid, n: jobs_queued.append(("select", pid)))
    monkeypatch.setattr(
        queue, "enqueue_render", lambda ws, rid, v, n, full=False: jobs_queued.append(("render", rid, v, full))
    )
    monkeypatch.setattr(queue, "enqueue_save", lambda ws, pid, n: jobs_queued.append(("save", pid)))
    monkeypatch.setattr(queue, "enqueue_try", lambda ws, rid, mid, n: jobs_queued.append(("try", rid, mid)))
    for module in (queue, jobs):
        monkeypatch.setattr(module, "enqueue_squares", lambda ws, pid, n: jobs_queued.append(("squares", pid)))
    monkeypatch.setattr(jobs, "enqueue_text", lambda ws, pid, n: jobs_queued.append(("text", pid)))
    monkeypatch.setattr(queue, "settle_text", lambda pid, sleep: None)
    monkeypatch.setattr(
        jobs, "enqueue_render", lambda ws, rid, v, n, full=False: jobs_queued.append(("render", rid, v, full))
    )
    ai = FakeAI()
    monkeypatch.setattr(jobs, "ai_provider", lambda ws, meter=None: ai)
    data_dir = env / "data"
    workspaces.bring_funkys_files(data_dir)  # its measuring guides
    approved = {"state": "ready", "approved_at": now(), "approved_by": "owner", "width": W, "height": H}
    approved["prepared_at"] = now()
    rooms = {}
    types = (
        "living",
        "bedroom",
        "dining",
        "hall",
        "office",
        "kids",
        "kitchen",
        "bathroom",
        "nursery",
        "other",
        "living",
    )
    for k, kind in enumerate(types):  # more rooms than slots, so a swap has rooms left to offer
        grey = 220 - 10 * k
        mid = add(drive_file_id=f"m{k}", name=f"For murals/{k}.png", **approved)
        synthetic_room(data_dir / "mockups" / str(mid), grey)
        rooms[mid] = room(room_type=kind)
    with dbmod.session(1) as s:
        for mid, r in rooms.items():
            s.get(Mockup, mid).descriptor_json = {"room": r}
    client = TestClient(app, headers={"Authorization": f"Bearer {TOKEN}", "X-User-Email": "owner@example.com"})

    def run():
        while jobs_queued:
            job = jobs_queued.pop(0)
            if job[0] == "select":
                jobs.select_product(job[1])
            elif job[0] == "render":
                jobs.render_slot(*job[1:])
            elif job[0] == "try":
                jobs.try_room(*job[1:])
            elif job[0] == "text":
                jobs.write_text(job[1])
            elif job[0] == "squares":
                jobs.describe_squares(job[1])
            else:
                jobs.save_product(job[1])

    return client, run, data_dir, ai, key


def design_png() -> bytes:
    rng = np.random.default_rng(3)
    img = cv2.GaussianBlur((rng.random((900, 450, 3)) * 60 + 120).astype(np.uint8), (0, 0), 3)
    cv2.circle(img, (150, 300), 90, (30, 60, 200), -1)
    return cv2.imencode(".png", img)[1].tobytes()


def new_product(client, run, **query) -> dict:
    q = {"kind": "mural", "sku": "EM1", "name": "Waves", "filename": "waves.png"} | query
    r = client.post("/products", params=q, content=design_png())
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "selecting"
    run()
    return client.get(f"/products/{r.json()['id']}").json()


def test_a_change_is_committed_before_the_answer(app_env, monkeypatch):
    # the commit ran after the answer was sent, so Approve answered 200 even when the commit then failed, and the page
    # refreshed straight after it could read the old state
    client, run, *_ = app_env
    p = new_product(client, run)
    done = next(r for r in p["renders"] if r["status"] == "done")
    quiet = TestClient(app, headers=dict(client.headers), raise_server_exceptions=False)

    def broken(self):
        raise RuntimeError("the database went away")

    monkeypatch.setattr(Session, "commit", broken)
    assert quiet.post(f"/renders/{done['id']}/decision", json={"decision": "approved"}).status_code == 500


def test_a_design_is_read_as_the_browser_shows_it(app_env):
    # a 16-bit PNG came out white or garbled (every step after reading assumes 8 bits), and a phone photo with an EXIF
    # turn was rendered unturned while New product showed and measured it turned (codebase review P4, P5)
    client, *_ = app_env
    bgr = np.zeros((20, 30, 3), np.uint8)
    bgr[..., 0], bgr[..., 1], bgr[..., 2] = 50, 100, 200
    deep = cv2.imencode(".png", bgr.astype(np.uint16) * 257)[1].tobytes()
    assert np.array_equal(products.read_design(deep), bgr)
    see_through = np.dstack([bgr, np.full((20, 30), 255, np.uint8)])
    see_through[:, 15:, 3] = 0  # the right half transparent: white
    out = products.read_design(cv2.imencode(".png", see_through.astype(np.uint16) * 257)[1].tobytes())
    assert out.dtype == np.uint8 and np.array_equal(out[:, :15], bgr[:, :15]) and (out[:, 15:] == 255).all()

    rgb = np.random.default_rng(1).integers(0, 256, (20, 30, 3), np.uint8)
    for orientation in range(1, 9):  # each as Pillow, and so a browser, turns it
        exif = Image.Exif()
        exif[0x0112] = orientation
        buf = io.BytesIO()
        Image.fromarray(rgb).save(buf, "PNG", exif=exif)
        shown = np.asarray(ImageOps.exif_transpose(Image.open(io.BytesIO(buf.getvalue()))))
        assert np.array_equal(products.read_design(buf.getvalue()), shown[..., ::-1]), orientation

    exif = Image.Exif()
    exif[0x0112] = 6  # a phone photo, stored 400 × 200 and shown 200 × 400
    buf = io.BytesIO()
    Image.new("RGB", (400, 200), (200, 100, 50)).save(buf, "JPEG", exif=exif)
    q = {"kind": "mural", "sku": "EX1", "name": "Turned", "filename": "photo.jpg"}
    made = client.post("/products", params=q, content=buf.getvalue())
    assert made.status_code == 200 and made.json()["design_size"] == [200, 400]


def test_a_long_reason_from_the_model_is_cut(app_env, monkeypatch):
    # the model's reason went into a 1000-character column uncut: Postgres refuses a longer one, failing the pick
    # (SQLite doesn't check, so this checks the length; codebase review P8)
    client, run, _, ai, _ = app_env
    asked = ai.ask
    monkeypatch.setattr(
        ai,
        "ask",
        lambda prompt, schema: {"ratings": [x | {"reason": "x" * 1500} for x in asked(prompt, schema)["ratings"]]},
    )
    p = new_product(client, run)
    with dbmod.session(1) as s:
        reasons = [
            r.reason
            for r in s.scalars(select(Render).where(Render.product_id == p["id"], Render.mockup_id.is_not(None)))
        ]
    assert reasons and all(len(x) == 1000 for x in reasons)


def test_upload_to_review(app_env):
    client, run, data_dir, ai, _ = app_env
    p = new_product(client, run)
    assert ai.design_sides == [900] and p["status"] == "review"
    assert (data_dir / "designs" / str(p["id"]) / "design.png").read_bytes() == design_png()  # kept as uploaded
    shown = [r for r in p["renders"] if r["status"] != "empty"]
    assert len(shown) == 10  # nine rooms and a close-up of the first
    assert all(r["status"] == "done" and r["preview"] for r in shown), [r["error"] for r in shown]
    assert [r["slot"] for r in p["renders"]] == list(range(1, 11))
    close = next(r for r in shown if r["crop"])
    assert close["frame"] != [0, 0, 1, 1] and close["mockup_id"] == shown[0]["mockup_id"]
    assert shown[0]["lead"] and shown[0]["etsy_shape"] == "landscape"
    assert p["gaps"] and all(g["slot"] for g in p["gaps"])
    img = client.get(f"/products/{p['id']}/files/{shown[0]['preview']}")
    assert img.status_code == 200 and cv2.imdecode(np.frombuffer(img.content, np.uint8), 1).shape[1] == 1600
    assert client.get(f"/products/{p['id']}/files/design.png").status_code == 404  # previews only
    assert shown[1]["alternatives"] and all(a["mockup_id"] != shown[1]["mockup_id"] for a in shown[1]["alternatives"])


def test_turned_design(app_env):
    # turned on New product: the file stays as uploaded, and every read of it (the model's copy, the previews, the
    # renders, Save) gets it turned, pixel for pixel
    client, run, data_dir, *_ = app_env
    p = new_product(client, run, rotation=90)
    assert (data_dir / "designs" / str(p["id"]) / "design.png").read_bytes() == design_png()
    assert p["design_size"] == [900, 450] and p["status"] == "review"
    assert all(r["status"] in ("done", "empty") for r in p["renders"]), [r["error"] for r in p["renders"]]
    with dbmod.session(1) as s:
        turned = products.load_design(data_dir, s.get(Product, p["id"]))
    upright = cv2.imdecode(np.frombuffer(design_png(), np.uint8), cv2.IMREAD_COLOR)
    assert np.array_equal(turned, np.rot90(upright, k=-1))  # a quarter turn clockwise
    img = client.get(f"/products/{p['id']}/design")
    assert cv2.imdecode(np.frombuffer(img.content, np.uint8), 1).shape[:2] == (450, 900)
    q = {"kind": "mural", "sku": "EM1", "name": "Waves", "filename": "waves.png", "rotation": 45}
    assert client.post("/products", params=q, content=design_png()).status_code == 409


def test_design_preview(app_env):
    client, run, data_dir, *_ = app_env
    p = new_product(client, run)
    path = data_dir / "designs" / str(p["id"]) / "preview.jpg"
    assert path.is_file()  # written at selection, from the chat model's copy
    img = client.get(f"/products/{p['id']}/design")
    assert img.status_code == 200
    assert cv2.imdecode(np.frombuffer(img.content, np.uint8), 1).shape[:2] == (900, 450)  # at most 1024 px
    path.unlink()  # a product made before previews existed gets one on first request
    assert client.get(f"/products/{p['id']}/design").status_code == 200 and path.is_file()
    assert client.get("/products/999/design").status_code == 404


def test_design_thumb(app_env):
    client, run, data_dir, *_ = app_env
    p = new_product(client, run)
    img = client.get(f"/products/{p['id']}/thumb")
    assert img.status_code == 200
    assert cv2.imdecode(np.frombuffer(img.content, np.uint8), 1).shape[:2] == (640, 320)  # at most 640 px
    assert (data_dir / "designs" / str(p["id"]) / "thumb.jpg").is_file()  # made once, then served as is
    assert client.get("/products/999/thumb").status_code == 404


def test_resolution_warning():
    # worded in the file's pixels against the size needed. Patterns: 32 px per inch at the repeat, 43 for close-ups.
    w = products.resolution("pattern", 800, 800, 28)["warning"]
    assert w == "Renders will look soft: the design is 800 px wide, and this repeat needs at least 896 px."
    w = products.resolution("pattern", 1000, 1000, 28)["warning"]
    assert w == (
        "Close-ups will look a little soft (room shots are fine): the design is 1000 px wide; 1204 px keeps them sharp."
    )
    assert products.resolution("pattern", 1792, 2688, 28)["warning"] is None  # 342: 64 px per inch
    # murals: on a typical mural wall (128 × 100 in), 17 px per inch for room shots and 26 for close-ups
    w = products.resolution("mural", 2400, 1600, 28)["warning"]
    assert w == "Renders will look soft: the design is 1600 px high, and a mural needs at least 1700 px."
    close = (
        "Close-ups will look a little soft (room shots are fine): the design is {} px high; 2600 px keeps them sharp."
    )
    assert products.resolution("mural", 2688, 1792, 28)["warning"] == close.format(1792)  # w34: rooms 0.7–1.2×
    assert products.resolution("mural", 3750, 2500, 28)["warning"] == close.format(2500)  # ed45
    assert products.resolution("mural", 3900, 2600, 28)["warning"] is None
    levels = [products.resolution("mural", w, h, 28)["level"] for w, h in ((2400, 1600), (2688, 1792), (3900, 2600))]
    assert levels == ["soft", "close_ups", None]  # the product page's short label
    # a square mural is scaled to the wall's width (128 in), so it needs more height
    w = products.resolution("mural", 2000, 2000, 28)["warning"]
    assert w == "Renders will look soft: the design is 2000 px high, and a mural needs at least 2176 px."


def test_soft_mark(app_env):
    # a render is marked when its exports enlarge the design more than 1.5×: the larger of Etsy and Shopify
    client, run, *_ = app_env
    first = new_product(client, run)["renders"][0]
    # slot 1's Etsy export puts 3000 px across the 800 px photo (Shopify 2048 across 600): 3.75 × 500 / 96 px per inch
    expected = 500 / 96 * 3000 / 800 / (900 / first["mural_in"][1])
    assert expected > 1.5 and first["enlarged"] == round(expected, 1)
    # the same file as a 28 in repeat in that room: 450 / 28 = 16 px per inch against the export's 19.5, 1.2×
    pattern = Product(kind="pattern", design_w=450, design_h=900)
    r = Render(mockup_id=first["mockup_id"], params_json={"repeat_in": 28}, placement_json={})
    stretch = products.enlargement(pattern, r, "landscape", first["crops"])
    assert stretch == pytest.approx(500 / 96 * 3000 / 800 / (450 / 28)) and stretch < products.SOFT_ENLARGEMENT


def test_rename(app_env):
    # the SKU and name name the Drive folder: they can change until Save has made it, never after
    client, run, *_ = app_env
    pid = new_product(client, run)["id"]
    r = client.post(f"/products/{pid}/rename", json={"sku": " EM2 ", "name": " Summer sea "})
    assert r.status_code == 200 and (r.json()["sku"], r.json()["name"]) == ("EM2", "Summer sea")
    assert client.post(f"/products/{pid}/rename", json={"sku": "EM2", "name": " "}).status_code == 409
    assert client.post(f"/products/{pid}/rename", json={"sku": "E" * 65, "name": "x"}).status_code == 409
    with dbmod.session(1) as s:
        s.get(Product, pid).drive_json = {"folder_id": "f1", "folder_name": "EM2 – Summer sea"}  # a failed Save
    r = client.post(f"/products/{pid}/rename", json={"sku": "EM3", "name": "Waves"})
    assert r.status_code == 409 and client.get(f"/products/{pid}").json()["sku"] == "EM2"
    with dbmod.session(1) as s:
        assert s.scalar(select(AuditLog).where(AuditLog.action == "product.rename")).data_json["sku"] == "EM2"


def test_try_again_after_picking_failed(app_env):
    # a kie.ai outage failed the pick (11 Dec 2026): Try again sends the product back to picking, and it reaches review
    client, run, _, ai, _ = app_env
    q = {"kind": "mural", "sku": "EM1", "name": "Waves", "filename": "waves.png"}
    pid = client.post("/products", params=q, content=design_png()).json()["id"]
    assert client.post(f"/products/{pid}/retry").status_code == 409  # still picking

    def outage(image, prompt, schema):
        raise AIError("chat failed on every model")

    ai.describe = outage
    with pytest.raises(AIError):
        run()
    jobs.on_select_failure(
        SimpleNamespace(args=[pid], kwargs={}), None, AIError, AIError("chat failed on every model"), None
    )
    p = client.get(f"/products/{pid}").json()
    assert p["status"] == "failed" and p["error"].startswith("Picking the rooms failed") and not p["renders"]

    del ai.describe  # kie.ai is back
    r = client.post(f"/products/{pid}/retry")
    assert r.status_code == 200 and r.json()["status"] == "selecting" and r.json()["error"] is None
    run()
    p = client.get(f"/products/{pid}").json()
    assert p["status"] == "review"
    assert [r["slot"] for r in p["renders"]] == list(range(1, 11))  # one set of slots, not two
    assert all(r["status"] == "done" for r in p["renders"]), [r["error"] for r in p["renders"]]
    assert client.post(f"/products/{pid}/retry").status_code == 409  # only a product whose picking failed
    with dbmod.session(1) as s:
        assert s.scalar(select(AuditLog).where(AuditLog.action == "product.retry")) is not None


def test_rejects_a_bad_upload(app_env):
    client, *_ = app_env
    q = {"kind": "mural", "sku": "EM1", "name": "Waves", "filename": "waves.png"}
    assert client.post("/products", params=q, content=b"not an image").status_code == 409
    assert client.post("/products", params=q | {"filename": "a.gif"}, content=design_png()).status_code == 409
    assert client.post("/products", params=q | {"sku": " "}, content=design_png()).status_code == 409


def test_review_actions(app_env):
    client, run, *_ = app_env
    p = new_product(client, run)
    pid, rs = p["id"], [r for r in p["renders"] if r["status"] != "empty"]
    first, second = rs[0], rs[1]

    # move the mural: re-rendered, decision back to pending, offset kept inside the spare artwork
    client.post(f"/renders/{second['id']}/decision", json={"decision": "approved"})
    r = client.post(f"/renders/{second['id']}/adjust", json={"offset": [0, -9999]}).json()
    moved = next(x for x in r["renders"] if x["id"] == second["id"])
    assert moved["status"] == "queued" and moved["decision"] == "pending"
    run()
    moved = next(x for x in client.get(f"/products/{pid}").json()["renders"] if x["id"] == second["id"])
    spare = moved["mural_in"][1] - 96.0
    assert moved["status"] == "done" and moved["offset"][1] == pytest.approx(-spare, abs=0.05)

    # swap to the first choice offered; the old room becomes a choice to swap back to
    choice = second["alternatives"][0]["mockup_id"]
    r = client.post(f"/renders/{second['id']}/swap", json={"mockup_id": choice})
    assert r.status_code == 200
    run()
    swapped = next(x for x in client.get(f"/products/{pid}").json()["renders"] if x["id"] == second["id"])
    assert swapped["mockup_id"] == choice and swapped["status"] == "done"
    assert second["mockup_id"] in [a["mockup_id"] for a in swapped["alternatives"]]
    assert client.post(f"/renders/{second['id']}/swap", json={"mockup_id": 999}).status_code == 409

    # Etsy shape: the lead stays 4:3; others can change; crops are dragged within the photo
    assert client.post(f"/renders/{first['id']}/adjust", json={"etsy_shape": "square"}).status_code == 409
    r = client.post(f"/renders/{second['id']}/adjust", json={"etsy_shape": "square"}).json()
    sq = next(x for x in r["renders"] if x["id"] == second["id"])
    assert sq["etsy_shape"] == "square"
    x, y, w, h = sq["crops"]["etsy"]
    assert w * W == pytest.approx(h * H, abs=2)
    r = client.post(f"/renders/{second['id']}/adjust", json={"crop": {"platform": "etsy", "x": 5, "y": 0}}).json()
    moved_crop = next(x for x in r["renders"] if x["id"] == second["id"])["crops"]["etsy"]
    assert moved_crop[0] + moved_crop[2] == pytest.approx(1.0) and moved_crop[2] == pytest.approx(w)

    # reject the lead: the next slot becomes the listing's first photo, always 4:3
    client.post(f"/renders/{first['id']}/decision", json={"decision": "rejected"})
    p2 = client.get(f"/products/{pid}").json()
    lead = next(x for x in p2["renders"] if x["lead"])
    assert lead["id"] == second["id"] and lead["etsy_shape"] == "landscape"

    # full size at 100%: the frame at the plate's resolution
    client.post(f"/renders/{second['id']}/full")
    run()
    full = next(x for x in client.get(f"/products/{pid}").json()["renders"] if x["id"] == second["id"])["full"]
    assert full and client.get(f"/products/{pid}/files/{full}").status_code == 200

    n = len([x for x in p2["renders"] if x["status"] == "done" and x["decision"] == "pending"])
    after = client.post(f"/products/{pid}/approve-all").json()
    assert sum(x["decision"] == "approved" for x in after["renders"]) == n
    with dbmod.session(1) as s:
        actions = {a.action for a in s.query(AuditLog)}
    assert {"product.create", "render.move", "render.swap", "render.rejected", "product.approve_all"} <= actions


def test_swap_candidates(app_env):
    # Swap in the viewer (owner, 10 Dec 2026): the best 5 rooms, Show more for the rest, each previewed with the
    # design without changing the slot, on its cleaned room's thumbnail
    client, run, data_dir, *_ = app_env
    p = new_product(client, run)
    second = [r for r in p["renders"] if r["status"] != "empty"][1]
    best = client.get(f"/renders/{second['id']}/choices").json()
    every = client.get(f"/renders/{second['id']}/choices", params={"all": True}).json()
    assert 0 < len(best["choices"]) <= 5 and best["total"] == every["total"] == len(every["choices"])
    assert [c["mockup_id"] for c in every["choices"][: len(best["choices"])]] == [
        c["mockup_id"] for c in best["choices"]
    ]
    assert all(c["try"] is None and c["thumb"] == "thumb_plate.jpg" for c in every["choices"])
    pick = every["choices"][-1]["mockup_id"]
    assert client.post(f"/renders/{second['id']}/try", json={"mockup_ids": [999]}).status_code == 409
    assert client.post(f"/renders/{second['id']}/try", json={"mockup_ids": [pick, pick]}).json()["queued"] == [pick]
    run()
    tried = next(
        c for c in client.get(f"/renders/{second['id']}/choices?all=true").json()["choices"] if c["mockup_id"] == pick
    )
    assert tried["try"] and not tried["failed"]
    img = client.get(f"/products/{p['id']}/files/{tried['try']}")
    assert img.status_code == 200 and cv2.imdecode(np.frombuffer(img.content, np.uint8), 1).shape[1] == 1600
    assert client.post(f"/renders/{second['id']}/try", json={"mockup_ids": [pick]}).json()["queued"] == []  # once
    now_ = next(r for r in client.get(f"/products/{p['id']}").json()["renders"] if r["id"] == second["id"])
    assert now_["mockup_id"] == second["mockup_id"] and now_["version"] == second["version"]  # the slot unchanged
    thumb = client.get(f"/mockups/{pick}/files/thumb_plate.jpg")
    assert thumb.status_code == 200 and (data_dir / "mockups" / str(pick) / "thumb_plate.jpg").is_file()
    assert client.post(f"/renders/{second['id']}/swap", json={"mockup_id": pick}).status_code == 200  # from Show more


def test_a_swap_preview_whose_job_dies_is_marked_failed(app_env):
    # a Swap preview whose job raised before it could say so, or was killed, left its room spinning in Swap for ever
    client, run, *_ = app_env
    p = new_product(client, run)
    second = [r for r in p["renders"] if r["status"] != "empty"][1]
    pick = client.get(f"/renders/{second['id']}/choices").json()["choices"][0]["mockup_id"]
    assert client.post(f"/renders/{second['id']}/try", json={"mockup_ids": [pick]}).json()["queued"] == [pick]
    # the job is lost; RQ runs its failure callback, or the errors watch does for a killed one
    assert jobs.ON_FAILURE["try_room"] is jobs.on_try_failure
    jobs.on_try_failure(SimpleNamespace(args=(second["id"], pick), kwargs={"workspace": 1}), None, None, "killed", None)
    listed = client.get(f"/renders/{second['id']}/choices").json()["choices"]
    choice = next(c for c in listed if c["mockup_id"] == pick)
    assert choice["failed"] and choice["try"] is None
    assert client.post(f"/renders/{second['id']}/try", json={"mockup_ids": [pick]}).json()["queued"] == [pick]


def connect_drive(key: str) -> None:
    with dbmod.session(1) as s:
        s.add(
            DriveConnection(
                google_email="shop@example.com",
                refresh_token_enc=encrypt(key, "refresh-token"),
                output_folder_id="out",
                output_folder_name="Auto-Generated Designs + Mockups",
                connected_by="owner@example.com",
            )
        )


def test_save_to_drive(app_env, monkeypatch):
    client, run, data_dir, _, key = app_env
    p = new_product(client, run)
    pid = p["id"]
    assert client.post(f"/products/{pid}/save").status_code == 409  # nothing approved
    client.post(f"/products/{pid}/approve-all")
    shown = [r for r in p["renders"] if r["status"] != "empty"]
    lead, late = shown[0], shown[3]
    client.post(f"/renders/{late['id']}/decision", json={"decision": "pending"})  # slot 4, left for a later Save
    assert client.post(f"/products/{pid}/save").status_code == 409  # Drive not connected
    connect_drive(key)
    drive = FakeDrive(fail_upload_at=5)  # the two measuring guides, the design on its own and two files go first
    monkeypatch.setattr(products, "writer_for", lambda conn: drive)

    assert client.post(f"/products/{pid}/save").json()["status"] == "saving"
    assert client.post(f"/renders/{p['renders'][0]['id']}/decision", json={"decision": "rejected"}).status_code == 409
    run()
    failed = client.get(f"/products/{pid}").json()
    assert failed["status"] == "review" and "Save failed" in failed["error"] and len(drive.uploads) == 5

    client.post(f"/products/{pid}/save")
    run()
    saved = client.get(f"/products/{pid}").json()
    assert saved["status"] == "saved" and saved["drive_folder"] == "EM1 – Waves (2)"
    n = sum(r["decision"] == "approved" for r in saved["renders"])
    assert len(drive.uploads) == 2 * n + 3  # the retry skipped the 5 files already uploaded
    assert [f[0] for f in drive.folders] == ["EM1 – Waves (2)", "Etsy", "Shopify"]
    etsy = sorted(u[0] for u in drive.uploads if u[1] == "folder-2")
    assert etsy.pop() == "11-how-to-measure.webp"  # the shop's measuring guide (test_measuring_guides)
    assert etsy[0] == "01-living-room-wide.webp" and etsy[2].startswith("03-") and etsy[2].endswith("-detail.webp")
    assert {u[3] for u in drive.uploads} == {"image/webp"}  # WebP by default (owner, 10 Dec 2026)
    # the design on its own, for Shopify (owner, 19 Dec 2026): in Shopify/, resized only, never enlarged
    assert [(u[0], u[1]) for u in drive.uploads if u[0].startswith("00-")] == [("00-design.webp", "folder-3")]
    alone = Image.open(data_dir / "exports" / str(pid) / "Shopify" / "00-design.webp")
    assert alone.format == "WEBP" and alone.size == (450, 900) and alone.info.get("icc_profile")
    # numbered by slot (owner, 10 Dec 2026): slot 4 isn't saved yet, so there's no 04
    assert [e[:2] for e in etsy] == [f"{r['slot']:02d}" for r in saved["renders"] if r["decision"] == "approved"]
    assert "04" not in [e[:2] for e in etsy]
    first = Image.open(io.BytesIO((data_dir / "exports" / str(pid) / "Etsy" / etsy[0]).read_bytes()))
    assert first.format == "WEBP" and first.size == (3000, 2250) and first.info.get("icc_profile")
    shop = Image.open(data_dir / "exports" / str(pid) / "Shopify" / etsy[0])
    assert shop.size == (2048, 2048)
    history = client.get("/products").json()["products"]
    assert history[0]["id"] == pid and history[0]["drive_url"].endswith("folder-1")
    with dbmod.session(1) as s:
        assert s.get(Product, pid).saved_by == "owner@example.com"
        assert all(r.exports_json["etsy"]["drive_file_id"] for r in s.query(Render) if r.decision == "approved")

    # what's in Drive is fixed; the rest can still change and be saved into the same folder (owner, 10 Dec 2026)
    views = {r["id"]: r for r in saved["renders"]}
    assert views[lead["id"]]["saved"] and not views[late["id"]]["saved"] and views[lead["id"]]["lead"]
    assert client.post(f"/products/{pid}/save").status_code == 409  # nothing new approved
    for path, body in (
        ("decision", {"decision": "rejected"}),
        ("swap", {"mockup_id": lead["alternatives"][0]["mockup_id"]}),
        ("adjust", {"crop": {"platform": "shopify", "x": 0.1, "y": 0}}),
    ):
        r = client.post(f"/renders/{lead['id']}/{path}", json=body)
        assert r.status_code == 409 and "saved to Drive" in r.json()["detail"]
    assert client.post(f"/renders/{lead['id']}/full").status_code == 200  # looking at it is fine
    assert client.post(f"/renders/{late['id']}/decision", json={"decision": "approved"}).status_code == 200
    client.put("/settings", json={"export_format": "jpg"})  # switched back to JPG: the next files are JPGs
    assert client.post(f"/products/{pid}/save").json()["status"] == "saving"
    run()
    again = client.get(f"/products/{pid}").json()
    assert again["status"] == "saved" and again["drive_folder"] == "EM1 – Waves (2)"
    assert len(drive.folders) == 3 and len(drive.uploads) == 2 * (n + 1) + 3  # the same folders; two new files
    added = drive.uploads[-2:]
    assert {u[1] for u in added} == {"folder-2", "folder-3"} and {u[0][:3] for u in added} == {"04-"}
    assert all(u[0].endswith(".jpg") and u[3] == "image/jpeg" for u in added)
    assert client.post(f"/products/{pid}/save").status_code == 409


def test_save_finishes_a_half_saved_image(app_env, monkeypatch):
    # a Save that failed between an image's two uploads left it half in Drive: it can't change, but it's still to save,
    # and the next Save uploads the missing file (it used to say "approve another image first" for ever)
    client, run, _, _, key = app_env
    p = new_product(client, run)
    pid, one = p["id"], p["renders"][1]
    client.post(f"/renders/{one['id']}/decision", json={"decision": "approved"})
    connect_drive(key)
    drive = FakeDrive(fail_upload_at=4)  # after the guides and the design, the Etsy file goes; the Shopify one fails
    monkeypatch.setattr(products, "writer_for", lambda conn: drive)
    client.post(f"/products/{pid}/save")
    run()
    p = client.get(f"/products/{pid}").json()
    half = next(r for r in p["renders"] if r["id"] == one["id"])
    assert p["status"] == "review" and "Save failed" in p["error"] and len(drive.uploads) == 4
    assert half["saved"] and half["to_save"]
    assert client.post(f"/renders/{one['id']}/decision", json={"decision": "rejected"}).status_code == 409  # fixed

    with dbmod.session(1) as s:  # its room taken out of the library: it can't be finished, and Save says why
        s.get(Mockup, one["mockup_id"]).state = "excluded"
    r = client.post(f"/products/{pid}/save")
    assert r.status_code == 409 and "can't be finished" in r.json()["detail"]
    with dbmod.session(1) as s:
        s.get(Mockup, one["mockup_id"]).state = "ready"

    assert client.post(f"/products/{pid}/save").json()["status"] == "saving"
    run()
    p = client.get(f"/products/{pid}").json()
    done = next(r for r in p["renders"] if r["id"] == one["id"])
    assert p["status"] == "saved" and done["saved"] and not done["to_save"]
    assert [(u[0][:3], u[1]) for u in drive.uploads[3:]] == [("02-", "folder-2"), ("02-", "folder-3")]  # Etsy, Shopify


def test_measuring_guides(app_env, monkeypatch):
    # "How to measure your wall", one per shop with the product's design (owner, 17 Dec 2026)
    client, run, data_dir, _, key = app_env
    p = new_product(client, run)
    pid = p["id"]
    assert p["guides"] == {"etsy": False, "shopify": False}
    shown = [client.get(f"/products/{pid}/guide/{shop}") for shop in ("etsy", "shopify")]
    assert [Image.open(io.BytesIO(g.content)).size for g in shown] == [(1200, 1200)] * 2
    assert shown[0].content != shown[1].content
    assert client.get(f"/products/{pid}/guide/amazon").status_code == 422

    client.post(f"/renders/{p['renders'][0]['id']}/decision", json={"decision": "approved"})
    connect_drive(key)
    drive = FakeDrive(fail_upload_at=1)  # Etsy's guide goes; Shopify's fails
    monkeypatch.setattr(products, "writer_for", lambda conn: drive)
    client.post(f"/products/{pid}/save")
    run()
    p = client.get(f"/products/{pid}").json()
    assert p["status"] == "review" and p["guides"] == {"etsy": True, "shopify": False}
    client.post(f"/products/{pid}/save")  # pressed again: the rest goes, and Etsy's isn't sent twice
    run()
    p = client.get(f"/products/{pid}").json()
    assert p["status"] == "saved" and p["guides"] == {"etsy": True, "shopify": True}
    sent = [(u[0], u[1]) for u in drive.uploads if "measure" in u[0]]
    assert sent == [("11-how-to-measure.webp", "folder-2"), ("11-how-to-measure.webp", "folder-3")]
    sizes = [Image.open(data_dir / "exports" / str(pid) / k / sent[0][0]).size for k in ("Etsy", "Shopify")]
    assert sizes == [(2250, 2250), (2048, 2048)]


def test_a_product_saved_before_the_guides_gets_none(app_env, monkeypatch):
    client, run, _, _, key = app_env
    p = new_product(client, run)
    pid = p["id"]
    with dbmod.session(1) as s:  # its Drive folders made by an earlier version, which had no guides
        s.get(Product, pid).drive_json = {"folder_id": "f", "folder_name": "EM1", "etsy": "fe", "shopify": "fs"}
    client.post(f"/renders/{p['renders'][0]['id']}/decision", json={"decision": "approved"})
    connect_drive(key)
    drive = FakeDrive()
    monkeypatch.setattr(products, "writer_for", lambda conn: drive)
    client.post(f"/products/{pid}/save")
    run()
    p = client.get(f"/products/{pid}").json()
    assert p["status"] == "saved" and p["guides"] is None
    assert not any("measure" in u[0] for u in drive.uploads)
    # the design on its own goes with its first Save after it was built, whenever the product was made
    assert sorted(u[0][:3] for u in drive.uploads) == ["00-", "01-", "01-"]
    assert client.post(f"/products/{pid}/save").status_code == 409  # nothing left to save


def test_save_checks_the_rooms(app_env, monkeypatch):
    # an approved image is saved only from its room as it was reviewed (non-negotiable 4): a room prepared again sends
    # it back to review, rendered again; a room excluded or gone fails it, to swap or reject; nothing is saved then
    client, run, _, _, key = app_env
    p = new_product(client, run)
    pid = p["id"]
    a, b, c, d = [r for r in p["renders"] if r["slot"] > 1 and not r["crop"]][:4]
    client.post(f"/products/{pid}/approve-all")
    connect_drive(key)
    drive = FakeDrive()
    monkeypatch.setattr(products, "writer_for", lambda conn: drive)
    with dbmod.session(1) as s:
        s.get(Mockup, a["mockup_id"]).prepared_at = now()  # prepared again (a fix) after the image was made
        s.get(Mockup, b["mockup_id"]).state = "excluded"
        s.get(Render, c["id"]).mockup_id = None  # its photo was deleted from Drive, and the mockup with it
    r = client.post(f"/products/{pid}/save").json()
    assert r["status"] == "review" and not drive.uploads
    assert r["error"] == (
        f"Nothing was saved: since approval, slot {a['slot']}'s room was prepared again, slot {b['slot']}'s room "
        f"isn't approved in the library now, slot {c['slot']}'s room was removed from the library. Check them again, "
        "then Save."
    )
    views = {x["id"]: x for x in r["renders"]}
    assert views[a["id"]]["status"] == "queued" and views[a["id"]]["decision"] == "pending"
    assert views[b["id"]]["status"] == views[c["id"]]["status"] == "failed"
    assert views[b["id"]]["decision"] == views[c["id"]]["decision"] == "pending"
    assert views[c["id"]]["error"] == "The room was removed from the library: swap it for another, or reject it."
    assert views[b["id"]]["alternatives"]  # Swap is offered

    run()  # a, from its room as it is now
    client.post(f"/renders/{a['id']}/decision", json={"decision": "approved"})
    for x in (b, c):
        client.post(f"/renders/{x['id']}/decision", json={"decision": "rejected"})
    with dbmod.session(1) as s:  # a re-render from a room taken out of the library since fails too
        s.get(Mockup, d["mockup_id"]).approved_at = None
    client.post(f"/renders/{d['id']}/adjust", json={"offset": [0, -1]})
    run()
    moved = next(x for x in client.get(f"/products/{pid}").json()["renders"] if x["id"] == d["id"])
    assert moved["status"] == "failed" and "isn't approved" in moved["error"]
    client.post(f"/renders/{d['id']}/decision", json={"decision": "rejected"})

    assert client.post(f"/products/{pid}/save").json()["status"] == "saving"
    with dbmod.session(1) as s:  # prepared again after Save was pressed, before its job ran
        s.get(Mockup, a["mockup_id"]).prepared_at = now()
    run()
    p = client.get(f"/products/{pid}").json()
    assert p["status"] == "review" and not drive.uploads
    assert p["error"] == f"Save failed: slot {a['slot']}'s room was prepared again. Save again to check it."
    client.post(f"/products/{pid}/save")  # back to review, rendered again
    run()
    client.post(f"/renders/{a['id']}/decision", json={"decision": "approved"})
    assert client.post(f"/products/{pid}/save").json()["status"] == "saving"
    run()
    p = client.get(f"/products/{pid}").json()
    assert p["status"] == "saved" and p["error"] is None
    approved = [x for x in p["renders"] if x["decision"] == "approved"]
    assert len(drive.uploads) == 2 * len(approved) + 3 and all(x["saved"] for x in approved)


def test_save_says_which_half_saved_image_it_cant_finish(app_env, monkeypatch):
    # an image half in Drive whose room was then taken out of the library can't be finished: Save used to leave it out
    # without a word and call the product saved, even with nothing uploaded when it was the only one
    client, run, _, _, key = app_env
    p = new_product(client, run)
    pid, one = p["id"], p["renders"][1]
    two = next(r for r in p["renders"] if r["status"] == "done" and r["mockup_id"] != one["mockup_id"])
    client.post(f"/renders/{one['id']}/decision", json={"decision": "approved"})
    connect_drive(key)
    drive = FakeDrive(fail_upload_at=4)  # after the guides and the design, the Etsy file goes; the Shopify one fails
    monkeypatch.setattr(products, "writer_for", lambda conn: drive)
    client.post(f"/products/{pid}/save")
    run()
    cant = (
        f"slot {one['slot']} can't be finished: one of its files is in Drive, and its room isn't approved in the "
        "library now"
    )

    assert client.post(f"/products/{pid}/save").json()["status"] == "saving"
    with dbmod.session(1) as s:  # taken out of the library after Save was pressed, before its job ran
        s.get(Mockup, one["mockup_id"]).state = "excluded"
    run()
    p = client.get(f"/products/{pid}").json()
    assert (p["status"], p["error"], len(drive.uploads)) == ("review", f"Save failed: {cant}.", 4)

    client.post(f"/renders/{two['id']}/decision", json={"decision": "approved"})
    assert client.post(f"/products/{pid}/save").json()["status"] == "saving"  # the other one can still be saved
    run()
    p = client.get(f"/products/{pid}").json()
    assert (p["status"], p["error"], len(drive.uploads)) == ("saved", f"Saved the others, but {cant}.", 6)
    assert next(r for r in p["renders"] if r["id"] == one["id"])["to_save"]  # still "Partly saved"


def test_a_change_in_review_clears_the_save_message(app_env, monkeypatch):
    # "Nothing was saved: …" was cleared only by a Save that worked, so on a product saved already, rejecting the slot
    # it named left the red message on the page for good
    client, run, _, _, key = app_env
    p = new_product(client, run)
    pid = p["id"]
    one, two = [r for r in p["renders"] if r["status"] == "done"][:2]
    client.post(f"/renders/{one['id']}/decision", json={"decision": "approved"})
    connect_drive(key)
    monkeypatch.setattr(products, "writer_for", lambda conn: FakeDrive())
    client.post(f"/products/{pid}/save")
    run()
    client.post(f"/renders/{two['id']}/decision", json={"decision": "approved"})
    with dbmod.session(1) as s:
        s.get(Mockup, two["mockup_id"]).prepared_at = now()
    r = client.post(f"/products/{pid}/save").json()
    assert r["status"] == "saved" and r["error"].startswith("Nothing was saved")
    run()  # rendered again from the room as it is now
    client.post(f"/renders/{two['id']}/decision", json={"decision": "rejected"})
    p = client.get(f"/products/{pid}").json()
    assert p["status"] == "saved" and p["error"] is None


def test_a_room_prepared_again_is_framed_again(app_env, monkeypatch):
    # sent back to review because its room was prepared again, a close-up kept its box (and any crop moved by hand)
    # from the old mask; both are worked out again from the room as it is now
    client, run, _, _, key = app_env
    p = new_product(client, run)
    d = next(r for r in p["renders"] if r["crop"] == "detail")
    client.post(f"/renders/{d['id']}/decision", json={"decision": "approved"})
    connect_drive(key)
    monkeypatch.setattr(products, "writer_for", lambda conn: FakeDrive())
    with dbmod.session(1) as s:
        r = s.get(Render, d["id"])
        box = r.params_json["close_up"]
        old = {"close_up": [0.0, 0.0, 0.25, 0.25], "crops": {"shopify": {"box": [0.0, 0.0, 0.1, 0.1]}}}
        r.params_json = r.params_json | old  # as made from the old mask
        s.get(Mockup, d["mockup_id"]).prepared_at = now()
    assert client.post(f"/products/{p['id']}/save").json()["error"].startswith("Nothing was saved")
    run()
    with dbmod.session(1) as s:
        params = s.get(Render, d["id"]).params_json
    assert params["close_up"] == box and "crops" not in params


def test_a_full_size_view_that_fails_is_told(app_env, monkeypatch):
    # a full-size view that failed (or was killed) recorded nothing, so the card's button and the page's refresh
    # waited for it for good; one for a slot whose room is gone was never even tried
    client, run, *_ = app_env
    p = new_product(client, run)
    r = next(x for x in p["renders"] if x["status"] == "done")
    real, failing = products.full_view, [True]

    def full_view(*args):
        if failing:
            raise RuntimeError("out of memory")
        return real(*args)

    monkeypatch.setattr(products, "full_view", full_view)
    client.post(f"/renders/{r['id']}/full")
    with pytest.raises(RuntimeError):
        run()  # the job fails, so it shows under the bell; RQ then runs its failure callback
    jobs.on_render_failure(
        SimpleNamespace(args=(r["id"], r["version"], True), kwargs={"workspace": 1}), None, RuntimeError, "oom", None
    )

    def view():
        return next(x for x in client.get(f"/products/{p['id']}").json()["renders"] if x["id"] == r["id"])

    assert (view()["full_failed"], view()["full"], view()["status"]) == (True, None, "done")  # the slot is unchanged
    failing.clear()
    client.post(f"/renders/{r['id']}/full")  # asked for again
    assert not view()["full_failed"]
    run()
    assert view()["full"] and not view()["full_failed"]

    with dbmod.session(1) as s:  # its room gone from the library
        s.get(Render, r["id"]).mockup_id = None
    res = client.post(f"/renders/{r['id']}/full")
    assert res.status_code == 409 and res.json()["detail"] == "its room was removed from the library"


def test_room_images_carry_their_version(app_env):
    # a room's images are cached for a year, and product pages asked for them without a version, so after the room
    # was prepared again they kept showing its old plate (codebase review W5)
    client, run, *_ = app_env
    r = next(x for x in new_product(client, run)["renders"] if x["status"] == "done")
    with dbmod.session(1) as s:
        stamp = products.prepared_stamp(s.get(Mockup, r["mockup_id"]))
    assert stamp and r["room_prepared_at"] == stamp
    assert r["alternatives"] and all(c["prepared_at"] for c in r["alternatives"])


def test_products_list_has_every_product(app_env):
    # the list used to stop at the newest 200, so older products vanished from it, its search and its tab counts
    client, run, *_ = app_env
    with dbmod.session(1) as s:
        for i in range(205):
            s.add(Product(sku=f"OLD-{i}", name=f"Design {i}", kind="mural", design_file="", design_w=1, design_h=1))
    p = new_product(client, run)
    client.post(f"/products/{p['id']}/approve-all")
    listed = client.get("/products").json()["products"]
    assert len(listed) == 206 and listed[-1]["sku"] == "OLD-0"
    assert (listed[0]["id"], listed[0]["slots"], listed[0]["approved"], listed[0]["busy"]) == (p["id"], 10, 10, 0)
    assert [x["sku"] for x in client.get("/products", params={"q": "old-0"}).json()["products"]] == ["OLD-0"]


class FakeSam:
    """SAM 3 stand-in: a cat asleep at the far left of every room's plate."""

    def __init__(self, *args, **kwargs):
        self.prompts = []

    def segment_many(self, image, prompts):
        from engine.prep.segment import Mask

        self.prompts += prompts
        cat = np.zeros(image.shape[:2], bool)
        cat[480:570, 8:64] = True
        return {p: [Mask(0.9, cat)] for p in prompts}


def test_default_crops_keep_a_pet_whole(app_env, monkeypatch):
    """Owner, 9 Dec 2026: the Shopify crop cut the cat. The room's pet is found once by SAM 3 and kept in every crop."""
    client, run, *_ = app_env
    sam = FakeSam()
    monkeypatch.setenv("FAL_KEY", "test")
    get_settings.cache_clear()
    monkeypatch.setattr(jobs, "FalSam3", lambda *a, **k: sam)
    with dbmod.session(1) as s:
        first = s.scalars(select(Mockup).order_by(Mockup.id)).first()
        first.descriptor_json = {"room": first.descriptor_json["room"] | {"pets": ["cat"]}}
        cat_room = first.id
    p = new_product(client, run)
    assert sam.prompts == ["cat"]  # one call, only for the room with a pet
    with dbmod.session(1) as s:
        subjects = s.get(Mockup, cat_room).descriptor_json["subjects"]
        assert subjects == [{"kind": "cat", "box": [0.01, 0.8, 0.07, 0.15]}]
        r = s.scalars(select(Render).where(Render.product_id == p["id"], Render.mockup_id == cat_room)).first()
        x, y, w, h = r.params_json["default_crops"]["shopify"]
    assert x <= 0.01 and x + w >= 0.08 and y <= 0.8 and y + h >= 0.95
    new_product(client, run, sku="EM2")
    assert sam.prompts == ["cat"]  # kept with the room: not asked again


def test_clean_up_after_30_days(app_env, monkeypatch):
    # 30 days after a product was last saved or changed, its review images, export copies and design file go; the
    # product stays, read-only, with its thumbnail and Drive link, and nothing in Drive is touched (owner, 10 Dec 2026)
    from datetime import timedelta

    from sqlalchemy import update

    from api import cleanup

    client, run, data_dir, _, key = app_env
    saved = new_product(client, run)
    pid = saved["id"]
    client.post(f"/products/{pid}/approve-all")
    connect_drive(key)
    drive = FakeDrive()
    monkeypatch.setattr(products, "writer_for", lambda conn: drive)
    client.post(f"/products/{pid}/save")
    run()
    unsaved = new_product(client, run, sku="EM2")
    busy = new_product(client, run, sku="EM3")
    with dbmod.session(1) as s:
        s.get(Product, busy["id"]).status = "rendering"
    design = data_dir / "designs" / str(pid) / "design.png"
    renders, exports = data_dir / "renders" / str(pid), data_dir / "exports" / str(pid)
    assert design.is_file() and any(renders.iterdir()) and any(exports.rglob("*.webp"))
    uploads = len(drive.uploads)

    with dbmod.session(1) as s:
        assert cleanup.clear_old(s, data_dir)["cleared"] == []  # all made today
    later = now() + timedelta(days=31)
    with dbmod.session(1) as s:  # someone changed a slot of the unsaved one 20 days from now: it stays
        r = s.scalars(select(Render).where(Render.product_id == unsaved["id"])).first()
        s.execute(update(Render).where(Render.id == r.id).values(updated_at=now() + timedelta(days=20)))
    with dbmod.session(1) as s:
        result = cleanup.clear_old(s, data_dir, at=later)
    assert result["cleared"] == [pid] and result["freed_mb"] > 0

    assert not design.exists() and not renders.exists() and not exports.exists()
    assert (data_dir / "designs" / str(pid) / "preview.jpg").is_file()  # the list's thumbnail is made from it
    assert client.get(f"/products/{pid}/thumb").status_code == 200
    assert client.get(f"/products/{pid}/design").status_code == 200
    view = client.get(f"/products/{pid}").json()
    assert view["cleared_at"] and view["status"] == "saved" and view["drive_url"].endswith("folder-1")
    assert all(r["preview"] is None and r["full"] is None and not r["alternatives"] for r in view["renders"])
    shown = next(r for r in view["renders"] if r["status"] == "done")
    for path, body in (
        (f"/renders/{shown['id']}/decision", {"decision": "rejected"}),
        (f"/renders/{shown['id']}/adjust", {"crop": {"platform": "shopify", "x": 0.1, "y": 0}}),
        (f"/renders/{shown['id']}/full", None),
        (f"/products/{pid}/approve-all", None),
        (f"/products/{pid}/save", None),
        (f"/products/{pid}/rename", {"sku": "X", "name": "Y"}),
    ):
        r = client.post(path, json=body)
        assert r.status_code == 409 and "cleared" in r.json()["detail"], (path, r.text)
    assert len(drive.uploads) == uploads  # Drive untouched: the stand-in has no other calls to make

    with dbmod.session(1) as s:
        assert s.scalars(select(AuditLog).where(AuditLog.action == "product.cleared")).one().entity_id == pid
        assert cleanup.clear_old(s, data_dir, at=later)["cleared"] == []  # once only
    with dbmod.session(1) as s:  # 30 days after that change, the unsaved one goes too; a busy one never does
        result = cleanup.clear_old(s, data_dir, at=now() + timedelta(days=51))
    assert result["cleared"] == [unsaved["id"]]
    assert (data_dir / "designs" / str(busy["id"]) / "design.png").is_file()


def test_clean_up_one_product_at_a_time(app_env):
    # each product is cleared and committed on its own: one that fails (here its design file and preview are gone, so
    # its thumbnail can't be made) used to roll back the others after their files were deleted, and stop the rest.
    # Now it's skipped, the others are cleared, and the run fails at the end, so it shows under the bell.
    from datetime import timedelta

    from api import cleanup

    client, run, data_dir, *_ = app_env
    a, b, c = (new_product(client, run, sku=sku)["id"] for sku in ("EM1", "EM2", "EM3"))
    for name in ("design.png", "preview.jpg"):
        (data_dir / "designs" / str(b) / name).unlink()
    with dbmod.session(1) as s, pytest.raises(RuntimeError) as failed:
        cleanup.clear_old(s, data_dir, at=now() + timedelta(days=31))
    assert str(failed.value) == f"couldn't clear product #{b} (the design file is missing); 2 other(s) cleared"
    with dbmod.session(1) as s:
        assert [s.get(Product, i).cleared_at is not None for i in (a, b, c)] == [True, False, True]
    assert not (data_dir / "renders" / str(a)).exists() and not (data_dir / "renders" / str(c)).exists()
    assert (data_dir / "renders" / str(b)).is_dir()  # left as it was, for the next run
    assert client.get(f"/products/{a}").json()["cleared_at"]
