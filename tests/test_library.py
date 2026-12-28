"""Phase 2 library: migrations, Drive sync, preparation into DATA_DIR (offline, with the demo's stored SAM masks),
the admin's fixes, and the API's gate. Runs on SQLite, and in the build gate on Postgres too (tests/database.py)."""

import hashlib
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from rq import Retry

from api import db as dbmod
from api import queue
from api.library import lazy_thumb, prepare_one, reap_stale, sync_listing
from api.main import app
from api.models import Mockup, now
from api.products import _write_preview
from engine.ai import AIError, AIUnavailable
from engine.prep.fix import Fix, validate
from engine.prep.segment import StoredSegmenter
from engine.template import TEMPLATE_VERSION, Template
from tests import database
from worker import jobs as worker_jobs

ROOT = Path(__file__).resolve().parents[1]
DEMO = (ROOT / "reference" / "demo_mockup.png").read_bytes()
DEMO_MD5 = hashlib.md5(DEMO).hexdigest()
TOKEN = "test-token"


@pytest.fixture
def env(tmp_path, monkeypatch):
    yield from database.use(tmp_path, monkeypatch, INTERNAL_API_TOKEN=TOKEN)


def listing(*files):
    return [
        {
            "id": i,
            "path": name if "/" in name else f"For murals/{name}",
            "md5Checksum": md5,
            "mimeType": "image/png",
            "imageMediaMetadata": {"width": 10},
        }
        for i, name, md5 in files
    ]


class FakeDrive:
    def __init__(self, data=DEMO):
        self.data, self.downloads = data, 0

    def download(self, file_id):
        self.downloads += 1
        return self.data


def add(**kw) -> int:
    with dbmod.session(1) as s:
        m = Mockup(
            drive_file_id=kw.pop("drive_file_id", "f1"),
            drive_md5=kw.pop("drive_md5", DEMO_MD5),
            name=kw.pop("name", "room.png"),
            issues_json=[],
            descriptor_json={},
            metrics_json={},
            **kw,
        )
        s.add(m)
        s.flush()
        return m.id


@pytest.mark.database
def test_migration_matches_models(tmp_path):
    cfg = Config(str(ROOT / "api" / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", dbmod.sqlalchemy_url(database.fresh_url(tmp_path)).replace("%", "%%"))
    cfg.attributes["configure_logger"] = False
    command.upgrade(cfg, "head")
    command.check(cfg)  # raises if the models and the migrations differ
    command.downgrade(cfg, "base")


def test_sync_records_new_changed_removed(env):
    with dbmod.session(1) as s:
        r = sync_listing(s, listing(("a", "A.png", "1"), ("b", "B.png", "2")), auto_prepare=False)
    assert (r.new, r.to_prepare) == (2, {})
    with dbmod.session(1) as s:
        a = s.query(Mockup).filter_by(drive_file_id="a").one()
        a.state, a.template_dir, a.template_version = "ready", "mockups/1", TEMPLATE_VERSION
        a.approved_at, a.fix_json = a.created_at, {"ceiling_in": 100}
    with dbmod.session(1) as s:  # a changed, b gone, c new
        r = sync_listing(s, listing(("a", "A2.png", "9"), ("c", "C.png", "3")), auto_prepare=True)
    assert (r.new, r.changed, r.renamed, r.removed) == (1, 1, 1, 1)
    with dbmod.session(1) as s:
        a = s.query(Mockup).filter_by(drive_file_id="a").one()
        assert (a.state, a.approved_at, a.fix_json) == ("new", None, None)
        assert s.query(Mockup).filter_by(drive_file_id="b").one_or_none() is None  # gone from Drive: deleted
        c = s.query(Mockup).filter_by(drive_file_id="c").one()
        assert sorted(r.to_prepare) == sorted([a.id, c.id])  # a was prepared before; c by auto_prepare
    assert len(r.removed_ids) == 1
    with dbmod.session(1) as s:  # b comes back: a new mockup
        r = sync_listing(s, listing(("a", "A2.png", "9"), ("b", "B.png", "2"), ("c", "C.png", "3")), False)
    assert (r.new, r.removed) == (1, 0)
    with dbmod.session(1) as s:  # an empty listing (the folder unshared by mistake) deletes nothing
        r = sync_listing(s, [], False)
        assert r.removed == 0 and s.query(Mockup).count() == 3
    with dbmod.session(1) as s:  # a mockup still preparing waits for the next sync
        s.query(Mockup).filter_by(drive_file_id="c").one().state = "preparing"
    with dbmod.session(1) as s:
        r = sync_listing(s, listing(("a", "A2.png", "9")), False)
    assert r.removed == 1  # b; c is preparing


def test_sync_reprepares_older_templates(env):
    old = add(drive_file_id="a", drive_md5="1", state="ready", template_dir="x", template_version=TEMPLATE_VERSION - 1)
    add(drive_file_id="b", drive_md5="2", state="ready", template_dir="y", template_version=TEMPLATE_VERSION)
    with dbmod.session(1) as s:
        r = sync_listing(s, listing(("a", "room.png", "1"), ("b", "room.png", "2")), auto_prepare=False)
    assert r.to_prepare == {old: old}  # its number, by its id: the same for Funky's


def test_reap_stale(env):
    lost, waiting = add(drive_file_id="a", state="preparing"), add(drive_file_id="b", state="preparing")
    with dbmod.session(1) as s:
        assert reap_stale(s, lambda mid: "queued" if mid == waiting else None) == 1
    with dbmod.session(1) as s:
        assert s.get(Mockup, lost).state == "failed"
        assert s.get(Mockup, waiting).state == "preparing"


def _prepare(mid, data_dir):
    sam = StoredSegmenter(ROOT / "tests/fixtures/demo_sam")
    return prepare_one(1, mid, drive=FakeDrive(), sam=sam, ai=None, data_dir=data_dir)


@pytest.fixture
def prepared(env):
    mid = add()
    data_dir = env / "data"
    assert _prepare(mid, data_dir) == "ready"
    return mid, data_dir


def test_prepare_writes_template_and_previews(prepared):
    mid, data_dir = prepared
    d = data_dir / "mockups" / str(mid)
    for f in ("original.png", "plate.png", "template.npz", "meta.json", "preview_checker.jpg", "thumb.jpg"):
        assert (d / f).is_file(), f
    with dbmod.session(1) as s:
        m = s.get(Mockup, mid)
        assert m.template_version == TEMPLATE_VERSION and m.template_dir == f"mockups/{mid}"
        assert len(m.metrics_json["wall_corners"]) == 4
    assert Template.load(d).px_per_in == pytest.approx(18.2, abs=0.2)


def test_fix_ceiling_rescales(prepared):
    mid, data_dir = prepared
    with dbmod.session(1) as s:
        s.get(Mockup, mid).fix_json = {"ceiling_in": 120}
    _prepare(mid, data_dir)
    tpl = Template.load(data_dir / "mockups" / str(mid))
    assert tpl.wall_h_in == 120
    assert tpl.px_per_in == pytest.approx(18.2 * 96 / 120, abs=0.2)


def test_fix_brush_removes_wall(prepared):
    mid, data_dir = prepared
    with dbmod.session(1) as s:  # remove a disc of open wall (x 400, y 600 of 1856 × 2464)
        s.get(Mockup, mid).fix_json = {"strokes": [{"mode": "remove", "r": 0.02, "points": [[400 / 1856, 600 / 2464]]}]}
    _prepare(mid, data_dir)
    tpl = Template.load(data_dir / "mockups" / str(mid))
    assert tpl.alpha[600, 400] == 0
    assert tpl.alpha[1000, 400] == 1


def test_fix_corners_replace_geometry(prepared):
    mid, data_dir = prepared
    corners = [[0.05, 0.08], [0.95, 0.08], [0.95, 0.78], [0.05, 0.78]]
    with dbmod.session(1) as s:
        s.get(Mockup, mid).fix_json = {"corners": corners}
    _prepare(mid, data_dir)
    with dbmod.session(1) as s:
        m = s.get(Mockup, mid)
        assert m.metrics_json["scale_source"] == "corners"
        assert m.metrics_json["wall_corners"][0] == pytest.approx([0.05 * 1856, 0.08 * 2464], abs=1)
    tpl = Template.load(data_dir / "mockups" / str(mid))
    assert tpl.px_per_in == pytest.approx(0.70 * 2464 / 96, rel=0.01)


def test_fix_clears_its_issues():
    fix = Fix.from_json({"strokes": [{"mode": "add", "r": 0.01, "points": [[0.5, 0.5]]}]})
    assert {"key_failed", "edge_sliver"} <= fix.cleared()
    assert "plate_changed_room" not in fix.cleared()
    assert Fix.from_json({}) is None


def test_fix_accepts_only_what_the_owner_judged():
    fix = Fix.from_json({"accept": ["plate_changed_room"]})
    assert fix.kinds() == ["accept"] and fix.cleared() == {"plate_changed_room"}
    assert validate({"accept": ["plate_changed_room", "plate_changed_room"]}) == {"accept": ["plate_changed_room"]}
    with pytest.raises(ValueError):
        validate({"accept": ["not_a_room"]})  # what the photo is can't be accepted away


def test_fix_soft_edges_round_trips():
    assert Fix.from_json({"soft_edges": True}).kinds() == ["soft_edges"]
    assert validate({"soft_edges": True}) == {"soft_edges": True}
    assert validate({"soft_edges": False}) == {}
    assert Fix.from_json({"sharp_edges": True}) is None and validate({"sharp_edges": True}) == {}  # now the default


def test_fix_brush_raster_order():
    fix = Fix(
        strokes=[
            {"mode": "add", "r": 0.1, "points": [[0.5, 0.5]]},
            {"mode": "remove", "r": 0.05, "points": [[0.5, 0.5]]},
        ]
    )
    b = fix.brush((100, 100))
    assert b[50, 50] == -1 and b[50, 42] == 1 and b[0, 0] == 0
    assert fix.wall_zone((100, 100)) is None
    wall = {"mode": "wall", "r": 0.02, "points": [[0.5, 0.5]]}
    last = Fix(strokes=[*fix.strokes, wall])  # by colour again, inside what was removed
    assert last.wall_zone((100, 100))[50, 50] and last.brush((100, 100))[50, 50] == 0
    first = Fix(strokes=[wall, *fix.strokes])  # removed afterwards: no longer by colour
    assert not first.wall_zone((100, 100)).any() and first.brush((100, 100))[50, 50] == -1


@pytest.mark.parametrize(
    "bad",
    [
        {"corners": [[0, 0], [1, 0], [1, 1]]},
        {"ceiling_in": 20},
        {"strokes": [{"mode": "paint", "r": 0.01, "points": [[0.5, 0.5]]}]},
        {"strokes": [{"mode": "add", "r": 0.5, "points": [[0.5, 0.5]]}]},
    ],
)
def test_fix_validation(bad):
    with pytest.raises(ValueError):
        validate(bad)


@pytest.fixture
def client(env, monkeypatch):
    queued = []
    plates = []  # the ones asked for with a new plate

    def enqueue(ws, mid, number, was, *, paid, new_plate=False):
        queued.append(mid)
        plates.extend([mid] if new_plate else [])

    monkeypatch.setattr(queue, "enqueue_prepare", enqueue)
    monkeypatch.setattr(queue, "is_preparing", lambda mid: False)
    monkeypatch.setattr(queue, "job_status", lambda job_id: "queued")
    c = TestClient(
        app, headers={"Authorization": f"Bearer {TOKEN}", "X-User-Email": "Owner@Example.com"} | database.OPEN
    )
    c.queued, c.plates = queued, plates
    return c


def test_api_needs_token(env):
    assert TestClient(app).get("/mockups").status_code == 401
    assert TestClient(app).get("/health").status_code == 200


def test_api_approve_only_ready(client):
    ready, fix = add(drive_file_id="a", state="ready"), add(drive_file_id="b", state="needs_fix")
    assert client.post(f"/mockups/{fix}/approve").status_code == 409
    r = client.post(f"/mockups/{ready}/approve")
    assert r.status_code == 200 and r.json()["selectable"]
    with dbmod.session(1) as s:
        assert s.get(Mockup, ready).approved_by == "owner@example.com"
    counts = client.get("/mockups").json()["counts"]
    assert counts["approved"] == 1 and counts["all"] == 2


def test_api_size_looks_right_makes_an_estimated_room_ready(client):
    notes = ["ceiling_estimated", "ceiling_not_visible", "floor_not_visible", "framed_area"]
    mid = add(state="needs_fix", template_dir="mockups/1", confidence=0.75)
    other = add(drive_file_id="b", state="needs_fix", template_dir="mockups/2", confidence=0.75)
    with dbmod.session(1) as s:
        s.get(Mockup, mid).issues_json = notes
        s.get(Mockup, other).issues_json = ["floor_not_visible", "wall_too_tall"]  # a wrong size, not an estimate
    cards = {m["id"]: m for m in client.get("/mockups").json()["mockups"]}
    assert cards[mid]["size_only"] and not cards[other]["size_only"]
    assert client.post(f"/mockups/{other}/size-ok").status_code == 409
    assert client.post(f"/mockups/{mid}/approve").status_code == 409
    card = client.post(f"/mockups/{mid}/size-ok").json()
    assert (card["state"], card["issues"], card["confidence"]) == ("ready", ["framed_area"], 1.0)
    assert not card["approved"] and not card["fixed"] and not card["size_only"]  # approving is still a step of its own
    assert client.queued == []  # nothing in the picture changes, so nothing is prepared again
    assert client.post(f"/mockups/{mid}/approve").json()["selectable"]
    with dbmod.session(1) as s:
        m = s.get(Mockup, mid)
        assert set(notes) - {"framed_area"} <= Fix.from_json(m.fix_json).cleared()  # and at the next preparation
        assert m.metrics_json["issues_cleared"] == ["ceiling_estimated", "ceiling_not_visible", "floor_not_visible"]


@pytest.mark.parametrize("issue", ["plate_changed_room", "key_failed", "edge_leak", "scale_unknown"])
def test_api_size_looks_right_never_passes_a_real_fault(client, issue):
    mid = add(state="needs_fix", template_dir="mockups/1")
    with dbmod.session(1) as s:
        s.get(Mockup, mid).issues_json = ["floor_not_visible", issue]
    assert client.post(f"/mockups/{mid}/size-ok").status_code == 409


def changed_room(issues=("ceiling_estimated", "plate_changed_room"), **kw) -> int:
    mid = add(**{"state": "needs_fix", "template_dir": "mockups/1", "plate_kind": "upscaled", "confidence": 0.6} | kw)
    with dbmod.session(1) as s:
        s.get(Mockup, mid).issues_json = list(issues)
    return mid


def test_api_room_looks_right_settles_a_false_alarm(client):
    mid = changed_room(fix_json={"strokes": [{"mode": "add", "r": 0.01, "points": [[0.5, 0.5]]}]})
    assert client.get(f"/mockups/{mid}").json()["room_check"]
    assert client.post(f"/mockups/{mid}/approve").status_code == 409
    card = client.post(f"/mockups/{mid}/room-ok").json()
    assert (card["state"], card["issues"], card["approved"]) == ("ready", ["ceiling_estimated"], False)
    assert not card["room_check"] and client.queued == []  # the picture stays, so nothing is prepared again
    assert client.post(f"/mockups/{mid}/room-ok").status_code == 409
    assert client.post(f"/mockups/{mid}/approve").json()["selectable"]
    with dbmod.session(1) as s:
        m = s.get(Mockup, mid)
        assert "plate_changed_room" in Fix.from_json(m.fix_json).cleared()  # and at the next preparation
        assert m.fix_json["strokes"] and m.metrics_json["issues_cleared"] == ["plate_changed_room"]


def test_api_room_looks_right_leaves_everything_else_that_is_wrong(client):
    mid = changed_room(["edge_leak", "plate_changed_room"], state="excluded", plate_kind="clean")  # by its score
    card = client.post(f"/mockups/{mid}/room-ok").json()
    assert (card["state"], card["issues"]) == ("needs_fix", ["edge_leak"])
    assert client.post(f"/mockups/{mid}/approve").status_code == 409


@pytest.mark.parametrize(
    "kw",
    [
        {"plate_kind": "original"},  # no AI copy to compare: the old wallpaper may still be on the wall
        {"issues": ["edge_leak"]},
        {"state": "excluded", "excluded_by": "me"},
        {"state": "preparing"},
    ],
)
def test_api_room_looks_right_is_only_for_that_check(client, kw):
    mid = changed_room(**kw)
    assert not client.get(f"/mockups/{mid}").json()["room_check"]
    assert client.post(f"/mockups/{mid}/room-ok").status_code == 409


def test_api_exclude_then_prepare_clears_it(client):
    mid = add(state="ready", template_dir="mockups/1")
    assert client.post(f"/mockups/{mid}/exclude", json={"reason": "not our style"}).json()["state"] == "excluded"
    r = client.post(f"/mockups/{mid}/prepare")
    assert r.json()["state"] == "preparing" and not r.json()["excluded_by_admin"]
    assert client.queued == [mid]


def test_api_new_plate_only_when_asked_and_drops_what_was_accepted_on_the_old_one(client):
    mid = add(state="needs_fix", template_dir="mockups/1", fix_json={"accept": ["plate_changed_room"]}, fixed_by="me")
    assert client.post(f"/mockups/{mid}/prepare").status_code == 200  # no body: from the record, as ever
    assert (client.queued, client.plates) == ([mid], [])
    assert client.post(f"/mockups/{mid}/prepare", json={"new_plate": True}).status_code == 409  # still preparing
    with dbmod.session(1) as s:
        m = s.get(Mockup, mid)
        assert m.fix_json == {"accept": ["plate_changed_room"]}
        m.state = "needs_fix"
    assert client.post(f"/mockups/{mid}/prepare", json={"new_plate": True}).json()["state"] == "preparing"
    assert client.plates == [mid]
    with dbmod.session(1) as s:
        m = s.get(Mockup, mid)
        assert (m.fix_json, m.fixed_by) == (None, None)
        m.state, m.fix_json = "needs_fix", {"ceiling_in": 100, "accept": ["edge_leak"]}
    client.post(f"/mockups/{mid}/prepare", json={"new_plate": True})
    with dbmod.session(1) as s:
        assert s.get(Mockup, mid).fix_json == {"ceiling_in": 100}


def test_queue_passes_new_plate_to_the_job(monkeypatch):
    jobs, cleared = [], []
    monkeypatch.setattr(queue, "redis", lambda: SimpleNamespace(hdel=lambda *a: cleared.append(a)))
    monkeypatch.setattr(queue, "job_status", lambda job_id: None)
    monkeypatch.setattr(queue, "Queue", lambda *a, **kw: SimpleNamespace(enqueue=lambda *a, **kw: jobs.append((a, kw))))
    queue.enqueue_prepare(1, 7, 7, {"state": "new"}, paid=True)
    queue.enqueue_prepare(1, 8, 8, {"state": "ready"}, paid=False, new_plate=True)
    assert [a for a, _ in jobs] == [("worker.jobs.prepare", 7), ("worker.jobs.prepare", 8)]  # the id stays args[0]
    assert "new_plate" not in jobs[0][1] and jobs[1][1]["new_plate"] is True
    assert [(kw["was"], kw["paid"]) for _, kw in jobs] == [({"state": "new"}, True), ({"state": "ready"}, False)]
    assert jobs[0][1]["description"] == "prepare mockup 7"  # what RQ logs: not who approved it, in `was`
    # RQ would count an earlier run's retries against this one's
    assert cleared == [("rq:job:prepare-7", "number_of_retries"), ("rq:job:prepare-8", "number_of_retries")]


@pytest.fixture
def ai_down(env, monkeypatch):
    """worker.jobs.prepare on a new mockup with the AI service down: call it with the retries the job has had."""

    class Down:
        def describe(self, image, prompt, schema):
            raise AIUnavailable("The AI service is temporarily unavailable")

    monkeypatch.setattr(worker_jobs, "load_service_account", lambda s: None)
    monkeypatch.setattr(worker_jobs, "DriveReader", lambda account: FakeDrive())
    monkeypatch.setattr(worker_jobs, "FalSam3", lambda *a, **kw: None)
    monkeypatch.setattr(worker_jobs, "make_provider", lambda *a, **kw: Down())
    mid = add(state="preparing", drive_md5=DEMO_MD5)

    def run(retries):
        monkeypatch.setattr(worker_jobs, "get_current_job", lambda: SimpleNamespace(number_of_retries=retries))
        return worker_jobs.prepare(mid, workspace=1)

    return mid, run


def test_prepare_waits_and_tries_again_while_the_ai_is_down(ai_down):
    mid, run = ai_down
    for retries in (None, 1, 2):  # RQ has no count before the first retry
        again = run(retries)
        assert isinstance(again, Retry) and (again.max, again.intervals) == (3, [60, 300, 900])
        with dbmod.session(1) as s:
            assert (s.get(Mockup, mid).state, s.get(Mockup, mid).error) == ("preparing", None)
    with pytest.raises(AIUnavailable):  # the last try raises: RQ wouldn't run the failure callback for a Retry
        run(3)
    with dbmod.session(1) as s:
        m = s.get(Mockup, mid)
        assert m.state == "failed"
        assert m.error == "The AI service is temporarily unavailable. Prepare again later."


def test_prepare_fails_at_once_on_any_other_error(ai_down, monkeypatch):
    mid, run = ai_down

    class Broke:
        def describe(self, image, prompt, schema):
            raise AIError("kie: HTTP 200 code 402: no credits")

    monkeypatch.setattr(worker_jobs, "make_provider", lambda *a, **kw: Broke())
    with pytest.raises(AIError):
        run(None)
    with dbmod.session(1) as s:
        assert s.get(Mockup, mid).error == "AIError: kie: HTTP 200 code 402: no credits"


def test_api_says_when_a_waiting_preparation_is_tried_again(client, monkeypatch):
    mid = add(state="preparing")
    at = datetime(2026, 12, 16, 12, 5, tzinfo=UTC)
    monkeypatch.setattr(queue, "job_status", lambda job_id: "scheduled")
    monkeypatch.setattr(queue, "prepare_retry_at", lambda mockup_id: at)
    card = client.get(f"/mockups/{mid}").json()
    assert (card["job"], card["retry_at"], card["started_at"]) == ("scheduled", at.isoformat(), None)


def test_api_fix_merges_and_queues(client):
    mid = add(state="needs_fix", template_dir="mockups/1")
    stroke = {"mode": "add", "r": 0.01, "points": [[0.5, 0.5]]}
    assert client.post(f"/mockups/{mid}/fix", json={"ceiling_in": 108, "strokes": [stroke]}).status_code == 200
    with dbmod.session(1) as s:
        s.get(Mockup, mid).state = "needs_fix"
    assert client.post(f"/mockups/{mid}/fix", json={"strokes": [stroke]}).status_code == 200
    with dbmod.session(1) as s:
        m = s.get(Mockup, mid)
        assert m.fix_json["ceiling_in"] == 108 and len(m.fix_json["strokes"]) == 2
        assert m.fixed_by == "owner@example.com"
    assert client.post(f"/mockups/{mid}/fix", json={"ceiling_in": 70}).status_code == 409  # still preparing
    with dbmod.session(1) as s:
        s.get(Mockup, mid).state = "needs_fix"
    assert client.post(f"/mockups/{mid}/fix", json={"ceiling_in": 5}).status_code == 422


def test_api_soft_edges_switch_on_and_off(client):
    mid = add(state="ready", template_dir="mockups/1", fix_json={"sharp_edges": True, "ceiling_in": 100})

    def send(body):
        assert client.post(f"/mockups/{mid}/fix", json=body).status_code == 200
        with dbmod.session(1) as s:
            m = s.get(Mockup, mid)
            m.state = "ready"
            return m.fix_json

    assert send({"soft_edges": True}) == {"ceiling_in": 100, "soft_edges": True}
    assert send({"ceiling_in": 108}) == {"ceiling_in": 108, "soft_edges": True}  # another fix leaves it on
    assert send({"soft_edges": False}) == {"ceiling_in": 108}


def test_api_prepare_next_new(client):
    ids = [add(drive_file_id=c, name=f"{c}.png", state="new") for c in "cab"]
    add(drive_file_id="d", name="d.png", state="ready")
    r = client.post("/mockups/prepare", json={"limit": 2})
    assert r.json()["queued"] == sorted([ids[1], ids[2]])  # a and b, by name


def test_api_card_shows_real_wallpaper(client, env):
    mural = add(drive_file_id="m", name="For murals/a.png", state="ready")
    plain = add(drive_file_id="p", name="For patterns/b.png", state="new")
    folder = env / "data" / "mockups" / str(mural)
    folder.mkdir(parents=True)
    cv2.imwrite(str(folder / "thumb.jpg"), np.zeros((48, 64, 3), np.uint8))
    cards = {m["id"]: m for m in client.get("/mockups").json()["mockups"]}
    assert cards[mural]["thumb"] == "thumb.jpg" and cards[plain]["thumb"] is None  # no review render yet
    cv2.imwrite(str(folder / "preview_mural.jpg"), np.zeros((1200, 1600, 3), np.uint8))
    assert client.get(f"/mockups/{mural}").json()["thumb"] == "thumb_mural.jpg"
    img = client.get(f"/mockups/{mural}/files/thumb_mural.jpg")
    assert img.status_code == 200 and cv2.imdecode(np.frombuffer(img.content, np.uint8), 1).shape[1] == 640


def test_sync_a_moved_photo_keeps_its_approval(env):
    """Moved to another folder in Drive (For murals to Universal), a photo keeps its file ID."""
    mid = add(drive_file_id="a", drive_md5="1", name="For murals/a.png", state="ready", approved_at=now())
    with dbmod.session(1) as s:
        r = sync_listing(s, listing(("a", "Universal/a.png", "1")), auto_prepare=False)
        assert (r.renamed, r.new, r.changed, r.removed) == (1, 0, 0, 0)
    with dbmod.session(1) as s:
        m = s.get(Mockup, mid)
        assert (m.name, m.state, m.selectable) == ("Universal/a.png", "ready", True)


def test_images_asked_for_at_once_are_each_made_whole(tmp_path):
    """The page asks for its images together, and two that make the same one wrote to the same temporary file: one of
    them then found it gone."""
    photo = np.zeros((900, 1200, 3), np.uint8)
    cv2.imwrite(str(tmp_path / "preview_plate.jpg"), photo)
    makers = {
        "thumb_plate.jpg": lambda path: lazy_thumb(tmp_path, path.name),
        "preview.jpg": lambda path: _write_preview(path, photo),
    }
    for name, make in makers.items():
        for _ in range(10):
            (tmp_path / name).unlink(missing_ok=True)
            with ThreadPoolExecutor(4) as ex:
                list(ex.map(make, [tmp_path / name] * 4))  # raises what any of them did
            assert cv2.imread(str(tmp_path / name)) is not None
    assert not list(tmp_path.glob(".*"))


def test_api_universal_card_shows_the_pattern(client, env):
    """A wrong wall size shows on a pattern, not on a mural, so that's what a universal mockup is approved on."""
    mid = add(drive_file_id="u", name="Universal/a.png", state="ready")
    folder = env / "data" / "mockups" / str(mid)
    folder.mkdir(parents=True)
    cv2.imwrite(str(folder / "preview_mural.jpg"), np.zeros((120, 160, 3), np.uint8))
    assert client.get(f"/mockups/{mid}").json()["thumb"] == "thumb_mural.jpg"  # no pattern render
    cv2.imwrite(str(folder / "preview_pattern.jpg"), np.zeros((120, 160, 3), np.uint8))
    assert client.get(f"/mockups/{mid}").json()["thumb"] == "thumb_pattern.jpg"


def test_api_preparing_card_and_reason(client):
    mid = add(state="ready", template_dir="mockups/1")
    client.post(f"/mockups/{mid}/exclude", json={"reason": "not our style"})
    card = client.get("/mockups").json()["mockups"][0]
    assert card["exclude_reason"] == "not our style" and card["job"] is None
    card = client.post(f"/mockups/{mid}/prepare").json()
    assert card["job"] == "queued" and card["started_at"] is None and card["exclude_reason"] is None


def test_api_sync_says_what_changed(client, monkeypatch):
    monkeypatch.setattr(queue, "sync_drive", lambda ws, wait: ("done", {"listed": 3, "new": 1}))
    assert client.post("/mockups/sync").json() == {"status": "done", "result": {"listed": 3, "new": 1}}


def test_sync_polls_for_the_result(monkeypatch):
    from rq.results import Result

    answers = [None, None, SimpleNamespace(type=Result.Type.SUCCESSFUL, return_value={"new": 2})]
    job = SimpleNamespace(latest_result=lambda: answers.pop(0))  # a non-blocking read each time
    monkeypatch.setattr(queue, "redis", lambda: None)
    monkeypatch.setattr(queue, "Queue", lambda *a, **kw: SimpleNamespace(enqueue=lambda *a, **kw: job))
    monkeypatch.setattr(queue.time, "sleep", lambda s: None)
    assert queue.sync_drive(1, wait=20) == ("done", {"new": 2})
    job.latest_result = lambda: None
    assert queue.sync_drive(1, wait=0) == ("waiting", None)


def test_api_settings(client):
    assert client.get("/settings").json()["auto_prepare"] is False
    assert client.put("/settings", json={"auto_prepare": True}).json()["auto_prepare"] is True
    assert client.get("/settings").json()["pattern_repeat_in"] == 28
    assert client.put("/settings", json={"pattern_repeat_in": 27.5}).json()["pattern_repeat_in"] == 27.5
    assert client.put("/settings", json={"pattern_repeat_in": 1}).status_code == 422
    names = {"etsy_shop_name": "Lotus Wallpapers", "shopify_shop_name": "Funky Designs"}
    kept = {"pattern_repeat_in": 27.5, "auto_prepare": True, "export_format": "webp"} | names
    assert client.get("/settings").json() == kept  # and not the Shopify claims, which have a page of their own
    assert client.put("/settings", json={"etsy_shop_name": "  New   Name "}).json()["etsy_shop_name"] == "New Name"
    assert client.put("/settings", json={"export_format": "jpg"}).json()["export_format"] == "jpg"
    assert client.put("/settings", json={"export_format": "png"}).status_code == 422


def test_api_about(client):
    a = client.get("/about").json()
    assert a["slots"][0] == {"slot": 1, "need": "wide", "label": "Wide room, best match"} and len(a["slots"]) == 10
    assert a["exports"]["etsy"]["landscape"] == [3000, 2250] and a["exports"]["shopify"] == [2048, 2048]
    assert (a["ceiling_in"], a["suits"]) == (96.0, 0.6)
    assert not {"version", "ai", "disk"} & set(a)  # the server's own: on /admin alone


def test_preview_files_served(client, prepared):
    mid, _ = prepared
    r = client.get(f"/mockups/{mid}/files/thumb.jpg")
    assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg"
    assert client.get(f"/mockups/{mid}/files/meta.json").status_code == 404
    d = client.get(f"/mockups/{mid}").json()
    assert d["plate_size"] == [1856, 2464] and len(d["corners"]) == 4
    assert np.allclose(
        d["corners"][0],
        [d["metrics"]["wall_corners"][0][0] / 1856, d["metrics"]["wall_corners"][0][1] / 2464],
        atol=1e-3,
    )


def test_thumbnail_before_preparation(client, env):
    from api.library import make_thumbnail

    mid = add(state="new")
    data_dir = env / "data"
    assert client.get("/mockups").json()["mockups"][0]["thumb"] is None
    drive = FakeDrive()
    assert make_thumbnail(1, mid, drive=drive, data_dir=data_dir)
    assert not make_thumbnail(1, mid, drive=drive, data_dir=data_dir)  # once only
    assert drive.downloads == 1
    assert client.get("/mockups").json()["mockups"][0]["thumb"] == "thumb_original.jpg"
    assert client.get(f"/mockups/{mid}/files/thumb_original.jpg").status_code == 200
    assert "preview_original.jpg" in client.get(f"/mockups/{mid}").json()["files"]
    # preparing reuses the downloaded original, and the grid then shows the checkerboard
    assert _prepare(mid, data_dir) == "ready"
    assert client.get("/mockups").json()["mockups"][0]["thumb"] == "thumb.jpg"


class CountingSegmenter:
    def __init__(self):
        self.inner, self.asked = StoredSegmenter(ROOT / "tests/fixtures/demo_sam"), 0

    def segment_many(self, image, prompts):
        self.asked += len(prompts)
        return self.inner.segment_many(image, prompts)


def test_record_replays_model_answers(env):
    from engine.prep.record import Record, RecordedSegmenter

    plate = cv2.imread(str(ROOT / "reference" / "demo_mockup.png"))
    sam = CountingSegmenter()
    rec = RecordedSegmenter(sam, Record(env / "record"))
    first = rec.segment_many(plate, ["wall", "floor"])
    assert sam.asked == 2
    # the same photo, a level off here and there (another CPU's resize): replayed, not asked again
    noisy = np.clip(plate.astype(np.int16) + np.random.default_rng(0).integers(-1, 2, plate.shape), 0, 255)
    again = rec.segment_many(noisy.astype(np.uint8), ["wall", "floor", "ceiling"])
    assert sam.asked == 3  # only "ceiling" was new
    assert np.array_equal(first["wall"][0].mask, again["wall"][0].mask)
    # a different image: asked again
    rec.segment_many(255 - plate, ["wall"])
    assert sam.asked == 4


def test_prepare_twice_asks_nothing_new(prepared):
    mid, data_dir = prepared
    sam = CountingSegmenter()
    prepare_one(1, mid, drive=FakeDrive(), sam=sam, ai=None, data_dir=data_dir)
    assert sam.asked == 0


def test_colour_brush_keeps_the_object_and_papers_the_wall():
    from engine.prep.mask import colour_brush

    plate = np.full((400, 400, 3), (170, 200, 215), np.uint8)  # a beige wall (BGR)
    cv2.line(plate, (100, 80), (300, 320), (90, 90, 90), 6)  # a thin metal branch
    cv2.line(plate, (300, 80), (100, 320), (90, 90, 90), 6)
    alpha = np.ones((400, 400), np.float32)
    alpha[150:250, 150:250] = 0.4  # the soft band a guided filter leaves round fine objects
    zone = np.zeros((400, 400), bool)
    zone[120:280, 120:280] = True
    out = colour_brush(plate, alpha, zone)
    assert out[140, 200] == 1.0  # wall between the branches: paper
    assert out[200, 200] < 0.1  # where the branches cross: none
    assert out[50, 50] == 1.0 and np.array_equal(out[~zone], alpha[~zone])  # nothing outside the stroke changes


def test_wall_strokes_validate_and_rasterise_apart():
    fix = Fix.from_json(validate({"strokes": [{"mode": "wall", "r": 0.05, "points": [[0.5, 0.5]]}]}))
    assert fix.brush((100, 100)) is None
    assert fix.wall_zone((100, 100))[50, 50] and not fix.wall_zone((100, 100))[0, 0]
    assert "edge_leak" in fix.cleared()


def test_prepare_renders_review_designs(env):
    data_dir = env / "data"
    for kind in ("pattern", "mural"):
        (data_dir / "workspaces" / "1" / "review_designs" / kind).mkdir(parents=True)
        design = np.zeros((300, 200, 3), np.uint8)
        design[::20] = (40, 160, 220)
        cv2.imwrite(str(data_dir / "workspaces" / "1" / "review_designs" / kind / f"{kind}.png"), design)
    mid = add()
    _prepare(mid, data_dir)
    d = data_dir / "mockups" / str(mid)
    for f in ("preview_pattern.jpg", "preview_mural.jpg", "render_pattern.jpg", "render_mural.jpg"):
        assert (d / f).is_file(), f
    with dbmod.session(1) as s:
        review = s.get(Mockup, mid).metrics_json["review"]
    assert [r["kind"] for r in review] == ["pattern", "mural"]


def test_fix_surfaces_in_the_owners_words():
    data = {"surfaces": {"paper_on": " the whole back wall ", "surfaces": 1, "walls": 1}}
    assert validate(data) == {"surfaces": {"paper_on": "the whole back wall", "surfaces": 1, "walls": 1}}
    assert Fix.from_json(validate(data)).kinds() == ["surfaces"] and not Fix.from_json(validate(data)).cleared()
    with pytest.raises(ValueError):
        validate({"surfaces": {"paper_on": "", "surfaces": 1, "walls": 1}})
