"""Review queue: medicine record changes and digest items held by the publisher gate."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import require_roles
from app.models import AppUser, Medicine, NewsItem, ReviewTask
from app.models.enums import ReviewStatus, Role
from app.schemas.medicine import ReviewDecisionIn
from app.schemas.pipeline import NewsEditIn
from app.services import medicine as medicine_service
from app.services import news_review

router = APIRouter(prefix="/review", tags=["review"])


def _task_out(db: Session, t: ReviewTask, full: bool = False) -> dict:
    change = t.proposed_change or {}
    out = {
        "id": str(t.id),
        "entity_type": t.entity_type,
        "entity_id": str(t.entity_id),
        "reason": t.reason.value,
        "status": t.status.value,
        "action": change.get("action"),
        "title": (change.get("record") or {}).get("generic_name")
        or (change.get("headline") or {}).get("en"),
        "reasons": change.get("reasons") or [t.reason.value],
        "changed_fields": sorted(change.get("diff") or {}),
        "proposed_by": change.get("proposed_by"),
        "created_at": t.created_at.isoformat(),
        "decided_by": str(t.decided_by) if t.decided_by else None,
        "decision_note": t.decision_note,
    }
    if full:
        out["diff"] = change.get("diff")
        out["note"] = change.get("note")
        if t.entity_type == medicine_service.ENTITY:
            med = db.get(Medicine, t.entity_id)
            out["current"] = medicine_service.snapshot(db, med) if med else None
        elif t.entity_type == news_review.ENTITY:
            n = db.get(NewsItem, t.entity_id)
            out["verifier_notes"] = change.get("verifier_notes")
            out["current"] = _news_snapshot(n) if n else None
    return out


def _news_snapshot(n: NewsItem) -> dict:
    return {
        "event_type": n.event_type.value,
        "status": n.status.value,
        "headline": n.headline,
        "summary_pro": n.summary_pro,
        "summary_plain": n.summary_plain,
        "drug_name": n.drug_name,
        "brand_name": n.brand_name,
        "medicine_id": str(n.medicine_id) if n.medicine_id else None,
        "atc_code": n.atc_code,
        "region": n.region,
        "event_date": n.event_date.isoformat() if n.event_date else None,
        "source_url": n.source_url,
        "second_source_url": n.second_source_url,
        "confidence": n.confidence.value,
        "claim_type": n.claim_type.value,
        "is_urgent": n.is_urgent,
        "is_sponsored": n.is_sponsored,
    }


@router.get("/tasks")
def list_tasks(
    status_: ReviewStatus = Query(default=ReviewStatus.open, alias="status"),
    entity_type: str | None = None,
    _: AppUser = Depends(require_roles(Role.pharmacist_reviewer)),
    db: Session = Depends(get_db),
) -> list[dict]:
    stmt = select(ReviewTask).where(ReviewTask.status == status_)
    if entity_type:
        stmt = stmt.where(ReviewTask.entity_type == entity_type)
    return [_task_out(db, t) for t in db.scalars(stmt.order_by(ReviewTask.created_at)).all()]


def _get_task(db: Session, task_id: uuid.UUID) -> ReviewTask:
    t = db.get(ReviewTask, task_id, with_for_update=True)
    if t is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Task not found")
    return t


@router.get("/tasks/{task_id}")
def get_task(
    task_id: uuid.UUID,
    _: AppUser = Depends(require_roles(Role.pharmacist_reviewer)),
    db: Session = Depends(get_db),
) -> dict:
    t = db.get(ReviewTask, task_id)
    if t is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Task not found")
    return _task_out(db, t, full=True)


class ApproveIn(ReviewDecisionIn):
    edits: NewsEditIn | None = None


@router.post("/tasks/{task_id}/approve")
def approve(
    task_id: uuid.UUID,
    body: ApproveIn,
    user: AppUser = Depends(require_roles(Role.pharmacist_reviewer)),
    db: Session = Depends(get_db),
) -> dict:
    t = _get_task(db, task_id)
    if t.entity_type == news_review.ENTITY:
        news = news_review.decide(
            db, task=t, reviewer_id=user.id, approve=True, note=body.note, edits=body.edits
        )
        db.commit()
        return {"status": t.status.value, "item_status": news.status.value}
    version = medicine_service.decide(db, task=t, reviewer_id=user.id, approve=True, note=body.note)
    db.commit()
    return {"status": t.status.value, "version_no": version.version_no if version else None}


@router.post("/tasks/{task_id}/reject")
def reject(
    task_id: uuid.UUID,
    body: ReviewDecisionIn,
    user: AppUser = Depends(require_roles(Role.pharmacist_reviewer)),
    db: Session = Depends(get_db),
) -> dict:
    if not body.note:
        raise HTTPException(422, "A reason is required")
    t = _get_task(db, task_id)
    if t.entity_type == news_review.ENTITY:
        news = news_review.decide(db, task=t, reviewer_id=user.id, approve=False, note=body.note)
        db.commit()
        return {"status": t.status.value, "item_status": news.status.value}
    medicine_service.decide(db, task=t, reviewer_id=user.id, approve=False, note=body.note)
    db.commit()
    return {"status": t.status.value}
