"""Choosing the 10 (HANDOVER §6): descriptor clean-up, scoring, slot filling, gaps, and the API with a fake model."""

import base64
import json

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from api import choose as api_choose
from api import db as dbmod
from api.main import app
from api.models import Mockup, now
from engine import choose as ch
from engine.exports import CLOSE_UP_CLEAR, close_up_box
from tests.database import OPEN, OWNER
from tests.test_ai_clients import chat_reply, kie
from tests.test_library import TOKEN, add, env  # noqa: F401 - env is a fixture


def room(**kw) -> dict:
    raw = {
        "room_type": "living",
        "style": ["modern"],
        "theme_tags": [],
        "palette_hex": ["#808080"],
        "light": "neutral",
        "shot_type": "medium",
        "candid": False,
        "people": 0,
        "pets": [],
        "summary": "",
    }
    return ch.normalise_room(raw | kw)


DESIGN = ch.normalise_design({"audience": "any", "palette_hex": ["#808080"], "style": ["abstract"]}, "mural")


def rated(scores: dict[int, float], themed=()) -> dict[int, dict]:
    return {i: {"score": s, "themed": i in themed, "reason": f"room {i}"} for i, s in scores.items()}


def test_normalise_room_cleans_what_the_model_sent():
    # real answers from the library: words outside the enums, stray text round colours
    r = ch.normalise_room(
        {
            "room_type": "kids_bedroom",
            "style": ["Mid_Century_Modern", "mid century modern"],
            "palette_hex": [
                "#e5d7c3塑造ing",
                "d6b58b",
                "#F3EFE6swap",
                "facade",
                "#c87b7b','#4A3528'",
                "#082c35乱18858a",
            ],
            "light": "natural daylight",
            "shot_type": "medium_shot",
            "people": None,
            "pets": ["none"],
        }
    )
    assert r["room_type"] == "kids"
    assert r["style"] == ["mid century modern"]
    assert r["palette_hex"] == ["#e5d7c3", "#d6b58b", "#f3efe6", "#c87b7b", "#4a3528"]  # five at most
    assert ch.normalise_room({"palette_hex": ["#082c35乱18858a乱cca358", "decade #ffffff"]})["palette_hex"] == [
        "#082c35",
        "#18858a",
        "#cca358",
        "#ffffff",
    ]
    assert (r["light"], r["shot_type"], r["people"], r["pets"]) == ("neutral", "medium", 0, [])
    for raw, want in (
        ("dining_room", "dining"),
        ("powder_room", "bathroom"),
        ("home_office", "office"),
        ("hallway", "hall"),
        ("living_room", "living"),
        ("nursery", "nursery"),
        ("garage", "other"),
    ):
        assert ch.room_type(raw) == want


def test_palette_and_light():
    assert ch.palette_match(["#336699"], ["#336699", "#ffffff"]) == pytest.approx(1.0)
    assert ch.palette_match(["#ff0000"], ["#00ff00"]) < 0.1
    assert ch.palette_match([], ["#000000"]) == 0.5
    warm = ["#e0a040", "#c87030"]
    assert ch.light_match(warm, "warm") > ch.light_match(warm, "neutral") > ch.light_match(warm, "cool")


def test_slots_in_listing_order_with_specialists():
    rooms = {
        1: room(shot_type="wide", room_type="living"),
        2: room(shot_type="wide", room_type="bedroom"),
        3: room(shot_type="detail"),
        4: room(shot_type="detail", room_type="bedroom"),
        5: room(people=1, room_type="hall"),
        6: room(pets=["cat"], candid=True, room_type="office"),  # the only pet and the only candid room
        7: room(room_type="dining"),
        8: room(room_type="kitchen"),
        9: room(room_type="bathroom"),
        10: room(room_type="dining"),
    }
    scores = {i: 0.7 for i in rooms} | {6: 0.99}  # 6 is the best match, but slot 6 needs it
    picks = ch.choose(DESIGN, rooms, rated(scores, themed={7, 8, 9}), {})
    assert [p["slot"] for p in picks] == list(range(1, 11))
    by = {p["slot"]: p["mockup_id"] for p in picks}
    assert by[1] in (1, 2) and by[2] in (1, 2) and by[1] != by[2]
    assert {by[3], by[4]} == {3, 4}
    assert (by[5], by[6]) == (5, 6)
    assert picks[6]["gap"]  # candid: its only room went to the pet slot
    assert {by[8], by[9], by[10]} <= {7, 8, 9, 10}
    ids = [p["mockup_id"] for p in picks]
    assert len(ids) == len(set(ids))
    assert all(p["reason"].startswith("room") for p in picks)


def test_hero_leaves_the_only_pet_room_for_the_pet_slot():
    rooms = {1: room(shot_type="wide", pets=["dog"], room_type="hall"), 2: room(room_type="kids")}
    picks = ch.choose(DESIGN, rooms, rated({1: 0.65, 2: 0.9}), {})
    assert (picks[0]["mockup_id"], picks[0]["gap"]) == (2, True)  # no other wide room: next best, marked gap
    assert (picks[5]["mockup_id"], picks[5]["gap"]) == (1, False)


def test_person_slot_only_with_a_room_that_suits():
    rooms = {
        1: room(shot_type="wide"),
        2: room(shot_type="wide", room_type="bedroom"),
        3: room(shot_type="detail", room_type="office"),
        4: room(shot_type="detail", room_type="dining"),
        5: room(people=1, room_type="hall"),  # rated below SUITS for this design
        6: room(room_type="kitchen"),
    }
    picks = ch.choose(DESIGN, rooms, rated({1: 0.9, 2: 0.8, 3: 0.7, 4: 0.7, 5: 0.4, 6: 0.5}), {})
    assert (picks[4]["mockup_id"], picks[4]["gap"]) == (6, True)  # the next best room instead


def test_hero_must_suit_the_design():
    rooms = {1: room(shot_type="wide", room_type="hall"), 2: room(room_type="kids")}
    picks = ch.choose(DESIGN, rooms, rated({1: 0.4, 2: 0.8}), {})
    assert (picks[0]["mockup_id"], picks[0]["gap"]) == (2, True)  # the only wide room doesn't suit: the best room


def test_colours_count_in_the_score():
    rooms = {1: room(shot_type="wide", palette_hex=["#ff0000"]), 2: room(shot_type="wide", room_type="bedroom")}
    picks = ch.choose(DESIGN, rooms, rated({1: 0.8, 2: 0.8}), {})
    assert picks[0]["mockup_id"] == 2  # same rating; 2's colours match the design's grey


def test_focal_mural_skips_walls_that_would_cut_it():
    rooms = {1: room(shot_type="wide"), 2: room(shot_type="wide", room_type="bedroom"), 3: room(room_type="hall")}
    scores, areas = rated({1: 0.9, 2: 0.8, 3: 0.95}), {1: 1.7, 2: 1.5, 3: 0.6}  # 3 shows a third of a 1.8:1 mural
    focal = DESIGN | {"aspect": 1.8, "focal": True}
    picks = ch.choose(focal, rooms, scores, {}, areas)
    assert 3 not in [p["mockup_id"] for p in picks]
    assert not any(p["crop"] for p in picks)  # a close-up would cut the subject too
    abstract = ch.choose(DESIGN | {"aspect": 1.8}, rooms, scores, {}, areas)
    assert 3 in [p["mockup_id"] for p in abstract] and any(p["crop"] for p in abstract)


def test_area_aspect_spans_unfolded_walls():
    meta = {"area_in": [0, 0, 100, 96], "extra_planes": [{"area_in": [0, 0, 92, 96], "origin_in": [100, 0]}]}
    assert ch.area_aspect(meta) == pytest.approx(2.0)
    assert ch.mural_share({"aspect": 1.8}, 0.6) == pytest.approx(1 / 3)


def test_room_type_capped_and_varied():
    rooms = {i: room(room_type="bedroom", shot_type="wide") for i in range(1, 8)} | {9: room(room_type="hall")}
    picks = ch.choose(DESIGN, rooms, rated(dict.fromkeys(rooms, 0.9) | {9: 0.1}), {})
    types = [p["room_type"] for p in picks if p["mockup_id"] and not p["crop"]]
    assert types.count("bedroom") == ch.MAX_PER_ROOM_TYPE
    assert picks[1]["gap"]  # slot 2 wants another room type: no wide room of another type


def test_detail_crop_of_a_wide_pick_and_empty_slots():
    rooms = {1: room(shot_type="wide"), 2: room(shot_type="wide", room_type="bedroom"), 3: room(room_type="hall")}
    picks = ch.choose(DESIGN, rooms, rated({1: 0.9, 2: 0.8, 3: 0.7}), {})
    assert picks[2]["crop"] == "detail" and picks[2]["mockup_id"] == picks[0]["mockup_id"] and not picks[2]["gap"]
    assert picks[3]["mockup_id"] == 3 and picks[3]["gap"]  # only one detail slot may be a crop
    assert all(p["mockup_id"] is None and p["gap"] for p in picks[4:])  # three rooms can't fill ten slots


def test_hero_prefers_landscape_and_adult_designs_skip_kids_rooms():
    rooms = {1: room(shot_type="wide"), 2: room(shot_type="wide", room_type="kids"), 3: room(shot_type="wide")}
    scores = rated({1: 0.9, 2: 1.0, 3: 0.8})
    adult = DESIGN | {"audience": "adult"}
    picks = ch.choose(adult, rooms, scores, {1: 0.75, 3: 1.5})
    assert picks[0]["mockup_id"] == 3  # 1 scores higher but is portrait: slot 1 is cropped 4:3 for Etsy
    assert 2 not in [p["mockup_id"] for p in picks]
    assert 2 in [p["mockup_id"] for p in ch.choose(DESIGN, rooms, scores, {})]


def test_parse_ratings_fills_in_and_clamps():
    answer = {"ratings": [{"id": 1, "score": 1.7, "themed": True, "reason": " ok "}, {"id": "x"}]}
    got = ch.parse_ratings(answer, [1, 2])
    assert got[1] == {"score": 1.0, "themed": True, "reason": "ok"}
    assert got[2]["score"] == 0.5


def test_library_gaps():
    g = ch.library_gaps({1: room(shot_type="wide"), 2: room(pets=["dog"], candid=True)})
    assert g["counts"] == {"rooms": 2, "wide": 1, "detail": 0, "person": 0, "pet": 1, "candid": 1, "kids": 0}
    assert g["short"] == [
        "rooms: 2 (a set of 10 needs 10)",
        "wide: 1 (a set needs 2)",
        "detail: 0 (a set needs 2)",
        "person: 0 (a set needs 1)",
        "kids' rooms: 0",
    ]


def test_gap_rows_count_the_products_short_per_need():
    counts = {"rooms": 6, "wide": 1, "detail": 1, "person": 0, "pet": 1, "candid": 2, "kids": 0}
    recent = [
        [{"slot": 2, "empty": False}, {"slot": 5, "empty": False}, {"slot": 9, "empty": True}],
        [{"slot": 1, "empty": False}, {"slot": 2, "empty": False}],
        [],
    ]
    rows = {r["need"]: r for r in api_choose.gap_rows(counts, recent)}
    assert list(rows) == ["rooms", "wide", "detail", "person", "pet", "candid", "themed", "kids"]
    assert rows["rooms"] == {"need": "rooms", "slots": [], "have": 6, "needs": 10, "products_short": 1}
    assert rows["wide"] == {"need": "wide", "slots": [1, 2], "have": 1, "needs": 2, "products_short": 2}
    assert (rows["person"]["slots"], rows["person"]["products_short"]) == ([5], 1)
    assert rows["themed"] == {"need": "themed", "slots": [8, 9, 10], "have": None, "needs": None, "products_short": 1}
    assert rows["kids"]["products_short"] is None


def test_kie_ask_is_text_only_and_cached(tmp_path):
    seen = []

    def handler(req):
        seen.append(json.loads(req.content))
        return chat_reply('{"ratings": []}')

    p = kie(handler, cache_dir=tmp_path)
    assert p.ask("rate", ch.RATE_SCHEMA) == p.ask("rate", ch.RATE_SCHEMA) == {"ratings": []}
    assert len(seen) == 1
    assert seen[0]["messages"][0]["content"] == [{"type": "text", "text": "rate"}]


class FakeAI:
    """Rooms told apart by their plate's grey level (10 × mockup id); ratings in id order."""

    def __init__(self, rooms: dict[int, dict]):
        self.rooms, self.room_calls, self.design_sides, self.prompts = rooms, 0, [], []

    def describe(self, image, prompt, schema):
        if prompt == ch.ROOM_PROMPT:
            self.room_calls += 1
            return self.rooms[round(float(image.mean()) / 10)]
        self.design_sides.append(max(image.shape[:2]))
        return {"subject": "waves", "style": ["abstract"], "theme_tags": [], "audience": "any", "palette_hex": []}

    def ask(self, prompt, schema):
        self.prompts.append(prompt)
        return {"ratings": [{"id": i, "score": 1 - i / 100, "themed": False, "reason": "fits"} for i in self.rooms]}


@pytest.fixture
def client(env, monkeypatch):  # noqa: F811
    return TestClient(app, headers={"Authorization": f"Bearer {TOKEN}", "X-User-Email": OWNER} | OPEN)


def b64(side: int) -> str:
    return base64.b64encode(cv2.imencode(".png", np.full((side // 2, side, 3), 90, np.uint8))[1]).decode()


def test_api_choose_from_the_designs_folder(client, env, monkeypatch):  # noqa: F811
    data_dir = env / "data"
    approved = {"state": "ready", "approved_at": now(), "approved_by": "owner", "width": 400, "height": 300}
    ids = {
        "wide": add(drive_file_id="a", name="For murals/a.png", **approved),
        "person": add(drive_file_id="b", name="For murals/b.png", **approved),
        "unapproved": add(drive_file_id="c", name="For murals/c.png", state="ready"),
        "pattern": add(drive_file_id="d", name="For patterns/d.png", **approved),
        "fix": add(drive_file_id="e", name="For murals/e.png", state="needs_fix"),
    }
    for mid in ids.values():
        d = data_dir / "mockups" / str(mid)
        d.mkdir(parents=True)
        cv2.imwrite(str(d / "preview_plate.jpg"), np.full((60, 80, 3), 10 * mid, np.uint8))
    fake = FakeAI({ids["wide"]: room(shot_type="wide"), ids["person"]: room(people=2, room_type="hall")})
    monkeypatch.setattr(api_choose, "ai_provider", lambda ws, meter=None: fake)

    r = client.post("/choose", json={"kind": "mural", "image": b64(800)})
    assert r.status_code == 200, r.text
    out = r.json()
    assert (out["folder"], out["rooms"], len(out["picks"])) == ("For murals", 2, 10)
    by = {p["slot"]: p["mockup_id"] for p in out["picks"]}
    assert (by[1], by[5]) == (ids["wide"], ids["person"])
    assert fake.room_calls == 2 and fake.design_sides == [800]
    assert str(ids["unapproved"]) + ":" not in fake.prompts[0]
    with dbmod.session(1) as s:
        assert s.get(Mockup, ids["person"]).descriptor_json["room"]["people"] == 2

    client.post("/choose", json={"kind": "mural", "image": b64(800)})
    assert fake.room_calls == 2  # kept: described once

    gaps = client.get("/library/gaps").json()
    assert gaps["For murals"]["counts"]["rooms"] == 2
    assert gaps["For patterns"]["not_described"] == 1
    murals = gaps["For murals"]
    assert (murals["to_review"], murals["not_prepared"], murals["products"]) == (2, 0, 0)  # unapproved + fix
    assert murals["rows"][0] == {"need": "rooms", "slots": [], "have": 2, "needs": 10, "products_short": 0}

    assert client.post("/choose", json={"kind": "mural", "image": b64(1600)}).status_code == 422
    assert client.post("/choose", json={"kind": "mural", "image": "not base64!"}).status_code == 422
    assert client.post("/choose", json={"kind": "border", "image": b64(800)}).status_code == 422


def test_universal_rooms_serve_murals_and_patterns(client, env, monkeypatch):  # noqa: F811
    data_dir = env / "data"
    approved = {"state": "ready", "approved_at": now(), "approved_by": "owner", "width": 400, "height": 300}
    mural = add(drive_file_id="a", name="For murals/a.png", **approved)
    pattern = add(drive_file_id="b", name="For patterns/b.png", **approved)
    both = add(drive_file_id="c", name="Universal/c.png", **approved)
    lower = add(drive_file_id="d", name="universal/sub/d.png", **approved)  # capitals and subfolders don't matter
    add(drive_file_id="e", name="Universal/e.png", state="ready")  # not approved: never picked
    add(drive_file_id="f", name="Universal/f.png", state="new")
    add(drive_file_id="g", name="Universal lamps/g.png", **approved)  # another folder
    add(drive_file_id="h", name="universal.png", **approved)  # a photo at the top level
    for mid in (mural, pattern, both, lower):
        d = data_dir / "mockups" / str(mid)
        d.mkdir(parents=True)
        cv2.imwrite(str(d / "preview_plate.jpg"), np.full((60, 80, 3), 10 * mid, np.uint8))
    fake = FakeAI({i: room() for i in (mural, pattern, both, lower)})
    monkeypatch.setattr(api_choose, "ai_provider", lambda ws, meter=None: fake)

    for kind, own in (("mural", mural), ("pattern", pattern)):
        out = client.post("/choose", json={"kind": kind, "image": b64(800)}).json()
        picked = [p["mockup_id"] for p in out["picks"] if p["mockup_id"]]
        assert out["rooms"] == 3 and sorted(picked) == sorted([own, both, lower])  # each room once

    gaps = client.get("/library/gaps").json()
    assert set(gaps) == {"For murals", "For patterns"}
    for g in gaps.values():
        assert (g["counts"]["rooms"], g["to_review"], g["not_prepared"]) == (3, 1, 1)


def test_close_up_keeps_some_furniture_at_its_lower_edge():
    alpha = np.zeros((300, 400), np.float32)
    alpha[:210] = 1.0  # wall down to the skirting, floor below
    alpha[150:210, 120:280] = 0.0  # a bed against the wall
    x, y, w, h = close_up_box(alpha)
    assert 0 <= x and 0 <= y and x + w <= 400 and y + h <= 300
    assert w / h == pytest.approx(4 / 3, abs=0.05) and w == pytest.approx(200, abs=8)
    box = alpha[y : y + h, x : x + w]
    assert box[: h // 2].mean() >= CLOSE_UP_CLEAR and 0.6 <= box.mean() <= 0.9  # wallpaper on top, room at the bottom
    full = np.ones((300, 400), np.float32)
    assert close_up_box(full)[2] == pytest.approx(200, abs=8)  # a clear wall: half its width, all wallpaper
