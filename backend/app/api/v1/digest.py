"""Daily Digest, active alerts and trend reports. Public mode shows the plain summary."""

import uuid
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.health import DISCLAIMER
from app.core.config import get_settings
from app.core.db import get_db
from app.core.deps import get_current_user_optional
from app.models import AppUser, NewsItem, NewsItemIcd, TrendReport
from app.models.enums import Mode, NewsStatus, Role, TrendPeriod
from app.services.i18n import get_lang, pick
from app.services.mode import get_mode

router = APIRouter(tags=["digest"])
SPONSORED_LABEL = {"en": "Sponsored", "km": "ឧបត្ថម្ភ"}


def news_out(db: Session, n: NewsItem, lang: str, mode: Mode) -> dict:
    summary = n.summary_plain if mode == Mode.public else (n.summary_pro or n.summary_plain)
    out = {
        "id": str(n.id),
        "event_type": n.event_type.value,
        "headline": pick(n.headline, lang),
        "summary": pick(summary, lang),
        "drug_name": n.drug_name,
        "brand_name": n.brand_name,
        "medicine_id": str(n.medicine_id) if n.medicine_id else None,
        "atc_code": n.atc_code,
        "icd11_codes": list(
            db.scalars(select(NewsItemIcd.icd11_code).where(NewsItemIcd.news_item_id == n.id))
        ),
        "region": n.region,
        "event_date": n.event_date.isoformat() if n.event_date else None,
        "sources": [u for u in (n.source_url, n.second_source_url) if u],
        "is_urgent": n.is_urgent,
        "is_sponsored": n.is_sponsored,
        "published_at": n.published_at.isoformat() if n.published_at else None,
    }
    if n.is_sponsored:
        out["label"] = pick(SPONSORED_LABEL, lang)
    if mode == Mode.professional:
        out["confidence"] = n.confidence.value
        out["claim_type"] = n.claim_type.value
    return out


def _local_day(day: date) -> tuple[datetime, datetime]:
    tz = ZoneInfo(get_settings().timezone)
    lo = datetime.combine(day, time.min, tz)
    return lo, lo + timedelta(days=1)


@router.get("/digest")
def get_digest(
    day: date | None = Query(default=None, alias="date"),
    lang: str = Depends(get_lang),
    mode: Mode = Depends(get_mode),
    db: Session = Depends(get_db),
) -> dict:
    """Items published on one local day (Asia/Phnom_Penh). Sponsored items are kept apart."""
    tz = ZoneInfo(get_settings().timezone)
    day = day or datetime.now(UTC).astimezone(tz).date()
    lo, hi = _local_day(day)
    rows = db.scalars(
        select(NewsItem)
        .where(
            NewsItem.status == NewsStatus.published,
            NewsItem.published_at >= lo,
            NewsItem.published_at < hi,
        )
        .order_by(NewsItem.is_urgent.desc(), NewsItem.published_at)
    ).all()
    sections: dict[str, list] = {}
    sponsored = []
    for n in rows:
        item = news_out(db, n, lang, mode)
        if n.is_sponsored:
            sponsored.append(item)
        else:
            sections.setdefault(n.event_type.value, []).append(item)
    return {
        "date": day.isoformat(),
        "timezone": str(tz),
        "mode": mode.value,
        "disclaimer": pick(DISCLAIMER, lang),
        "urgent": [i for items in sections.values() for i in items if i["is_urgent"]],
        "sections": [{"event_type": k, "items": v} for k, v in sorted(sections.items())],
        "sponsored": sponsored,
        "count": len(rows),
    }


@router.get("/digest/items/{item_id}")
def get_digest_item(
    item_id: uuid.UUID,
    lang: str = Depends(get_lang),
    mode: Mode = Depends(get_mode),
    user: AppUser | None = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
) -> dict:
    n = db.get(NewsItem, item_id)
    reviewer = user is not None and user.role in (Role.admin, Role.pharmacist_reviewer)
    if n is None or (n.status != NewsStatus.published and not reviewer):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Item not found")
    return {
        **news_out(db, n, lang, mode),
        "status": n.status.value,
        "disclaimer": pick(DISCLAIMER, lang),
    }


@router.get("/alerts/active")
def active_alerts(
    days: int = Query(default=30, ge=1, le=90),
    lang: str = Depends(get_lang),
    mode: Mode = Depends(get_mode),
    db: Session = Depends(get_db),
) -> dict:
    since = datetime.now(UTC) - timedelta(days=days)
    rows = db.scalars(
        select(NewsItem)
        .where(
            NewsItem.status == NewsStatus.published,
            NewsItem.is_urgent.is_(True),
            NewsItem.published_at >= since,
        )
        .order_by(NewsItem.published_at.desc())
    ).all()
    return {
        "disclaimer": pick(DISCLAIMER, lang),
        "emergency_number": get_settings().emergency_number,
        "items": [news_out(db, n, lang, mode) for n in rows],
    }


@router.get("/trends/latest")
def latest_trend(
    period: TrendPeriod = TrendPeriod.week,
    lang: str = Depends(get_lang),
    mode: Mode = Depends(get_mode),
    db: Session = Depends(get_db),
) -> dict:
    r = db.scalar(
        select(TrendReport)
        .where(TrendReport.period == period)
        .order_by(TrendReport.period_start.desc())
    )
    if r is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No trend report yet")
    out = {
        "period": r.period.value,
        "period_start": r.period_start.isoformat(),
        "narrative": pick(r.narrative, lang),
    }
    if mode == Mode.professional:
        out["metrics"] = r.metrics
    return out
