"""Pharmacy stock (FEFO). A pharmacy's owner and staff see and change its stock; admin sees all.

Owners also manage members and low-stock thresholds. Professionals and reviewers can open a
pharmacy (they become its owner); public accounts cannot.
"""

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.v1.health import DISCLAIMER
from app.core import audit
from app.core.db import get_db
from app.core.deps import get_current_user, require_roles
from app.models import (
    AppUser,
    Brand,
    Medicine,
    Pharmacy,
    PharmacyMember,
    Product,
    StockBatch,
    StockMovement,
    StockThreshold,
)
from app.models.enums import ActorType, MovementReason, PharmacyRole, Role
from app.schemas.stock import (
    AdjustIn,
    DispenseIn,
    MemberIn,
    PharmacyIn,
    PharmacyPatch,
    ReceiveIn,
    ThresholdIn,
)
from app.services import stock as svc
from app.services.i18n import get_lang, pick

router = APIRouter(tags=["stock"])
can_open = require_roles(Role.professional, Role.pharmacist_reviewer)


def _http(e: svc.StockError) -> HTTPException:
    detail = {"message": str(e), **e.detail} if e.detail else str(e)
    return HTTPException(e.status, detail)


def _access(
    db: Session, user: AppUser, pharmacy_id: uuid.UUID, owner: bool = False
) -> tuple[Pharmacy, PharmacyRole | None]:
    """Return the pharmacy and the caller's role there. 404 (not 403) hides other pharmacies."""
    p = db.get(Pharmacy, pharmacy_id)
    if p is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Pharmacy not found")
    m = db.get(PharmacyMember, (pharmacy_id, user.id))
    if user.role == Role.admin:
        return p, m.role if m else None
    if m is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Pharmacy not found")
    if owner and m.role != PharmacyRole.owner:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the pharmacy owner can do this")
    return p, m.role


def pharmacy_out(p: Pharmacy, my_role: PharmacyRole | None) -> dict:
    return {
        "id": str(p.id),
        "name": p.name,
        "licence_no": p.licence_no,
        "address": p.address,
        "my_role": my_role.value if my_role else None,
    }


def _audit(db: Session, user: AppUser, action: str, entity_id: uuid.UUID, output: dict):
    audit.record(
        db,
        actor_type=ActorType.user,
        actor=str(user.id),
        action=action,
        entity_type="pharmacy",
        entity_id=entity_id,
        output=output,
    )


# --- Products (to pick from when receiving) ------------------------------------------------
@router.get("/products")
def search_products(
    q: str = Query(default="", max_length=100),
    limit: int = Query(default=20, ge=1, le=50),
    db: Session = Depends(get_db),
    _: AppUser = Depends(get_current_user),
):
    stmt = (
        select(Product)
        .join(Medicine, Medicine.id == Product.medicine_id)
        .outerjoin(Brand, Brand.id == Product.brand_id)
    )
    if q.strip():
        like = f"%{q.strip().lower()}%"
        name, brand = func.lower(Medicine.generic_name), func.lower(Brand.brand_name)
        stmt = stmt.where(or_(name.like(like), brand.like(like)))
    stmt = stmt.order_by(Medicine.generic_name, Product.strength).limit(limit)
    return {"items": [svc.product_label(db, p) for p in db.scalars(stmt)]}


# --- Pharmacies and members -----------------------------------------------------------------
@router.get("/pharmacies")
def list_pharmacies(db: Session = Depends(get_db), user: AppUser = Depends(get_current_user)):
    if user.role == Role.admin:
        rows = db.execute(
            select(Pharmacy, PharmacyMember.role)
            .outerjoin(
                PharmacyMember,
                (PharmacyMember.pharmacy_id == Pharmacy.id) & (PharmacyMember.user_id == user.id),
            )
            .order_by(Pharmacy.name)
        ).all()
    else:
        rows = db.execute(
            select(Pharmacy, PharmacyMember.role)
            .join(PharmacyMember, PharmacyMember.pharmacy_id == Pharmacy.id)
            .where(PharmacyMember.user_id == user.id)
            .order_by(Pharmacy.name)
        ).all()
    return {"items": [pharmacy_out(p, r) for p, r in rows]}


@router.post("/pharmacies", status_code=status.HTTP_201_CREATED)
def create_pharmacy(
    body: PharmacyIn, db: Session = Depends(get_db), user: AppUser = Depends(can_open)
):
    p = Pharmacy(**body.model_dump())
    db.add(p)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Licence number already registered") from None
    db.add(PharmacyMember(pharmacy_id=p.id, user_id=user.id, role=PharmacyRole.owner))
    _audit(db, user, "pharmacy.create", p.id, body.model_dump())
    db.commit()
    return pharmacy_out(p, PharmacyRole.owner)


@router.get("/pharmacies/{pharmacy_id}")
def get_pharmacy(
    pharmacy_id: uuid.UUID, db: Session = Depends(get_db), user: AppUser = Depends(get_current_user)
):
    p, role = _access(db, user, pharmacy_id)
    out = pharmacy_out(p, role)
    rows = db.execute(
        select(PharmacyMember, AppUser)
        .join(AppUser, AppUser.id == PharmacyMember.user_id)
        .where(PharmacyMember.pharmacy_id == p.id)
        .order_by(AppUser.email)
    ).all()
    out["members"] = [
        {"user_id": str(u.id), "email": u.email, "role": m.role.value} for m, u in rows
    ]
    return out


@router.patch("/pharmacies/{pharmacy_id}")
def update_pharmacy(
    pharmacy_id: uuid.UUID,
    body: PharmacyPatch,
    db: Session = Depends(get_db),
    user: AppUser = Depends(get_current_user),
):
    p, role = _access(db, user, pharmacy_id, owner=True)
    changes = body.model_dump(exclude_unset=True)
    for k, v in changes.items():
        setattr(p, k, v)
    _audit(db, user, "pharmacy.update", p.id, changes)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Licence number already registered") from None
    return pharmacy_out(p, role)


@router.post("/pharmacies/{pharmacy_id}/members", status_code=status.HTTP_201_CREATED)
def add_member(
    pharmacy_id: uuid.UUID,
    body: MemberIn,
    db: Session = Depends(get_db),
    user: AppUser = Depends(get_current_user),
):
    p, _ = _access(db, user, pharmacy_id, owner=True)
    member = db.scalar(select(AppUser).where(func.lower(AppUser.email) == body.email.lower()))
    if member is None or not member.is_active:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, "No active account with that email; ask them to register"
        )
    existing = db.get(PharmacyMember, (p.id, member.id))
    if existing:
        existing.role = body.role
    else:
        db.add(PharmacyMember(pharmacy_id=p.id, user_id=member.id, role=body.role))
    _audit(db, user, "pharmacy.member_set", p.id, {"user_id": str(member.id), "role": body.role})
    db.commit()
    return {"user_id": str(member.id), "email": member.email, "role": body.role.value}


@router.delete(
    "/pharmacies/{pharmacy_id}/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT
)
def remove_member(
    pharmacy_id: uuid.UUID,
    user_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: AppUser = Depends(get_current_user),
):
    p, _ = _access(db, user, pharmacy_id, owner=True)
    m = db.get(PharmacyMember, (p.id, user_id))
    if m is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not a member")
    if m.role == PharmacyRole.owner:
        owners = db.scalar(
            select(func.count()).where(
                PharmacyMember.pharmacy_id == p.id, PharmacyMember.role == PharmacyRole.owner
            )
        )
        if owners <= 1:
            raise HTTPException(status.HTTP_409_CONFLICT, "A pharmacy needs at least one owner")
    db.delete(m)
    _audit(db, user, "pharmacy.member_remove", p.id, {"user_id": str(user_id)})
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Stock ----------------------------------------------------------------------------------
@router.get("/pharmacies/{pharmacy_id}/stock")
def get_stock(
    pharmacy_id: uuid.UUID,
    flag: str | None = Query(default=None, pattern="^(expired|near_expiry|low_stock|recall)$"),
    db: Session = Depends(get_db),
    user: AppUser = Depends(get_current_user),
    lang: str = Depends(get_lang),
):
    p, role = _access(db, user, pharmacy_id)
    rows = svc.stock_summary(db, p.id, lang)
    counts = {f: sum(f in r["flags"] for r in rows) for f in svc.FLAGS}
    if flag:
        rows = [r for r in rows if flag in r["flags"]]
    return {
        "pharmacy": pharmacy_out(p, role),
        "as_of": svc.today().isoformat(),
        "counts": counts,
        "items": rows,
        "disclaimer": pick(DISCLAIMER, lang),
    }


@router.post("/pharmacies/{pharmacy_id}/receive", status_code=status.HTTP_201_CREATED)
def receive_stock(
    pharmacy_id: uuid.UUID,
    body: ReceiveIn,
    db: Session = Depends(get_db),
    user: AppUser = Depends(get_current_user),
):
    p, _ = _access(db, user, pharmacy_id)
    try:
        b = svc.receive(db, p.id, user, **body.model_dump())
    except svc.StockError as e:
        db.rollback()
        raise _http(e) from None
    db.commit()
    return svc.batch_out(b, svc.today(), svc.DEFAULT_NEAR_EXPIRY_DAYS)


@router.post("/pharmacies/{pharmacy_id}/dispense")
def dispense_stock(
    pharmacy_id: uuid.UUID,
    body: DispenseIn,
    db: Session = Depends(get_db),
    user: AppUser = Depends(get_current_user),
):
    p, _ = _access(db, user, pharmacy_id)
    try:
        plan = svc.dispense(db, p.id, user, product_id=body.product_id, quantity=body.quantity)
    except svc.StockError as e:
        db.rollback()
        raise _http(e) from None
    db.commit()
    return {
        "dispensed": body.quantity,
        "from_batches": [
            {
                "batch_id": str(a.batch.id),
                "batch_no": a.batch.batch_no,
                "expiry_date": a.batch.expiry_date.isoformat(),
                "quantity": a.quantity,
                "left_in_batch": a.batch.quantity,
            }
            for a in plan
        ],
    }


def _batch(db: Session, pharmacy_id: uuid.UUID, batch_id: uuid.UUID) -> StockBatch:
    b = db.scalar(
        select(StockBatch)
        .where(StockBatch.id == batch_id, StockBatch.pharmacy_id == pharmacy_id)
        .with_for_update()
    )
    if b is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Batch not found")
    return b


@router.post("/pharmacies/{pharmacy_id}/batches/{batch_id}/adjust")
def adjust_batch(
    pharmacy_id: uuid.UUID,
    batch_id: uuid.UUID,
    body: AdjustIn,
    db: Session = Depends(get_db),
    user: AppUser = Depends(get_current_user),
):
    p, _ = _access(db, user, pharmacy_id)
    b = _batch(db, p.id, batch_id)
    try:
        svc.adjust(db, b, user, qty_delta=body.qty_delta, reason=MovementReason(body.reason))
    except svc.StockError as e:
        db.rollback()
        raise _http(e) from None
    db.commit()
    return svc.batch_out(b, svc.today(), svc.DEFAULT_NEAR_EXPIRY_DAYS)


@router.post("/pharmacies/{pharmacy_id}/write-off-expired")
def write_off_expired(
    pharmacy_id: uuid.UUID, db: Session = Depends(get_db), user: AppUser = Depends(get_current_user)
):
    p, _ = _access(db, user, pharmacy_id)
    removed = svc.write_off_expired(db, p.id, user)
    db.commit()
    return {
        "units": sum(n for _, n in removed),
        "items": [
            {
                "batch_id": str(b.id),
                "batch_no": b.batch_no,
                "expiry_date": b.expiry_date.isoformat(),
                "units": n,
                **svc.product_label(db, db.get(Product, b.product_id)),
            }
            for b, n in removed
        ],
    }


@router.get("/pharmacies/{pharmacy_id}/movements")
def list_movements(
    pharmacy_id: uuid.UUID,
    product_id: uuid.UUID | None = None,
    before: datetime | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    user: AppUser = Depends(get_current_user),
):
    p, _ = _access(db, user, pharmacy_id)
    stmt = (
        select(StockMovement, StockBatch, AppUser.email)
        .join(StockBatch, StockBatch.id == StockMovement.batch_id)
        .outerjoin(AppUser, AppUser.id == StockMovement.user_id)
        .where(StockBatch.pharmacy_id == p.id)
    )
    if product_id:
        stmt = stmt.where(StockBatch.product_id == product_id)
    if before:
        stmt = stmt.where(StockMovement.created_at < before)
    rows = db.execute(stmt.order_by(StockMovement.created_at.desc()).limit(limit)).all()
    held = {b.product_id for _, b, _ in rows}
    products = {
        pr.id: svc.product_label(db, pr)
        for pr in db.scalars(select(Product).where(Product.id.in_(held)))
    }
    return {
        "items": [
            {
                "id": str(m.id),
                "at": m.created_at.isoformat(),
                "reason": m.reason.value,
                "qty_delta": m.qty_delta,
                "batch_id": str(b.id),
                "batch_no": b.batch_no,
                "expiry_date": b.expiry_date.isoformat(),
                "by": email,
                **products[b.product_id],
            }
            for m, b, email in rows
        ]
    }


@router.put("/pharmacies/{pharmacy_id}/thresholds/{product_id}")
def set_threshold(
    pharmacy_id: uuid.UUID,
    product_id: uuid.UUID,
    body: ThresholdIn,
    db: Session = Depends(get_db),
    user: AppUser = Depends(get_current_user),
):
    p, _ = _access(db, user, pharmacy_id, owner=True)
    if db.get(Product, product_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Product not found")
    t = db.get(StockThreshold, (p.id, product_id))
    if t is None:
        t = StockThreshold(pharmacy_id=p.id, product_id=product_id)
        db.add(t)
    t.min_quantity = body.min_quantity
    t.near_expiry_days = body.near_expiry_days
    out = {"product_id": str(product_id), **body.model_dump()}
    _audit(db, user, "pharmacy.threshold_set", p.id, out)
    db.commit()
    return out
