"""Pharmacy stock: access rules, receiving, FEFO dispensing, write-offs, alerts, audit."""

from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import func, select

from app.core.db import SessionLocal
from app.models import AuditEvent, Medicine, NewsItem, Product, StockBatch
from app.models.enums import NewsStatus, Role
from app.services import stock as svc
from tests.conftest import login, make_user

API = "/api/v1"


@pytest.fixture
def setup(catalogue, client):
    make_user("owner@x.org", Role.professional)
    make_user("staff@x.org", Role.public)
    make_user("other@x.org", Role.professional)
    owner = login(client, "owner@x.org")
    r = client.post(f"{API}/pharmacies", json={"name": "Central Pharmacy"}, headers=owner)
    assert r.status_code == 201, r.text
    ph = r.json()["id"]
    r = client.post(f"{API}/pharmacies/{ph}/members", json={"email": "staff@x.org"}, headers=owner)
    assert r.status_code == 201, r.text
    with SessionLocal() as db:
        product = db.scalar(
            select(Product)
            .join(Medicine, Medicine.id == Product.medicine_id)
            .where(Medicine.generic_name == "metformin")
            .order_by(Product.strength)
        )
    return {
        "ph": ph,
        "owner": owner,
        "staff": login(client, "staff@x.org"),
        "other": login(client, "other@x.org"),
        "product": str(product.id),
        "medicine_id": product.medicine_id,
    }


def _days(n: int) -> str:
    return (svc.today() + timedelta(days=n)).isoformat()


def _receive(client, s, batch, days, qty, who="staff"):
    return client.post(
        f"{API}/pharmacies/{s['ph']}/receive",
        json={
            "product_id": s["product"],
            "batch_no": batch,
            "expiry_date": _days(days),
            "quantity": qty,
        },
        headers=s[who],
    )


def test_public_users_cannot_open_a_pharmacy(client):
    make_user("pub@x.org", Role.public)
    r = client.post(f"{API}/pharmacies", json={"name": "Mine"}, headers=login(client, "pub@x.org"))
    assert r.status_code == 403


def test_only_members_see_a_pharmacy(client, setup):
    s = setup
    assert client.get(f"{API}/pharmacies/{s['ph']}/stock", headers=s["other"]).status_code == 404
    assert client.get(f"{API}/pharmacies", headers=s["other"]).json()["items"] == []
    mine = client.get(f"{API}/pharmacies", headers=s["staff"]).json()["items"]
    assert [p["my_role"] for p in mine] == ["staff"]
    assert client.get(f"{API}/pharmacies/{s['ph']}/stock").status_code == 401


def test_staff_cannot_manage_members_or_thresholds(client, setup):
    s = setup
    r = client.post(
        f"{API}/pharmacies/{s['ph']}/members", json={"email": "other@x.org"}, headers=s["staff"]
    )
    assert r.status_code == 403
    r = client.put(
        f"{API}/pharmacies/{s['ph']}/thresholds/{s['product']}",
        json={"min_quantity": 5},
        headers=s["staff"],
    )
    assert r.status_code == 403


def test_last_owner_cannot_be_removed(client, setup):
    s = setup
    me = client.get(f"{API}/pharmacies/{s['ph']}", headers=s["owner"]).json()
    owner_id = next(m["user_id"] for m in me["members"] if m["role"] == "owner")
    r = client.delete(f"{API}/pharmacies/{s['ph']}/members/{owner_id}", headers=s["owner"])
    assert r.status_code == 409


def test_dispense_takes_the_earliest_expiry_first(client, setup):
    s = setup
    assert _receive(client, s, "LATE", 400, 50).status_code == 201
    assert _receive(client, s, "EARLY", 100, 30).status_code == 201
    assert _receive(client, s, "MID", 200, 20).status_code == 201

    r = client.post(
        f"{API}/pharmacies/{s['ph']}/dispense",
        json={"product_id": s["product"], "quantity": 40},
        headers=s["staff"],
    )
    assert r.status_code == 200, r.text
    taken = [(b["batch_no"], b["quantity"]) for b in r.json()["from_batches"]]
    assert taken == [("EARLY", 30), ("MID", 10)]

    stock = client.get(f"{API}/pharmacies/{s['ph']}/stock", headers=s["staff"]).json()
    row = stock["items"][0]
    assert row["on_hand"] == 60
    assert [(b["batch_no"], b["quantity"]) for b in row["batches"]] == [("MID", 10), ("LATE", 50)]
    assert row["next_expiry"] == _days(200)


def test_cannot_oversell_or_use_expired_stock(client, setup):
    s = setup
    _receive(client, s, "B1", 30, 5)
    with SessionLocal() as db:  # a batch that expired yesterday, received earlier
        db.add(
            StockBatch(
                pharmacy_id=s["ph"],
                product_id=s["product"],
                batch_no="OLD",
                expiry_date=svc.today() - timedelta(days=1),
                quantity=100,
            )
        )
        db.commit()
    r = client.post(
        f"{API}/pharmacies/{s['ph']}/dispense",
        json={"product_id": s["product"], "quantity": 6},
        headers=s["staff"],
    )
    assert r.status_code == 409
    assert r.json()["detail"]["available"] == 5
    with SessionLocal() as db:
        assert db.scalar(select(func.sum(StockBatch.quantity))) == 105  # nothing changed


def test_receiving_rules(client, setup):
    s = setup
    assert _receive(client, s, "X", -1, 10).status_code == 422  # already expired
    assert _receive(client, s, "X", 90, 10).status_code == 201
    assert _receive(client, s, "X", 90, 5).status_code == 201  # same batch tops up
    r = _receive(client, s, "X", 120, 5)  # same batch number, different expiry
    assert r.status_code == 409
    with SessionLocal() as db:
        b = db.scalar(select(StockBatch).where(StockBatch.batch_no == "X"))
        assert b.quantity == 15


def test_quantity_always_matches_movements_and_every_change_is_audited(client, setup):
    s = setup
    _receive(client, s, "A", 60, 20)
    batch = client.get(f"{API}/pharmacies/{s['ph']}/stock", headers=s["staff"]).json()
    bid = batch["items"][0]["batches"][0]["id"]
    client.post(
        f"{API}/pharmacies/{s['ph']}/dispense",
        json={"product_id": s["product"], "quantity": 4},
        headers=s["staff"],
    )
    r = client.post(
        f"{API}/pharmacies/{s['ph']}/batches/{bid}/adjust",
        json={"qty_delta": -1, "reason": "adjust"},
        headers=s["staff"],
    )
    assert r.status_code == 200 and r.json()["quantity"] == 15
    r = client.post(
        f"{API}/pharmacies/{s['ph']}/batches/{bid}/adjust",
        json={"qty_delta": -99, "reason": "adjust"},
        headers=s["staff"],
    )
    assert r.status_code == 409
    r = client.post(
        f"{API}/pharmacies/{s['ph']}/batches/{bid}/adjust",
        json={"qty_delta": 3, "reason": "recall_return"},
        headers=s["staff"],
    )
    assert r.status_code == 422
    with SessionLocal() as db:
        b = db.get(StockBatch, bid)
        assert b.quantity == svc.movement_count(db, b.id) == 15
        actions = db.scalars(
            select(AuditEvent.action).where(AuditEvent.entity_type == "stock_batch")
        ).all()
        assert sorted(actions) == ["stock.adjust", "stock.dispense", "stock.receive"]
    moves = client.get(f"{API}/pharmacies/{s['ph']}/movements", headers=s["staff"]).json()
    assert [m["reason"] for m in moves["items"]] == ["adjust", "dispense", "receive"]
    assert moves["items"][0]["by"] == "staff@x.org"
    assert moves["items"][0]["generic_name"] == "metformin"


def test_alert_flags_and_write_off(client, setup):
    s = setup
    client.put(
        f"{API}/pharmacies/{s['ph']}/thresholds/{s['product']}",
        json={"min_quantity": 50, "near_expiry_days": 60},
        headers=s["owner"],
    )
    _receive(client, s, "SOON", 30, 10)
    with SessionLocal() as db:
        db.add(
            StockBatch(
                pharmacy_id=s["ph"],
                product_id=s["product"],
                batch_no="GONE",
                expiry_date=svc.today() - timedelta(days=3),
                quantity=7,
            )
        )
        db.commit()
    stock = client.get(f"{API}/pharmacies/{s['ph']}/stock", headers=s["staff"]).json()
    row = stock["items"][0]
    assert set(row["flags"]) == {"expired", "near_expiry", "low_stock"}
    assert row["on_hand"] == 10 and row["expired_quantity"] == 7
    assert stock["counts"]["low_stock"] == 1

    r = client.post(f"{API}/pharmacies/{s['ph']}/write-off-expired", headers=s["staff"])
    assert r.json()["units"] == 7 and r.json()["items"][0]["batch_no"] == "GONE"
    row = client.get(f"{API}/pharmacies/{s['ph']}/stock", headers=s["staff"]).json()["items"][0]
    assert "expired" not in row["flags"] and [b["batch_no"] for b in row["batches"]] == ["SOON"]


def test_published_recall_flags_stock_on_hand(client, setup, run_daily):
    s = setup
    run_daily()  # sample feeds include a published metformin recall
    with SessionLocal() as db:
        n = db.scalar(select(NewsItem).where(NewsItem.drug_name == "metformin"))
        assert n is not None and n.status == NewsStatus.published
        n.medicine_id = s["medicine_id"]
        n.published_at = datetime.now(UTC)
        db.commit()
    # Nothing on hand yet: a recall alone does not flag an empty shelf
    counts = client.get(f"{API}/pharmacies/{s['ph']}/stock", headers=s["staff"]).json()["counts"]
    assert counts["recall"] == 0
    _receive(client, s, "R1", 200, 10)
    stock = client.get(f"{API}/pharmacies/{s['ph']}/stock?flag=recall", headers=s["staff"]).json()
    assert len(stock["items"]) == 1
    recall = stock["items"][0]["recalls"][0]
    assert recall["news_item_id"] == str(n.id) and isinstance(recall["headline"], str)
    assert isinstance(stock["disclaimer"], str)
    km = client.get(f"{API}/pharmacies/{s['ph']}/stock?lang=km", headers=s["staff"]).json()
    assert km["disclaimer"] != stock["disclaimer"]


def test_business_date_uses_phnom_penh(monkeypatch):
    # 2026-12-18 20:00 UTC is already 2026-12-19 in Phnom Penh (UTC+7)
    class Fixed(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 12, 18, 20, 0, tzinfo=UTC).astimezone(tz)

    monkeypatch.setattr(svc, "datetime", Fixed)
    assert svc.today() == date(2026, 12, 19)


def test_product_search(client, setup):
    r = client.get(f"{API}/products?q=metf", headers=setup["staff"])
    assert r.status_code == 200
    assert {p["generic_name"] for p in r.json()["items"]} == {"metformin"}
