"""The signed-in user's alert subscriptions, devices and in-app notifications."""

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.v1.digest import news_out
from app.core.db import get_db
from app.core.deps import get_current_user
from app.models import (
    AppUser,
    AtcCode,
    Brand,
    ChatSession,
    Consent,
    DeviceToken,
    Icd11Entity,
    Manufacturer,
    NewsItem,
    Notification,
    Subscription,
)
from app.models.enums import Channel, ConsentKind, Mode, Role, SubscriptionTarget
from app.schemas.notify import DeviceIn, SubscriptionIn, SubscriptionPatch
from app.services.i18n import get_lang, pick

router = APIRouter(prefix="/me", tags=["me"])


def _canonical(db: Session, target: SubscriptionTarget, value: str) -> tuple[str, str | None]:
    """Check the value exists and return (stored value, display label)."""
    v = value.strip()
    if target == SubscriptionTarget.atc_group:
        atc = db.get(AtcCode, v.upper())
        if atc:
            return atc.code, pick(atc.name, "en")
    elif target == SubscriptionTarget.disease:
        icd = db.get(Icd11Entity, v.upper())
        if icd:
            return icd.code, pick(icd.title, "en")
    elif target == SubscriptionTarget.brand:
        name = db.scalar(
            select(Brand.brand_name).where(func.lower(Brand.brand_name) == v.lower()).limit(1)
        )
        if name:
            return name, name
    elif target == SubscriptionTarget.manufacturer:
        name = db.scalar(
            select(Manufacturer.name).where(func.lower(Manufacturer.name) == v.lower())
        )
        if name:
            return name, name
    raise HTTPException(422, f"Unknown {target.value}: {value}")


def sub_out(db: Session, s: Subscription) -> dict:
    label = None
    try:
        _, label = _canonical(db, s.target, s.target_value)
    except HTTPException:
        pass
    return {
        "id": str(s.id),
        "target": s.target.value,
        "target_value": s.target_value,
        "label": label,
        "channels": s.channels,
        "urgent_only": s.urgent_only,
    }


def _own(db: Session, user: AppUser, sub_id: uuid.UUID) -> Subscription:
    s = db.get(Subscription, sub_id)
    if s is None or s.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Subscription not found")
    return s


@router.get("/subscriptions")
def list_subscriptions(
    user: AppUser = Depends(get_current_user), db: Session = Depends(get_db)
) -> list[dict]:
    rows = db.scalars(
        select(Subscription)
        .where(Subscription.user_id == user.id)
        .order_by(Subscription.created_at)
    )
    return [sub_out(db, s) for s in rows]


@router.post("/subscriptions", status_code=status.HTTP_201_CREATED)
def create_subscription(
    body: SubscriptionIn, user: AppUser = Depends(get_current_user), db: Session = Depends(get_db)
) -> dict:
    value, _ = _canonical(db, body.target, body.target_value)
    s = Subscription(
        user_id=user.id,
        target=body.target,
        target_value=value,
        channels=[c.value for c in body.channels],
        urgent_only=body.urgent_only,
    )
    db.add(s)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Already subscribed") from None
    return sub_out(db, s)


@router.patch("/subscriptions/{sub_id}")
def update_subscription(
    sub_id: uuid.UUID,
    body: SubscriptionPatch,
    user: AppUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    s = _own(db, user, sub_id)
    if body.channels is not None:
        s.channels = [c.value for c in body.channels]
    if body.urgent_only is not None:
        s.urgent_only = body.urgent_only
    db.commit()
    return sub_out(db, s)


@router.delete("/subscriptions/{sub_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_subscription(
    sub_id: uuid.UUID, user: AppUser = Depends(get_current_user), db: Session = Depends(get_db)
) -> Response:
    db.delete(_own(db, user, sub_id))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/devices", status_code=status.HTTP_201_CREATED)
def register_device(
    body: DeviceIn, user: AppUser = Depends(get_current_user), db: Session = Depends(get_db)
) -> dict:
    """Register a push token. A token already on another account moves to this one."""
    d = db.scalar(select(DeviceToken).where(DeviceToken.token == body.token))
    if d is None:
        d = DeviceToken(user_id=user.id, token=body.token, platform=body.platform)
        db.add(d)
    else:
        d.user_id, d.platform = user.id, body.platform
    db.commit()
    return {"id": str(d.id), "platform": d.platform.value}


@router.delete("/devices", status_code=status.HTTP_204_NO_CONTENT)
def unregister_device(
    token: str = Query(min_length=10),
    user: AppUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    db.execute(
        delete(DeviceToken).where(DeviceToken.token == token, DeviceToken.user_id == user.id)
    )
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/notifications")
def list_notifications(
    unread: bool = False,
    limit: int = Query(default=50, le=200),
    lang: str = Depends(get_lang),
    user: AppUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """In-app alert feed, newest first."""
    stmt = (
        select(Notification)
        .where(Notification.user_id == user.id, Notification.channel == Channel.in_app)
        .order_by(Notification.queued_at.desc())
        .limit(limit)
    )
    if unread:
        stmt = stmt.where(Notification.read_at.is_(None))
    mode = Mode.public if user.role == Role.public else Mode.professional
    items = []
    for n in db.scalars(stmt):
        item = db.get(NewsItem, n.news_item_id)
        items.append(
            {
                "id": str(n.id),
                "queued_at": n.queued_at.isoformat(),
                "read": n.read_at is not None,
                "item": news_out(db, item, lang, mode),
            }
        )
    unread_count = db.scalar(
        select(func.count())
        .select_from(Notification)
        .where(
            Notification.user_id == user.id,
            Notification.channel == Channel.in_app,
            Notification.read_at.is_(None),
        )
    )
    return {"unread": unread_count, "items": items}


@router.post("/notifications/{note_id}/read")
def mark_read(
    note_id: uuid.UUID, user: AppUser = Depends(get_current_user), db: Session = Depends(get_db)
) -> dict:
    n = db.get(Notification, note_id)
    if n is None or n.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Notification not found")
    n.read_at = n.read_at or datetime.now(UTC)
    db.commit()
    return {"id": str(n.id), "read": True}


@router.get("/consents")
def list_consents(user: AppUser = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    active = set(
        db.scalars(
            select(Consent.kind).where(Consent.user_id == user.id, Consent.revoked_at.is_(None))
        )
    )
    return {k.value: k in active for k in ConsentKind}


@router.post("/consents/{kind}", status_code=status.HTTP_201_CREATED)
def grant_consent(
    kind: ConsentKind, user: AppUser = Depends(get_current_user), db: Session = Depends(get_db)
) -> dict:
    exists = db.scalar(
        select(Consent).where(
            Consent.user_id == user.id, Consent.kind == kind, Consent.revoked_at.is_(None)
        )
    )
    if exists is None:
        db.add(Consent(user_id=user.id, kind=kind))
        db.commit()
    return {kind.value: True}


@router.delete("/consents/{kind}")
def revoke_consent(
    kind: ConsentKind, user: AppUser = Depends(get_current_user), db: Session = Depends(get_db)
) -> dict:
    """Revoking chat-history consent also deletes every stored chat."""
    for c in db.scalars(
        select(Consent).where(
            Consent.user_id == user.id, Consent.kind == kind, Consent.revoked_at.is_(None)
        )
    ):
        c.revoked_at = datetime.now(UTC)
    deleted = 0
    if kind == ConsentKind.store_chat_history:
        deleted = db.execute(delete(ChatSession).where(ChatSession.user_id == user.id)).rowcount
    db.commit()
    return {kind.value: False, "chats_deleted": deleted}
