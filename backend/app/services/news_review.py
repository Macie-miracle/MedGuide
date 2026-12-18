"""Pharmacist decisions on digest items held by the publisher gate."""

import uuid
from datetime import UTC, datetime

from fastapi import HTTPException, status
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.core import audit
from app.models import NewsItem, Notification, ReviewTask
from app.models.enums import (
    ActorType,
    NewsStatus,
    NotificationStatus,
    ReviewReason,
    ReviewStatus,
)
from app.notify.matching import queue_for_item
from app.schemas.pipeline import NewsEditIn

ENTITY = "news_item"
EDITABLE = ("headline", "summary_pro", "summary_plain")


def decide(
    db: Session,
    *,
    task: ReviewTask,
    reviewer_id: uuid.UUID,
    approve: bool,
    note: str | None,
    edits: NewsEditIn | None = None,
) -> NewsItem:
    if task.entity_type != ENTITY:
        raise HTTPException(422, "Not a digest review task")
    if task.status != ReviewStatus.open:
        raise HTTPException(status.HTTP_409_CONFLICT, "Task already decided")
    news = db.get(NewsItem, task.entity_id, with_for_update=True)
    if news is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Digest item not found")
    now = datetime.now(UTC)
    changed = {}
    if approve and edits:
        for field in EDITABLE:
            value = getattr(edits, field)
            if value:
                merged = {
                    **(getattr(news, field) or {}),
                    **{k: v for k, v in value.items() if k in ("en", "km") and v},
                }
                setattr(news, field, merged)
                changed[field] = merged
    if task.reason == ReviewReason.post_publish:
        # Already live (urgent). Approve confirms it; reject retracts it.
        action = "news.confirm" if approve else "news.retract"
        if not approve:
            news.status = NewsStatus.rejected
            # Stop anything not yet sent about a retracted item.
            db.execute(
                update(Notification)
                .where(
                    Notification.news_item_id == news.id,
                    Notification.status == NotificationStatus.queued,
                )
                .values(status=NotificationStatus.failed, last_error="retracted by reviewer")
            )
    else:
        action = "news.publish" if approve else "news.reject"
        news.status = NewsStatus.published if approve else NewsStatus.rejected
        if approve:
            news.published_at = now
            db.flush()
            queued = queue_for_item(db, news)
            audit.record(
                db,
                actor_type=ActorType.user,
                actor=str(reviewer_id),
                action="alert.queued",
                entity_type=ENTITY,
                entity_id=news.id,
                output={"notifications": queued},
            )
    task.status = (
        (ReviewStatus.edited if changed else ReviewStatus.approved)
        if approve
        else ReviewStatus.rejected
    )
    task.decided_by, task.decided_at, task.decision_note = reviewer_id, now, note
    audit.record(
        db,
        actor_type=ActorType.user,
        actor=str(reviewer_id),
        action=action,
        entity_type=ENTITY,
        entity_id=news.id,
        input_ref={"review_task_id": str(task.id)},
        output={"note": note, "edited": changed or None},
    )
    return news
