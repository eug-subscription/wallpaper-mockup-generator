"""The Costs page's data (api/costs.py): recording paid calls, the one-off estimate from the cache, and the summary."""

import os
import struct
from datetime import UTC, date, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from api import costs
from api import db as dbmod
from api.main import app
from api.models import AICall, AuditLog, Base, Mockup, Product, Setting
from api.settings import get_settings

TOKEN = "test-token"


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'app.db'}")
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("INTERNAL_API_TOKEN", TOKEN)
    monkeypatch.setenv("KIE_API_KEY", "")  # never ask the real kie.ai for its balance
    for f in (get_settings, dbmod.get_engine, dbmod._sessions):
        f.cache_clear()
    Base.metadata.create_all(dbmod.get_engine())
    yield tmp_path
    dbmod.get_engine().dispose()
    for f in (get_settings, dbmod.get_engine, dbmod._sessions):
        f.cache_clear()


def at(*args) -> datetime:
    return datetime(*args, tzinfo=UTC)


def call(when, provider="kie", usd=0.045, purpose="prepare", estimated=False, **kw) -> AICall:
    kind = "image" if provider == "kie" else "segment"
    return AICall(
        at=when, provider=provider, kind=kind, model="m", cost_usd=usd, purpose=purpose, estimated=estimated, **kw
    )


def test_meter_records_each_call(env):
    costs.meter("prepare", mockup_id=7)(
        {"provider": "kie", "kind": "image", "model": "nano-banana-2-1", "credits": 9.0, "usd": 0.045, "ref": "t1"}
    )
    costs.meter("product", product_id=3)(
        {"provider": "fal", "kind": "segment", "model": "sam-3", "credits": None, "usd": 0.005, "ref": None}
    )
    with dbmod.session() as s:
        rows = s.scalars(select(AICall).order_by(AICall.id)).all()
    assert [(r.provider, r.purpose, r.mockup_id, r.product_id, r.cost_usd, r.ref) for r in rows] == [
        ("kie", "prepare", 7, None, 0.045, "t1"),
        ("fal", "product", None, 3, 0.005, None),
    ]
    assert not rows[0].estimated


def test_meter_never_fails_the_job(env):
    Base.metadata.drop_all(dbmod.get_engine(), tables=[AICall.__table__])
    costs.meter("prepare")({"provider": "fal", "kind": "segment", "model": "sam-3", "credits": None, "usd": 0.005})


def png_header(w: int, h: int) -> bytes:
    return b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" + struct.pack(">II", w, h) + b"\x08\x02\x00\x00\x00"


def test_estimate_counts_the_cache_once(env):
    ai, sam = env / "data" / "cache" / "ai", env / "data" / "cache" / "sam3"
    ai.mkdir(parents=True)
    sam.mkdir(parents=True)
    files = {
        ai / "a.json": b"{}",
        ai / "b.png": png_header(5056, 3372),  # 4K: 9 credits
        ai / "c.png": png_header(1600, 2528),  # 2K: 6 credits
        sam / "d.npz": b"x",
        ai / "late.json": b"{}",  # after recording began: recorded already, not estimated
    }
    for path, data in files.items():
        path.write_bytes(data)
        t = at(2026, 12, 11) if path.name == "late.json" else at(2026, 12, 5)
        os.utime(path, (t.timestamp(), t.timestamp()))
    with dbmod.session() as s:
        s.add(call(at(2026, 12, 10, 12)))  # the first recorded call
    with dbmod.session() as s:
        assert costs.estimate_past(s, env / "data") == 4
    with dbmod.session() as s:
        assert costs.estimate_past(s, env / "data") == 0  # once only
        rows = s.scalars(select(AICall).where(AICall.estimated)).all()
        assert sorted((r.provider, r.kind, r.model, r.credits) for r in rows) == [
            ("fal", "segment", "sam-3", None),
            ("kie", "chat", "gemini", 0.2),
            ("kie", "image", "nano-banana-2-1", 6.0),
            ("kie", "image", "nano-banana-2-1", 9.0),
        ]
        assert {r.purpose for r in rows} == {"estimate"}
        assert round(sum(r.cost_usd for r in rows), 4) == round(0.001 + 0.045 + 0.03 + 0.005, 4)
        until = datetime.fromisoformat(s.get(Setting, costs.ESTIMATED_KEY).value_json["until"])
        assert until == at(2026, 12, 10, 12)


def test_bounds():
    today = date(2026, 12, 10)
    assert costs.bounds("month", today, None) == (date(2026, 12, 1), today)
    assert costs.bounds("last_month", today, None) == (date(2026, 11, 1), date(2026, 11, 30))
    assert costs.bounds("30d", today, None) == (date(2026, 11, 11), today)
    assert costs.bounds("all", today, date(2026, 11, 20)) == (date(2026, 11, 20), today)
    assert costs.bounds("all", today, None) == (today, today)


def seed(s):
    s.add(Setting(key=costs.ESTIMATED_KEY, value_json={"until": at(2026, 12, 8).isoformat(), "calls": 2}))
    s.add_all(
        [
            call(at(2026, 12, 2), usd=0.03, purpose="estimate", estimated=True),
            call(at(2026, 12, 3), provider="fal", usd=0.005, purpose="estimate", estimated=True),
            call(at(2026, 12, 8, 9), usd=0.045, mockup_id=1),
            call(at(2026, 12, 8, 9), provider="fal", usd=0.005, mockup_id=1),
            call(at(2026, 12, 9, 10), usd=0.001, purpose="product", product_id=1),
            call(at(2026, 11, 20), usd=1.0),  # last month
        ]
    )
    s.add_all(
        [
            Mockup(drive_file_id="m1", name="m1", prepared_at=at(2026, 12, 8, 9, 5)),  # since recording began
            Mockup(drive_file_id="m2", name="m2", prepared_at=at(2026, 12, 2)),  # before: not in unit costs
            Product(
                sku="A1",
                name="a",
                kind="mural",
                design_file="d",
                design_w=1,
                design_h=1,
                created_at=at(2026, 12, 9, 10),
            ),
            AuditLog(
                user_email="o",
                action="product.saved",
                entity="product",
                entity_id=1,
                data_json={"files": 4},
                at=at(2026, 12, 9, 11),
            ),
        ]
    )


def test_images_saved_leaves_out_the_guides_and_the_design(env):
    # a first Save of 10 images uploads 23 files, with two measuring guides and the design on its own: it counted as 11
    def saved(product_id: int, hour: int, **data) -> AuditLog:
        moment = at(2026, 12, 20, hour)
        return AuditLog(
            user_email="o", action="product.saved", entity="product", entity_id=product_id, data_json=data, at=moment
        )

    def product(guides: dict) -> Product:
        return Product(sku="A", name="a", kind="mural", design_file="d", design_w=1, design_h=1, guides_json=guides)

    in_drive = {"etsy": {"drive_file_id": "a"}, "shopify": {"drive_file_id": "b"}}

    def count(first_hour: int = 0) -> int:
        with dbmod.session() as s:
            return costs.images_saved(s, at(2026, 12, 20, first_hour), at(2026, 12, 21))

    with dbmod.session() as s:
        s.add_all([product(in_drive), product({}), product(in_drive)])
        s.flush()
        s.add_all([saved(1, 9, files=23), saved(1, 10, files=4)])  # from before: 10, then 2 more
        s.add(saved(2, 11, files=6))  # a product older than the guides: 3
    assert count() == 15
    assert count(10) == 5  # its first Save was before the period: the second has no guides to leave out
    with dbmod.session() as s:
        s.add(saved(3, 12, files=23, images=10))
    assert count() == 25


def test_summary_this_month(env):
    with dbmod.session() as s:
        seed(s)
    with dbmod.session() as s:
        out = costs.summary(s, "month", today=date(2026, 12, 10))
    assert (out["first_day"], out["last_day"], out["bucket"]) == ("2026-12-01", "2026-12-10", "day")
    assert out["total_usd"] == 0.086
    assert out["providers"] == {"kie": {"usd": 0.076, "calls": 3}, "fal": {"usd": 0.01, "calls": 2}}
    assert len(out["series"]) == 10
    assert out["series"][7] == {"date": "2026-12-08", "kie": 0.045, "fal": 0.005}
    assert {p["purpose"]: p["usd"] for p in out["purposes"]} == {"prepare": 0.05, "product": 0.001, "estimate": 0.035}
    assert out["activity"] == {"products": 1, "images_saved": 2, "mockups_prepared": 2}
    # measured since 8 Dec only: 1 mockup prepared for $0.05; 1 product for $0.001; 2 images for $0.051
    assert out["units"] == {"per_mockup": 0.05, "per_product": 0.001, "per_image": 0.0255, "since": "2026-12-08"}
    assert out["estimated"] == {"usd": 0.035, "until": "2026-12-08"}
    assert out["balance"] is None


def test_summary_by_model(env):
    def img(when, credits, est=False):
        return AICall(
            at=when,
            provider="kie",
            kind="image",
            model="nano-banana-2-1",
            credits=credits,
            cost_usd=credits * 0.005,
            purpose="estimate" if est else "prepare",
            estimated=est,
        )

    with dbmod.session() as s:
        s.add_all(
            [
                img(at(2026, 12, 9), 9.0),
                img(at(2026, 12, 9), 9.0),
                img(at(2026, 12, 9), 6.0),
                img(at(2026, 12, 2), 9.0, est=True),
            ]
        )
        s.add_all(
            [
                AICall(
                    at=at(2026, 12, 9),
                    provider="kie",
                    kind="chat",
                    model="gemini-3-6-flash",
                    credits=c,
                    cost_usd=c * 0.005,
                    purpose="product",
                )
                for c in (0.2, 0.4)
            ]
        )
    with dbmod.session() as s:
        out = costs.summary(s, "month", today=date(2026, 12, 10))
    rows = [(m["model"], m["size"], m["estimated"], m["calls"], m["usd"], m["each_usd"]) for m in out["models"]]
    assert rows == [
        ("nano-banana-2-1", "4K", False, 2, 0.09, 0.045),
        ("nano-banana-2-1", "4K", True, 1, 0.045, 0.045),
        ("nano-banana-2-1", "2K", False, 1, 0.03, 0.03),
        ("gemini-3-6-flash", None, False, 2, 0.003, None),  # chat varies: no price each
    ]
    assert out["recording_since"] == "2026-12-09"  # no estimate ran: the first recorded call


def test_summary_other_periods(env):
    with dbmod.session() as s:
        seed(s)
        s.add(call(at(2026, 7, 1), usd=2.0))  # long ago: All time goes monthly
    with dbmod.session() as s:
        last = costs.summary(s, "last_month", today=date(2026, 12, 10))
        everything = costs.summary(s, "all", today=date(2026, 12, 10))
    assert last["total_usd"] == 1.0 and last["estimated"] is None
    assert last["units"]["per_mockup"] is None  # nothing prepared then
    assert everything["bucket"] == "month"
    assert [p["date"] for p in everything["series"]] == [f"2026-{m:02d}-01" for m in range(7, 13)]
    assert everything["total_usd"] == 3.086


def test_balance_is_cached(env, monkeypatch):
    monkeypatch.setenv("KIE_API_KEY", "k")
    get_settings.cache_clear()
    asked = []
    monkeypatch.setattr(costs.KieProvider, "balance", lambda self: asked.append(1) or 1000.0)
    monkeypatch.setitem(costs._balance, "at", -costs.BALANCE_TTL)
    assert costs.kie_balance() == {"credits": 1000.0, "usd": 5.0}
    assert costs.kie_balance() == {"credits": 1000.0, "usd": 5.0}
    assert len(asked) == 1


def test_costs_route(env):
    client = TestClient(app, headers={"Authorization": f"Bearer {TOKEN}"})
    r = client.get("/costs", params={"period": "30d"})
    assert r.status_code == 200 and r.json()["period"] == "30d"
    assert client.get("/costs", params={"period": "year"}).status_code == 422
