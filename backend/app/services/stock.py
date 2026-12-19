"""Pharmacy stock: batches, first-expiry-first-out dispensing and stock alerts.

Every quantity change is a StockMovement row plus an audit event in the same transaction, so
the batch quantity always equals the sum of its movements. Batches are locked (SELECT ... FOR
UPDATE) before a change, so two tills dispensing at once cannot oversell a batch.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import audit
from app.core.config import get_settings
from app.models import (
    AppUser,
    Brand,
    Medicine,
    NewsItem,
    Product,
    StockBatch,
    StockMovement,
    StockThreshold,
)
from app.models.enums import ActorType, EventType, MovementReason, NewsStatus
from app.services.i18n import pick

DEFAULT_NEAR_EXPIRY_DAYS = 90
RECALL_LOOKBACK_DAYS = 180
FLAGS = ("expired", "near_expiry", "low_stock", "recall")


class StockError(Exception):
    """A request that the stock rules refuse (shown to the user as a 409/422)."""

    def __init__(self, message: str, status: int = 409, detail: dict | None = None):
        super().__init__(message)
        self.status = status
        self.detail = detail or {}


def today() -> date:
    """Business date in the pharmacy's time zone (Asia/Phnom_Penh), not UTC."""
    return datetime.now(ZoneInfo(get_settings().timezone)).date()


def product_label(db: Session, product: Product) -> dict:
    med = db.get(Medicine, product.medicine_id)
    brand = db.get(Brand, product.brand_id) if product.brand_id else None
    return {
        "product_id": str(product.id),
        "medicine_id": str(product.medicine_id),
        "generic_name": med.generic_name if med else None,
        "brand_name": brand.brand_name if brand else None,
        "dosage_form": product.dosage_form.value,
        "strength": product.strength,
        "route": product.route.value,
    }


def batch_out(b: StockBatch, on: date, near_days: int) -> dict:
    days_left = (b.expiry_date - on).days
    if days_left < 0:
        state = "expired"
    elif days_left <= near_days:
        state = "near_expiry"
    else:
        state = "ok"
    return {
        "id": str(b.id),
        "batch_no": b.batch_no,
        "expiry_date": b.expiry_date.isoformat(),
        "quantity": b.quantity,
        "received_at": b.received_at.isoformat() if b.received_at else None,
        "days_to_expiry": days_left,
        "state": state,
    }


def _move(db: Session, batch: StockBatch, delta: int, reason: MovementReason, user: AppUser):
    if batch.quantity + delta < 0:
        raise StockError(
            f"Batch {batch.batch_no} has {batch.quantity}; cannot remove {-delta}",
            detail={"batch_id": str(batch.id), "available": batch.quantity},
        )
    batch.quantity += delta
    db.add(StockMovement(batch_id=batch.id, qty_delta=delta, reason=reason, user_id=user.id))
    audit.record(
        db,
        actor_type=ActorType.user,
        actor=str(user.id),
        action=f"stock.{reason.value}",
        entity_type="stock_batch",
        entity_id=batch.id,
        output={
            "pharmacy_id": str(batch.pharmacy_id),
            "product_id": str(batch.product_id),
            "batch_no": batch.batch_no,
            "qty_delta": delta,
            "quantity": batch.quantity,
        },
    )


def receive(
    db: Session,
    pharmacy_id: uuid.UUID,
    user: AppUser,
    *,
    product_id: uuid.UUID,
    batch_no: str,
    expiry_date: date,
    quantity: int,
) -> StockBatch:
    if db.get(Product, product_id) is None:
        raise StockError("Product not found", status=404)
    if expiry_date < today():
        raise StockError("This batch has already expired; do not receive it", status=422)
    batch_no = batch_no.strip()
    batch = db.scalar(
        select(StockBatch)
        .where(
            StockBatch.pharmacy_id == pharmacy_id,
            StockBatch.product_id == product_id,
            StockBatch.batch_no == batch_no,
        )
        .with_for_update()
    )
    if batch is None:
        batch = StockBatch(
            pharmacy_id=pharmacy_id,
            product_id=product_id,
            batch_no=batch_no,
            expiry_date=expiry_date,
            quantity=0,
        )
        db.add(batch)
        db.flush()
    elif batch.expiry_date != expiry_date:
        raise StockError(
            f"Batch {batch_no} is on file with expiry {batch.expiry_date.isoformat()}; "
            "check the pack before receiving it",
            detail={"batch_id": str(batch.id), "expiry_date": batch.expiry_date.isoformat()},
        )
    _move(db, batch, quantity, MovementReason.receive, user)
    return batch


@dataclass
class Allocation:
    batch: StockBatch
    quantity: int


def dispense(
    db: Session, pharmacy_id: uuid.UUID, user: AppUser, *, product_id: uuid.UUID, quantity: int
) -> list[Allocation]:
    """Take `quantity` from the batches that expire first. Expired batches are never used."""
    on = today()
    batches = db.scalars(
        select(StockBatch)
        .where(
            StockBatch.pharmacy_id == pharmacy_id,
            StockBatch.product_id == product_id,
            StockBatch.quantity > 0,
            StockBatch.expiry_date >= on,
        )
        .order_by(StockBatch.expiry_date, StockBatch.received_at, StockBatch.batch_no)
        .with_for_update()
    ).all()
    available = sum(b.quantity for b in batches)
    if available < quantity:
        raise StockError(
            f"Only {available} in date; cannot dispense {quantity}",
            detail={"available": available},
        )
    plan: list[Allocation] = []
    remaining = quantity
    for b in batches:
        if remaining == 0:
            break
        take = min(b.quantity, remaining)
        plan.append(Allocation(b, take))
        remaining -= take
    for a in plan:
        _move(db, a.batch, -a.quantity, MovementReason.dispense, user)
    return plan


def adjust(
    db: Session, batch: StockBatch, user: AppUser, *, qty_delta: int, reason: MovementReason
) -> StockBatch:
    if qty_delta == 0:
        raise StockError("Nothing to change", status=422)
    if reason in (MovementReason.expire, MovementReason.recall_return) and qty_delta > 0:
        raise StockError("A write-off or recall return removes stock", status=422)
    _move(db, batch, qty_delta, reason, user)
    return batch


def write_off_expired(
    db: Session, pharmacy_id: uuid.UUID, user: AppUser
) -> list[tuple[StockBatch, int]]:
    """Remove every expired unit (reason "expire"). Returns each batch with the units removed."""
    batches = db.scalars(
        select(StockBatch)
        .where(
            StockBatch.pharmacy_id == pharmacy_id,
            StockBatch.quantity > 0,
            StockBatch.expiry_date < today(),
        )
        .with_for_update()
    ).all()
    out = []
    for b in batches:
        units = b.quantity
        _move(db, b, -units, MovementReason.expire, user)
        out.append((b, units))
    return out


def recalls_by_medicine(db: Session, medicine_ids: set[uuid.UUID]) -> dict[uuid.UUID, list[dict]]:
    """Published recall news for these medicines in the last 180 days."""
    if not medicine_ids:
        return {}
    since = datetime.now(UTC) - timedelta(days=RECALL_LOOKBACK_DAYS)
    rows = db.scalars(
        select(NewsItem)
        .where(
            NewsItem.medicine_id.in_(medicine_ids),
            NewsItem.event_type == EventType.recall,
            NewsItem.status == NewsStatus.published,
            NewsItem.published_at >= since,
        )
        .order_by(NewsItem.published_at.desc())
    ).all()
    out: dict[uuid.UUID, list[dict]] = {}
    for n in rows:
        out.setdefault(n.medicine_id, []).append(
            {
                "news_item_id": str(n.id),
                "headline": n.headline,
                "brand_name": n.brand_name,
                "source_url": n.source_url,
                "published_at": n.published_at.isoformat() if n.published_at else None,
            }
        )
    return out


def stock_summary(db: Session, pharmacy_id: uuid.UUID, lang: str = "en") -> list[dict]:
    """One row per product held (or with a threshold), batches in FEFO order, with flags."""
    on = today()
    batches = db.scalars(
        select(StockBatch)
        .where(StockBatch.pharmacy_id == pharmacy_id)
        .order_by(StockBatch.expiry_date, StockBatch.received_at, StockBatch.batch_no)
    ).all()
    thresholds = {
        t.product_id: t
        for t in db.scalars(select(StockThreshold).where(StockThreshold.pharmacy_id == pharmacy_id))
    }
    product_ids = {b.product_id for b in batches} | set(thresholds)
    products = {p.id: p for p in db.scalars(select(Product).where(Product.id.in_(product_ids)))}
    recalls = recalls_by_medicine(db, {p.medicine_id for p in products.values()})

    rows = []
    for pid, product in products.items():
        t = thresholds.get(pid)
        near_days = t.near_expiry_days if t else DEFAULT_NEAR_EXPIRY_DAYS
        held = [b for b in batches if b.product_id == pid and b.quantity > 0]
        out = [batch_out(b, on, near_days) for b in held]
        usable = sum(b["quantity"] for b in out if b["state"] != "expired")
        min_q = t.min_quantity if t else 0
        product_recalls = [
            {**r, "headline": pick(r["headline"], lang)}
            for r in recalls.get(product.medicine_id, [])
        ]
        flags = []
        if any(b["state"] == "expired" for b in out):
            flags.append("expired")
        if any(b["state"] == "near_expiry" for b in out):
            flags.append("near_expiry")
        if usable < min_q or (usable == 0 and t is not None):
            flags.append("low_stock")
        if product_recalls and held:
            flags.append("recall")
        rows.append(
            {
                **product_label(db, product),
                "on_hand": usable,
                "expired_quantity": sum(b["quantity"] for b in out if b["state"] == "expired"),
                "min_quantity": min_q,
                "near_expiry_days": near_days,
                "next_expiry": next(
                    (b["expiry_date"] for b in out if b["state"] != "expired"), None
                ),
                "batches": out,
                "flags": flags,
                "recalls": product_recalls if held else [],
            }
        )
    rows.sort(key=lambda r: ((r["generic_name"] or "").lower(), r["strength"], r["dosage_form"]))
    return rows


def movement_count(db: Session, batch_id: uuid.UUID) -> int:
    return db.scalar(
        select(func.coalesce(func.sum(StockMovement.qty_delta), 0)).where(
            StockMovement.batch_id == batch_id
        )
    )
