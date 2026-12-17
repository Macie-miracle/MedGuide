"""Which users should hear about a published digest item, and on which channels."""

import uuid
from collections import defaultdict
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import (
    AppUser,
    Brand,
    Manufacturer,
    NewsItem,
    NewsItemIcd,
    Notification,
    Subscription,
)
from app.models.enums import Channel, NewsStatus, NotificationStatus, SubscriptionTarget


def _item_keys(db: Session, n: NewsItem) -> dict[SubscriptionTarget, set[str]]:
    """The subscription values this item matches, per target type (all lower case)."""
    atc = set()
    if n.atc_code:  # an item for C08CA01 matches C, C08, C08C, C08CA and C08CA01
        atc = {n.atc_code[:k].lower() for k in (1, 3, 4, 5, 7) if k <= len(n.atc_code)}
    icd = set()
    for code in db.scalars(select(NewsItemIcd.icd11_code).where(NewsItemIcd.news_item_id == n.id)):
        # BA00.1 also matches a subscription to BA00
        icd.add(code.lower())
        icd.add(code.split(".")[0].lower())
    brands = set()
    if n.brand_name:
        brands.add(n.brand_name.lower())
    if n.medicine_id:  # a generic recall concerns every brand of that medicine
        brands |= {
            b.lower()
            for b in db.scalars(select(Brand.brand_name).where(Brand.medicine_id == n.medicine_id))
        }
    makers = set()
    if n.manufacturer_id:
        m = db.get(Manufacturer, n.manufacturer_id)
        if m:
            makers.add(m.name.lower())
    return {
        SubscriptionTarget.atc_group: atc,
        SubscriptionTarget.disease: icd,
        SubscriptionTarget.brand: brands,
        SubscriptionTarget.manufacturer: makers,
    }


def match(db: Session, n: NewsItem) -> dict[uuid.UUID, set[Channel]]:
    """user id -> channels, merged across all of that user's matching subscriptions."""
    keys = _item_keys(db, n)
    out: dict[uuid.UUID, set[Channel]] = defaultdict(set)
    for target, values in keys.items():
        if not values:
            continue
        stmt = (
            select(Subscription)
            .join(AppUser, AppUser.id == Subscription.user_id)
            .where(
                AppUser.is_active.is_(True),
                Subscription.target == target,
                func.lower(Subscription.target_value).in_(values),
            )
        )
        if not n.is_urgent:
            stmt = stmt.where(Subscription.urgent_only.is_(False))
        for sub in db.scalars(stmt):
            out[sub.user_id] |= {Channel(c) for c in sub.channels}
    return dict(out)


def queue_for_item(db: Session, n: NewsItem) -> int:
    """Create queued notifications for a published item. Safe to call more than once."""
    if n.status != NewsStatus.published:
        return 0
    now = datetime.now(UTC)
    rows = [
        {
            "id": uuid.uuid4(),
            "user_id": user_id,
            "news_item_id": n.id,
            "channel": ch,
            "status": NotificationStatus.queued,
            "is_urgent": n.is_urgent,
            "attempts": 0,
            "queued_at": now,
            "next_attempt_at": now,
        }
        for user_id, channels in match(db, n).items()
        for ch in channels
    ]
    if not rows:
        return 0
    stmt = (
        insert(Notification)
        .values(rows)
        .on_conflict_do_nothing(index_elements=["user_id", "news_item_id", "channel"])
    )
    return len(db.execute(stmt.returning(Notification.id)).all())
