"""Workspaces, step 3 (WORKSPACES_PLAN.md): a workspace's spending cap and a pause, and what each stops and leaves as it
was; every workspace's costs and the server's own figures on /admin alone; measuring-guide templates uploaded there; and
the worker kept for short jobs. With the two shops of tests/test_workspaces.py, whose every route is tested there."""

import json
from datetime import UTC, datetime, timedelta
from threading import Lock
from types import SimpleNamespace

import cv2
import numpy as np
import pytest
from redis import Redis
from sqlalchemy import select

from api import alerts, alt_tails, costs, library, limits, queue
from api import db as dbmod
from api.models import AICall, Alert, AuditLog, Mockup, Product, Render, Workspace, now
from api.storage import mockup_dir
from engine.guide import FUNKYS, WALLS
from engine.template import TEMPLATE_VERSION
from tests.database import OWNER
from tests.test_library import CountingSegmenter, FakeDrive, env, prepared  # noqa: F401 - env and prepared: fixtures
from tests.test_workspaces import (
    DESIGN,
    FUNKY,
    MEMBER,
    OTHER,
    QUEUED,
    ROUTES,
    TAGS,
    Copy,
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
from worker.pool import BOTH, SHORT, Pool

SPENT = "This month's AI budget is used up: ask your admin"
PAUSED = "This workspace is paused: resume it on the Workspaces page first"
NEW, APPROVED, FAILED, EXCLUDED = 5, 1, 4, 3  # the other shop's rooms, by number (each_state)
PATCH = np.zeros((40, 60, 3), np.uint8)


def boss(ws: int = OTHER):
    """The platform admin, with this workspace open."""
    return client(OWNER, tab=TAGS[ws], opened=TAGS[ws])


def limit(usd: float | None = None, paused: bool = False, ws: int = OTHER) -> None:
    with dbmod.session(ws) as db:
        own = db.get(Workspace, ws)
        own.spending_cap_usd, own.paused = usd, paused


def spend(usd: float, ws: int = OTHER, at: datetime | None = None) -> None:
    with dbmod.session(ws) as db:
        db.add(AICall(provider="kie", kind="image", model="m", cost_usd=usd, purpose="prepare", at=at or now()))


def each_state(ws: int = OTHER) -> None:
    """One room in each state a preparation can be asked for from; room 1 is approved, with a fix."""
    with dbmod.session(ws) as db:
        rooms = {m.number: m for m in db.scalars(select(Mockup))}
        fresh = rooms[NEW]
        fresh.state = "new"
        fresh.template_dir = fresh.approved_at = fresh.approved_by = fresh.error = None
        rooms[APPROVED].fix_json, rooms[APPROVED].fixed_by = {"ceiling_in": 100}, MEMBER
        rooms[FAILED].state, rooms[FAILED].approved_at = "failed", None
        out = rooms[EXCLUDED]
        out.state, out.excluded_by, out.excluded_at, out.exclude_reason = "excluded", MEMBER, now(), "not our style"


def rooms(ws: int = OTHER) -> dict[int, dict]:
    """Every room as it is, but for when it was last touched and why its last preparation was stopped."""
    with dbmod.session(ws) as db:
        skip = ("updated_at", "stopped", "_sa_instance_state")
        return {m.number: {k: v for k, v in vars(m).items() if k not in skip} for m in db.scalars(select(Mockup))}


def stopped(ws: int = OTHER) -> dict[int, str]:
    with dbmod.session(ws) as db:
        return {n: why for n, why in db.execute(select(Mockup.number, Mockup.stopped)) if why}


def told(ws: int = OTHER) -> list[tuple[str, str]]:
    with dbmod.session(ws) as db:
        rows = db.scalars(select(Alert).where(Alert.kind == "limit").order_by(Alert.id))
        return [(a.title, a.message) for a in rows]


@pytest.fixture
def preparing(monkeypatch) -> list[int]:
    """The preparations that ran, by internal id: each asks its AI one thing that has no saved answer, as a paid one or
    an engine update after a changed prompt would. The call itself never leaves."""
    ran = []

    def prepare_one(ws, mockup_id, *, ai, sam, copy_ai, new_plate=False, **rest):
        ran.append(mockup_id)
        for provider in (ai, sam):
            monkeypatch.setattr(provider, "_call", lambda *a, **kw: pytest.fail("a paid call was made"))
            provider._allow()
        with dbmod.session(ws) as db:
            db.get(Mockup, mockup_id).state = "ready"
        return "ready"

    monkeypatch.setattr(jobs, "prepare_one", prepare_one)
    return ran


# --- the cap ---------------------------------------------------------------------------------------------------------


def test_what_counts_towards_the_cap(two):  # noqa: F811
    """This month's spending, the workspace's own. The other shop has spent $2 (test_workspaces.furnish)."""

    def why() -> str | None:
        return limits.blocked(OTHER)

    assert why() is None  # no cap: no limit
    for cap, reached in ((0, True), (1.99, True), (2, True), (2.01, False), (None, False)):
        limit(cap)
        assert (why() == limits.BUDGET) == reached, cap
    limit(3)
    first = datetime.now(costs.TZ).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    spend(50, at=first - timedelta(seconds=1))  # last month's
    spend(50, ws=FUNKY)
    assert why() is None
    spend(1, at=first)
    assert why() == limits.BUDGET
    with dbmod.session(OTHER) as db:
        assert costs.spent_this_month(db) == costs.summary(db, "month")["total_usd"] == 3
    assert limits.blocked(FUNKY) is None and limits.blocked(OTHER, paid=False) is None


REFUSED = {
    "a new photo": ("POST", f"/mockups/{NEW}/prepare", None),
    "one that failed": ("POST", f"/mockups/{FAILED}/prepare", None),
    "a new blank wall": ("POST", f"/mockups/{APPROVED}/prepare", {"new_plate": True}),
    "several": ("POST", "/mockups/prepare", {"ids": [NEW, FAILED]}),
    "the next ones": ("POST", "/mockups/prepare", {"limit": 5}),
    "the paper elsewhere": (
        *("POST", f"/mockups/{APPROVED}/fix"),
        {"surfaces": {"paper_on": "the left wall", "surfaces": 1, "walls": 1}},
    ),
    "try again": ("POST", "/products/2/retry", None),
}


@pytest.mark.parametrize("what", [*REFUSED, "a new product", "picks for a test"])
def test_at_the_cap_whatever_costs_money_is_refused(two, what):  # noqa: F811
    each_state()
    limit(2)
    before = two.everything_of(OTHER)
    if what in REFUSED:
        method, path, body = REFUSED[what]
        answer = two.member.request(method, path, json=body)
    else:
        name = "POST /products" if what == "a new product" else "POST /choose"
        answer = call(two.member, name, ROUTES[name], None)
    assert (answer.status_code, answer.json()["detail"]) == (409, SPENT)
    assert two.everything_of(OTHER) == before and not QUEUED and not two.providers


def test_at_the_cap_what_is_free_goes_on(two):  # noqa: F811
    each_state()
    limit(2)
    free = [
        ("/mockups/1/fix", {"ceiling_in": 108}),
        ("/mockups/2/prepare", None),  # prepared: it replays its saved answers
        ("/mockups/sync", None),
        ("/renders/2/try", {"mockup_ids": [5]}),
        ("/renders/2/full", None),
        ("/products/1/approve-all", None),
        ("/products/1/save", None),
    ]
    with dbmod.session(OTHER) as db:
        db.scalars(select(Mockup).where(Mockup.number == NEW)).one().state = "ready"  # Swap offers it
        db.scalars(select(Mockup).where(Mockup.number == NEW)).one().approved_at = now()
        slots = dbmod.by_number(db, Product, 1).id
        for r in db.scalars(select(Render).where(Render.product_id == slots)):
            r.alternatives_json = [*r.alternatives_json]
        for m in db.scalars(select(Mockup).where(Mockup.number.in_((1, 4)))):
            m.state, m.approved_at = "ready", now()
    for path, body in free[2:]:
        assert two.member.post(path, json=body).status_code == 200, path
    asked = [j.function.rsplit(".", 1)[-1] for j in QUEUED]
    assert asked == ["sync_drive", "try_room", "render_slot", "save_product"]
    assert not [j for j in QUEUED if j.kwargs.get("paid")]
    QUEUED[:] = [j for j in QUEUED if j.function.endswith("save_product")]
    run_queued()
    p = two.member.get("/products/1").json()
    assert (p["status"], p["error"]) == ("saved", None) and Drive.used  # with its Shopify text (owner, 18 Dec 2026)
    for path, body in free[:2]:
        assert two.member.post(path, json=body).json()["state"] == "preparing", path
    assert [(j.meta["mockup"], j.kwargs["paid"]) for j in QUEUED] == [(1, False), (2, False)]


def test_a_batch_stops_at_the_cap_and_leaves_every_room_as_it_was(two, preparing):  # noqa: F811
    """Done when (the plan): an approved room whose preparation is stopped by the cap is still approved."""
    each_state()
    limit(3)
    before = rooms()
    two.member.post(f"/mockups/{NEW}/prepare")
    assert two.member.post(f"/mockups/{APPROVED}/prepare", json={"new_plate": True}).json()["approved"] is False
    two.member.post("/mockups/prepare", json={"ids": [FAILED, EXCLUDED]})
    assert {m["state"] for n, m in rooms().items() if n != 2} == {"preparing"}
    paid = {j.meta["mockup"]: j.kwargs["paid"] for j in QUEUED}
    assert paid == {NEW: True, APPROVED: True, FAILED: True, EXCLUDED: False}  # the excluded one replays
    spend(1)  # what was running went over
    assert run_queued() == ["prepare"] * 4
    assert rooms() == before
    assert two.member.get(f"/mockups/{APPROVED}").json()["selectable"]
    # the excluded one's was free to begin with: it stopped at the first answer it would have had to pay for
    assert preparing == [two.id(Mockup, EXCLUDED)]
    assert stopped() == dict.fromkeys((NEW, APPROVED, FAILED, EXCLUDED), limits.BUDGET)
    assert two.member.get(f"/mockups/{NEW}").json()["stopped"] == "this month's AI budget was used up"
    said = "4 rooms weren't prepared and stayed as before: ask your admin for more, then prepare them again."
    assert told() == [("This month's AI budget is used up", said)]  # one for the batch
    assert two.member.get("/alerts?limit=0").json()["unread"] == 3 and not told(FUNKY)

    limit(10)  # more budget: the reason goes as each is queued again
    two.member.post(f"/mockups/{NEW}/prepare")
    assert NEW not in stopped() and run_queued() == ["prepare"]
    assert rooms()[NEW]["state"] == "ready"


def test_a_stopped_job_throws_nothing_away(two):  # noqa: F811
    """Redo blank wall forgets the old plate as it starts: not before the cap is checked."""
    record = mockup_dir(two.data_dir, two.id(Mockup, APPROVED)) / "record"
    record.mkdir()
    (record / "plate.png").write_bytes(b"the old plate")
    limit(3)
    two.member.post(f"/mockups/{APPROVED}/prepare", json={"new_plate": True})
    spend(1)
    files = two.everything_of(OTHER)["files"]
    run_queued()
    assert two.everything_of(OTHER)["files"] == files


def test_a_job_from_before_the_limits_runs(two, preparing):  # noqa: F811
    limit(0)
    with dbmod.session(OTHER) as db:
        db.get(Mockup, two.id(Mockup, NEW)).state = "preparing"
    with pytest.MonkeyPatch.context() as m:
        m.setattr(limits, "check", lambda *a: pytest.fail("it has nothing to go back to"))
        assert jobs.prepare(two.id(Mockup, NEW), workspace=OTHER) == "ready"


def test_a_stopped_preparation_leaves_the_rooms_files(prepared, monkeypatch):  # noqa: F811
    """An engine update that needs a new answer once its picture is made: the old files and template stay."""
    mid, data_dir = prepared
    folder = mockup_dir(data_dir, mid)
    files = lambda: {p.name: p.stat().st_mtime_ns for p in folder.iterdir() if p.is_file()}  # noqa: E731
    before, real = files(), library.prepare_mockup
    monkeypatch.setattr(library, "prepare_mockup", lambda *a, ai, **kw: real(*a, ai=None, **kw))

    def describe(*a):
        assert (folder / ".new" / "template.npz").is_file()  # made, and not in yet
        raise limits.Stopped(limits.BUDGET)

    monkeypatch.setattr(library, "_describe_room", describe)
    with pytest.raises(limits.Stopped):
        library.prepare_one(1, mid, drive=FakeDrive(), sam=CountingSegmenter(), ai=object(), data_dir=data_dir)
    assert files() == before and not (folder / ".new").exists()
    with dbmod.session(1) as db:
        assert db.get(Mockup, mid).state == "preparing"  # the job puts the rest back


def test_a_room_is_described_from_its_new_picture_into_its_record(tmp_path):
    seen = []

    class AI:
        def describe(self, image, prompt, schema):
            seen.append(round(float(image.mean())))
            return {"room_type": "bedroom", "summary": "a bedroom"}

    room, new = tmp_path / "7", tmp_path / "7" / ".new"
    new.mkdir(parents=True)
    cv2.imwrite(str(room / "preview_plate.jpg"), np.full((300, 400, 3), 40, np.uint8))
    cv2.imwrite(str(new / "preview_plate.jpg"), np.full((300, 400, 3), 200, np.uint8))
    for _ in range(2):  # the second time from the record
        descriptor = {}
        library._describe_room(descriptor, AI(), None, new, room / "record", None)
        assert descriptor["room"]["room_type"] == "bedroom"
    assert seen == [200] and list((room / "record").glob("*.json")) and not (new / "record").exists()


def test_the_gate_comes_before_a_paid_call_and_after_the_saved_answers(tmp_path):
    from engine.ai import make_provider
    from engine.prep.segment import FalSam3

    def no():
        raise limits.Stopped(limits.BUDGET)

    http = SimpleNamespace(request=lambda *a, **kw: pytest.fail("called"), post=lambda *a, **kw: pytest.fail("called"))
    options = {"kie_api_key": "k", "vision_model": "a,b", "image_model": "i", "cache_dir": tmp_path}
    ai, sam = make_provider("kie", **options, allow=no), FalSam3("k", cache_dir=tmp_path, client=http, allow=no)
    ai._http = http
    asks = [
        lambda: ai.describe(PATCH, "what is it?", {}),
        lambda: ai.ask("which?", {}),
        lambda: ai.edit_image(PATCH, "clean it"),
        lambda: sam.segment_many(PATCH, ["wall", "floor"]),
    ]
    for ask in asks:
        with pytest.raises(limits.Stopped):  # past everything that catches a model's failure
            ask()
    saved = []
    ai._cache_get = lambda key, suffix: saved.append(key) or b'{"it": 1}'
    assert ai.ask("which?", {}) == {"it": 1} and saved


def test_a_pick_stopped_at_the_cap_can_be_tried_again(two):  # noqa: F811
    limit(3)
    assert two.member.post("/products/2/retry").json()["status"] == "selecting"
    spend(1)
    assert run_queued() == ["select_product"] and not two.providers
    p = two.member.get("/products/2").json()
    assert (p["status"], p["error"]) == (
        "failed",
        "The rooms weren't picked: this month's AI budget was used up. Try again later.",
    )
    assert told() == [
        ("The rooms for secret-2 weren't picked: this month's AI budget was used up", "Open it to try again.")
    ]
    limit(None)
    assert two.member.post("/products/2/retry").json()["status"] == "selecting"


# --- the Drive check at the cap --------------------------------------------------------------------------------------


def on_drive(*new: str) -> None:
    """The other shop's five rooms as Drive has them, and new photos."""
    mine = [photo(f"secret-file-{n}", f"For murals/secret-{n}.png") for n in range(1, 6)]
    Reader.files["secret-library"] = [
        *({**f, "md5Checksum": ""} for f in mine),
        *(photo(name, f"For murals/{name}.png") for name in new),
    ]


def test_new_photos_wait_quietly_at_the_cap(two):  # noqa: F811
    two.member.put("/settings", json={"auto_prepare": True})
    limit(2)
    on_drive("a", "b", "c")
    counts = jobs.sync_drive(workspace=OTHER)
    assert (counts["new"], counts["queued"], counts["over_budget"]) == (3, 0, 3)
    assert not [j for j in QUEUED if j.function.endswith("prepare")]
    assert two.member.get("/mockups").json()["counts"]["new"] == 3
    jobs.sync_drive(workspace=OTHER)  # every 15 minutes
    on_drive("a", "b", "c", "d")
    jobs.sync_drive(workspace=OTHER)
    said = "4 photos are waiting in Not prepared, prepared by themselves once there's budget again: next month, or "
    said += "when your admin allows more."
    assert told() == [("New photos aren't being prepared: this month's AI budget is used up", said)]  # one for them all
    limit(5)
    assert jobs.sync_drive(workspace=OTHER)["queued"] == 4  # by itself, once there's budget again


def test_a_notice_thats_been_read_stays_where_it_was(two):  # noqa: F811
    """It went back above newer errors at every Drive check, for the rest of the month."""
    two.member.put("/settings", json={"auto_prepare": True})
    limit(2)
    on_drive("a", "b")
    jobs.sync_drive(workspace=OTHER)
    two.member.post("/alerts/seen", json={"ids": [a["id"] for a in two.member.get("/alerts").json()["alerts"]]})

    def ago(minutes: int) -> datetime:
        return now() - timedelta(minutes=minutes)

    with dbmod.session(OTHER) as db:
        notice = db.scalars(select(Alert).where(Alert.kind == "limit")).one()
        notice.last_at, notice.seen_at = ago(50), ago(45)
        alerts.record(db, OTHER, "stuck", "new", "A newer error", at=ago(10))

    def listed() -> list[tuple]:
        of_both = (
            two.member.get("/alerts").json()["alerts"],
            boss().get(f"/admin/errors?of={TAGS[OTHER]}").json()["errors"],
        )
        mine, admins = ([(a["title"], a["last_at"], a["seen"]) for a in some] for some in of_both)
        assert mine == admins
        return [a for a in mine if not a[0].startswith("secret")]

    before = listed()
    assert [title[:10] for title, *_ in before] == ["A newer er", "New photos"]
    for _ in range(3):  # over an hour of them: it's still one notice, and still read
        jobs.sync_drive(workspace=OTHER)
        after = listed()
        assert [a[0] for a in after] == [a[0] for a in before] and after[1][2] and len(told()) == 1
        with dbmod.session(OTHER) as db:
            notice = db.scalars(select(Alert).where(Alert.kind == "limit")).one()
            assert now() - notice.last_at.replace(tzinfo=notice.last_at.tzinfo or UTC) < timedelta(minutes=1)
            notice.last_at = ago(40)
    assert after == listed()


def older(*numbers: int) -> None:
    """These rooms were prepared by an engine before this one."""
    with dbmod.session(OTHER) as db:
        for m in db.scalars(select(Mockup)):
            m.template_version = TEMPLATE_VERSION - (m.number in numbers)


def test_an_engine_update_goes_on_at_the_cap_until_it_would_cost(two, preparing, monkeypatch):  # noqa: F811
    each_state()
    older(APPROVED, EXCLUDED)
    on_drive()
    limit(2)
    before = rooms()
    assert jobs.sync_drive(workspace=OTHER)["queued"] == 2
    during = rooms()
    assert during[APPROVED]["approved_by"] == before[APPROVED]["approved_by"]  # an update leaves the owner's word
    assert during[EXCLUDED]["exclude_reason"] == "not our style"
    updates = [j for j in QUEUED if j.function.endswith("prepare")]
    assert [j.kwargs["paid"] for j in updates] == [False, False]
    run_queued()
    assert rooms() == before and len(preparing) == 2  # each stopped at the call it would have paid for
    assert set(stopped()) == {APPROVED, EXCLUDED} and len(told()) == 1

    assert jobs.sync_drive(workspace=OTHER)["queued"] == 0  # left alone while there's no budget
    assert rooms() == before and len(told()) == 1
    limit(5)
    assert jobs.sync_drive(workspace=OTHER)["queued"] == 2 and not stopped()
    run_queued()
    assert rooms()[APPROVED]["state"] == "ready"

    # one that needs nothing new goes through with the cap reached
    older(APPROVED)
    limit(2)
    monkeypatch.setattr(jobs, "prepare_one", lambda ws, mockup_id, **rest: "ready")
    assert jobs.sync_drive(workspace=OTHER)["queued"] == 1
    assert run_queued()[0] == "prepare" and not stopped()


# --- a pause ---------------------------------------------------------------------------------------------------------


def pause(on: bool = True, ws: int = OTHER) -> None:
    done = client(OWNER).put(f"/admin/workspaces/{TAGS[ws]}/pause", json={"paused": on})
    assert done.json()["workspaces"][ws - 1]["paused"] is on


def test_a_pause_keeps_the_members_out_and_the_work_still(two, preparing):  # noqa: F811
    each_state()
    older(2)
    on_drive()
    before = rooms()
    jobs.sync_drive(workspace=OTHER)  # an engine update, as well as what the member asks for
    two.member.post(f"/mockups/{NEW}/prepare")
    two.member.post(f"/mockups/{APPROVED}/prepare")
    two.member.post("/products/2/retry")
    QUEUED.append(SimpleNamespace(function="worker.jobs.sync_drive", args=(), workspace=OTHER, meta=None, kwargs={}))
    pause()
    refused = two.member.get("/mockups")
    assert (refused.status_code, refused.headers["x-refused"]) == (403, "paused")
    assert client(OWNER, opened=TAGS[OTHER]).get("/mockups").status_code == 200  # a platform admin can still look

    Reader.listed.clear()
    done = run_queued()
    assert done.count("prepare") == 3 and {"select_product", "sync_drive"} <= set(done)
    assert not preparing and not Reader.listed and not two.providers
    assert rooms() == before
    assert set(stopped()) == {2, NEW, APPROVED}
    failed = boss().get("/products/2").json()
    assert failed["error"] == "The rooms weren't picked: the workspace was paused. Try again later."
    assert ("The workspace was paused", "3 rooms weren't prepared and stayed as before: prepare them again.") in told()
    assert jobs.sync_all() == [FUNKY]

    pause(False)
    assert two.member.get("/mockups").status_code == 200 and jobs.sync_all() == [FUNKY, OTHER]
    with dbmod.session(OTHER) as db:
        by = [(a.action, a.user_email) for a in db.scalars(select(AuditLog)) if a.entity == "workspace"]
    assert by == [("workspace.pause", OWNER), ("workspace.resume", OWNER)]


def test_a_platform_admin_starts_nothing_in_a_paused_workspace(two):  # noqa: F811
    each_state()
    limit(paused=True)
    before = two.everything_of(OTHER)
    asked = [*REFUSED.values(), ("POST", "/mockups/sync", None), ("POST", "/mockups/1/fix", {"ceiling_in": 108})]
    asked.append(("POST", "/products/1/save", None))
    for method, path, body in asked:
        answer = boss().request(method, path, json=body)
        assert (answer.status_code, answer.json()["detail"]) == (409, PAUSED), path
    for name in ("POST /products", "POST /choose"):
        assert call(boss(), name, ROUTES[name], None).json()["detail"] == PAUSED
    assert two.everything_of(OTHER) == before and not QUEUED


def test_a_save_queued_before_a_pause_reaches_nothing(two):  # noqa: F811
    two.member.post("/products/1/approve-all")
    two.member.post("/products/1/save")
    limit(paused=True)
    assert run_queued() == ["save_product"] and not Drive.used
    p = boss().get("/products/1").json()
    assert (p["status"], p["error"]) == ("review", "Not saved: the workspace was paused. Press Save again.")
    limit()
    two.member.post("/products/1/save")
    run_queued()
    assert two.member.get("/products/1").json()["status"] == "saved"


@pytest.mark.parametrize("name", ["thumbnails", "write_text", "describe_squares", "describe_rooms"])
def test_background_work_waits_out_a_pause(two, name):  # noqa: F811
    limit(paused=True)
    before = two.everything_of(OTHER)
    args = (two.id(Product, 1),) if name in ("write_text", "describe_squares") else ()
    assert not getattr(jobs, name)(*args, workspace=OTHER)
    assert two.everything_of(OTHER) == before and not two.providers and not QUEUED


def test_alt_texts_no_one_waits_for_are_left_at_the_cap(two):  # noqa: F811
    limit(2)
    assert jobs.describe_rooms(workspace=OTHER) == 0 and not two.providers
    limit()
    assert jobs.describe_rooms(workspace=OTHER) == 3


@pytest.mark.parametrize("how", [limits.BUDGET, limits.PAUSED])
def test_alt_texts_stop_between_rooms(two, monkeypatch, how):  # noqa: F811
    """With the cap reached or a pause set while the job runs, the rooms left wait for the next start: no failure."""
    limit(3)
    answered, lock = [], Lock()

    class Paid(Copy):
        def __init__(self, allow):
            self.allow = allow

        def describe(self, *a, **kw):
            self.allow()  # as engine/ai/kie.py asks before each paid call
            with lock:
                answered.append(1)
                if len(answered) == 2:  # the first room's two squares
                    spend(1) if how == limits.BUDGET else limit(3, paused=True)
            return super().describe(*a, **kw)

    def described() -> set[int]:
        with dbmod.session(OTHER) as db:
            return {m.number for m in db.scalars(select(Mockup)) if "shopify_crops" in (m.descriptor_json or {})}

    monkeypatch.setattr(jobs, "copy_provider", lambda ws, meter, allow=None: Paid(allow))
    monkeypatch.setattr(alt_tails, "AT_ONCE", 2)  # a room at a time
    before = described()
    assert jobs.describe_rooms(workspace=OTHER) == 1
    assert len(answered) == 2 and len(described() - before) == 1
    limit()
    assert jobs.describe_rooms(workspace=OTHER) == 2 and len(answered) == 6


def test_a_render_asked_for_before_a_pause_is_still_made(two):  # noqa: F811
    limit(paused=True)
    assert jobs.render_slot(two.id(Render, 1), 1, False, workspace=OTHER) == "done"


# --- the platform admin's page ---------------------------------------------------------------------------------------


def test_the_cap_is_set_on_admin(two):  # noqa: F811
    def put(usd) -> SimpleNamespace:
        r = client(OWNER).put(f"/admin/workspaces/{TAGS[OTHER]}/cap", json={"usd": usd})
        return SimpleNamespace(status=r.status_code, ws=r.json()["workspaces"] if r.status_code == 200 else None)

    assert [w["cap_usd"] for w in put(12.5).ws] == [None, 12.5]  # each its own
    assert [w["spent_usd"] for w in put(12.5).ws] == [1, 2]
    assert put(None).ws[1]["cap_usd"] is None and put(0).ws[1]["cap_usd"] == 0
    assert [put(x).status for x in (-1, "ten", 1e9)] == [422] * 3
    assert client(OWNER).put("/admin/workspaces/nope/cap", json={"usd": 1}).status_code == 404
    with dbmod.session(OTHER) as db:
        said = [a.data_json for a in db.scalars(select(AuditLog)) if a.action == "workspace.cap"]
    assert said[0] == {"usd": 12.5, "was": None}


def test_the_costs_of_all_side_by_side(two, monkeypatch):  # noqa: F811
    monkeypatch.setattr(costs, "kie_balance", lambda: {"credits": 1000.0, "usd": 5.0})
    with dbmod.session(OTHER) as db:
        db.add(AICall(provider="fal", kind="segment", model="sam-3", cost_usd=0.5, purpose="product"))
        long_ago = datetime(2026, 7, 1, 12, tzinfo=UTC)
        db.add(AICall(provider="kie", kind="chat", model="m", cost_usd=4, purpose="other", at=long_ago))
    client(OWNER).post("/admin/workspaces", json={"name": "Third Shop"})
    said = client(OWNER).get("/admin/costs", params={"period": "all"}).json()
    assert [(w["name"], w["total_usd"], w["calls"]) for w in said["workspaces"]] == [
        ("Funky Designs", 1, 1),
        ("Secret Shop", 6.5, 3),
        ("Third Shop", 0, 0),
    ]
    assert said["workspaces"][1]["providers"] == {"kie": 6, "fal": 0.5}
    assert said["workspaces"][1]["purposes"] == {"prepare": 2, "product": 0.5, "other": 4, "estimate": 0}
    assert (said["total"]["total_usd"], said["total"]["calls"]) == (7.5, 4)
    assert said["first_day"] == "2026-07-01" and said["balance"] == {"credits": 1000.0, "usd": 5.0}
    month = client(OWNER).get("/admin/costs").json()
    assert month["total"]["total_usd"] == 3.5  # the same sums as each one's own Costs page
    assert [w["total_usd"] for w in month["workspaces"][:2]] == [
        c.get("/costs", params={"period": "month"}).json()["total_usd"] for c in (two.admin, two.member)
    ]


def test_the_servers_figures_are_on_admin_alone(two, monkeypatch):  # noqa: F811
    monkeypatch.setattr(costs, "kie_balance", lambda: pytest.fail("a workspace never asks for the balance"))
    server = client(OWNER).get("/admin/server").json()
    assert set(server) == {"version", "ai", "disk", "cache"} and "mockups" in server["disk"]["folders"]
    for who in (two.member, two.admin):  # nor a platform admin looking at a workspace
        for path in ("/about", "/costs", "/me", "/setup", "/settings", "/alerts"):
            said = json.dumps(who.get(path).json()).lower()
            for word in ('"balance"', '"disk"', '"commit"', '"free"', '"vision"', '"cache"'):
                assert word not in said, (path, word)


# --- measuring-guide templates ---------------------------------------------------------------------------------------


def png(image: np.ndarray) -> bytes:
    return cv2.imencode(".png", image, [cv2.IMWRITE_PNG_COMPRESSION, 1])[1].tobytes()


def template(size: int = 2500, walls=WALLS) -> np.ndarray:
    img = np.full((size, size, 4), 255, np.uint8)
    for x0, y0, x1, y1 in walls:
        img[y0:y1, x0:x1, 3] = 0
    return img


def test_a_guide_template_is_uploaded_and_taken_out(two):  # noqa: F811
    at = f"/admin/workspaces/{TAGS[OTHER]}/guides"
    listed = client(OWNER).put(f"{at}/shopify", content=png(template())).json()["workspaces"]
    assert [w["guides"] for w in listed] == [{"etsy": True, "shopify": True}] * 2
    assert two.member.get("/products/1").json()["guides"] == {"etsy": False, "shopify": False}  # neither in Drive yet
    shown = lambda: two.member.get("/products/1/guide/shopify", params={"w": TAGS[OTHER]})  # noqa: E731
    first = shown()
    assert first.status_code == 200
    version = two.member.get("/products/1").json()["guides_at"]

    other = template()
    other[:400] = (0, 0, 255, 255)
    client(OWNER).put(f"{at}/shopify", content=png(other))
    assert shown().content != first.content  # drawn again on the new one, at a new address
    assert two.member.get("/products/1").json()["guides_at"] > version

    assert client(OWNER).delete(f"{at}/shopify").json()["workspaces"][1]["guides"] == {"etsy": True, "shopify": False}
    assert client(OWNER).delete(f"{at}/shopify").status_code == 404 and shown().status_code == 404
    assert (two.data_dir / "workspaces" / "1" / "guides" / "shopify.png").is_file()  # Funky's stays
    with dbmod.session(OTHER) as db:
        done = [(a.action, a.data_json) for a in db.scalars(select(AuditLog)) if a.action.startswith("guide.")]
    assert done == [*[("guide.set", {"platform": "shopify"})] * 2, ("guide.remove", {"platform": "shopify"})]


def test_a_guide_in_drive_is_still_shown_without_its_template(two):  # noqa: F811
    """Its card stayed on the product's page with a broken image."""
    guide = lambda: two.member.get("/products/1/guide/etsy", params={"w": TAGS[OTHER]})  # noqa: E731
    guides = lambda: two.member.get("/products/1").json()["guides"]  # noqa: E731
    two.member.post("/products/1/approve-all")
    two.member.post("/products/1/save")
    run_queued()
    assert guides() == {"etsy": True}
    client(OWNER).delete(f"/admin/workspaces/{TAGS[OTHER]}/guides/etsy")
    assert guides() == {"etsy": True}
    shown = guide()  # never asked for before, so it's made from the file that went to Drive
    assert shown.status_code == 200 and guide().content == shown.content
    (sent,) = (two.data_dir / "exports" / str(two.id(Product, 1)) / "Etsy").glob("11-*")
    image = lambda data: cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)  # noqa: E731
    small = [cv2.resize(image(d), (200, 200), interpolation=cv2.INTER_AREA) for d in (shown.content, sent.read_bytes())]
    off = np.abs(small[0].astype(float) - small[1]).mean()
    assert off < 1, off
    assert image(shown.content).shape[:2] == (1200, 1200)


def test_a_guide_that_never_reached_drive_goes_with_its_template(two):  # noqa: F811
    """Exported by a Save that then failed: its card said "Added when you save", and no Save would have."""
    with dbmod.session(OTHER) as db:
        record = {"name": "11-how-to-measure.webp", "drive_file_id": None}
        db.get(Product, two.id(Product, 1)).guides_json = {"etsy": record}
    assert two.member.get("/products/1").json()["guides"] == {"etsy": False}
    client(OWNER).delete(f"/admin/workspaces/{TAGS[OTHER]}/guides/etsy")
    assert two.member.get("/products/1").json()["guides"] is None
    assert two.member.get("/products/1/guide/etsy", params={"w": TAGS[OTHER]}).status_code == 404


HOLE = (*WALLS, (0, 0, 40, 40))
WRONG = {
    "not an image": (b"hello", "can't be read"),
    "nothing": (b"", "can't be read"),
    "a design": (DESIGN, "2500 × 2500 px: this one is"),
    "no transparency": (png(np.full((2500, 2500, 3), 255, np.uint8)), "no transparency"),
    "a wall missing": (png(template(walls=WALLS[:3])), "wall 4 of 4"),
    "a hole elsewhere": (png(template(walls=HOLE)), "outside its walls"),
}


@pytest.mark.parametrize("what", WRONG)
def test_a_file_that_is_no_template_is_refused(two, what):  # noqa: F811
    data, said = WRONG[what]
    before = two.everything_of(OTHER)
    answer = client(OWNER).put(f"/admin/workspaces/{TAGS[OTHER]}/guides/etsy", content=data)
    assert answer.status_code == 409 and said in answer.json()["detail"]
    assert two.everything_of(OTHER) == before


def test_the_templates_the_app_has_pass():
    from engine import guide

    for path in FUNKYS.values():
        guide.check(path.read_bytes())


# --- the slot for short jobs -----------------------------------------------------------------------------------------


def names_of(pool: Pool, count: int) -> list[list[str]]:
    """Start this many workers, as the pool does, without running them; the queues each takes."""
    out = []
    for i in range(count):
        name = f"w{len(pool.worker_dict)}-{i}"
        process = pool.get_worker_process(name, burst=False)
        pool.worker_dict[name] = SimpleNamespace(name=name, pid=0, process=process)
        out.append(process._args[1])
    return out


def test_one_worker_takes_only_short_jobs():
    assert names_of(Pool(Redis(), 1), 1) == [BOTH]  # on its own, it takes both
    assert names_of(Pool(Redis(), 2), 2) == [SHORT, BOTH]
    pool = Pool(Redis(), 3)
    assert names_of(pool, 3) == [SHORT, BOTH, BOTH]
    pool.worker_dict.pop(pool.short)  # killed: the one started in its place takes its queues
    assert names_of(pool, 1) == [SHORT]
    pool.worker_dict.pop(next(n for n in pool.worker_dict if n != pool.short))
    assert names_of(pool, 1) == [BOTH]
    assert SHORT == ["default"] and set(BOTH) == {"default", "prepare"}


def test_thumbnails_are_made_a_few_at_a_time(two, monkeypatch):  # noqa: F811
    monkeypatch.setattr(jobs, "THUMBNAILS_AT_ONCE", 2)
    folders = [mockup_dir(two.data_dir, two.id(Mockup, n)) for n in range(1, 6)]
    for f in folders:
        (f / "thumb.jpg").unlink()
    real = jobs.make_thumbnail

    def make_thumbnail(ws, mid, **kw):
        if mid == two.id(Mockup, 2):
            raise ValueError("unreadable")  # it's skipped, and never stops the rest
        return real(ws, mid, **kw)

    monkeypatch.setattr(jobs, "make_thumbnail", make_thumbnail)
    live = []
    monkeypatch.setattr(queue, "job_status", lambda job_id: "started" if job_id in live else None)
    assert queue.enqueue_thumbnails(OTHER)
    batches = []
    while QUEUED:
        j = QUEUED.pop(0)
        live[:] = [f"thumbnails-{OTHER}-{j.kwargs['turn']}"]  # it still runs as it queues the next
        assert not queue.enqueue_thumbnails(OTHER)  # a Drive check meanwhile adds no second run
        batches.append((j.kwargs["turn"], jobs.thumbnails(*j.args, workspace=j.workspace, **j.kwargs)))
    assert batches == [(0, 1), (1, 2), (0, 1)]
    assert [(f / "thumb_original.jpg").is_file() for f in folders] == [True, False, True, True, True]


def test_the_sync_says_how_many_wait_for_budget(two):  # noqa: F811
    limit(2)
    on_drive("a")
    assert jobs.sync_drive(workspace=OTHER)["over_budget"] == 0  # nothing would have been prepared by itself
    assert not told()
    # a room whose photo was changed in Drive is prepared again, by itself or not
    Reader.files["secret-library"][0]["md5Checksum"] = "another photo"
    assert jobs.sync_drive(workspace=OTHER)["over_budget"] == 1
    assert told()[0][1].startswith("1 photo is waiting in Not prepared, yours to prepare once there's budget")
