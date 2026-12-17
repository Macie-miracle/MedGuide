"""Source manager (admin). Only enabled sources with robots/terms checked are fetched."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import audit
from app.core.db import get_db
from app.core.deps import require_roles
from app.models import AppUser, Source
from app.models.enums import ActorType, Role
from app.pipeline.fetchers import FetchError, fetch_source, make_http_client, robots_allows
from app.schemas.pipeline import SourceIn, SourcePatch

router = APIRouter(prefix="/sources", tags=["sources"])
admin_only = require_roles(Role.admin)


def get_http():
    """Overridable in tests (fixture transport)."""
    with make_http_client() as http:
        yield http


def source_out(s: Source) -> dict:
    return {
        "id": str(s.id),
        "name": s.name,
        "kind": s.kind.value,
        "method": s.method.value,
        "url": s.url,
        "region": s.region,
        "trust": s.trust.value,
        "enabled": s.enabled,
        "robots_checked": s.robots_checked,
        "approved": s.approved,
        "terms_note": s.terms_note,
        "last_fetched_at": s.last_fetched_at.isoformat() if s.last_fetched_at else None,
        "last_error": s.last_error,
    }


def _get(db: Session, source_id: uuid.UUID) -> Source:
    s = db.get(Source, source_id)
    if s is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Source not found")
    return s


def _audit(db: Session, user: AppUser, action: str, s: Source, output: dict | None = None):
    audit.record(
        db,
        actor_type=ActorType.user,
        actor=str(user.id),
        action=action,
        entity_type="source",
        entity_id=s.id,
        output=output,
    )


@router.get("")
def list_sources(_: AppUser = Depends(admin_only), db: Session = Depends(get_db)) -> list[dict]:
    return [source_out(s) for s in db.scalars(select(Source).order_by(Source.name))]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_source(
    body: SourceIn, user: AppUser = Depends(admin_only), db: Session = Depends(get_db)
) -> dict:
    data = body.model_dump()
    data["url"] = str(data["url"])
    s = Source(**data, enabled=False, robots_checked=False)  # new sources start unapproved
    db.add(s)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "A source with that name exists") from None
    _audit(db, user, "source.create", s, data)
    db.commit()
    return source_out(s)


@router.get("/{source_id}")
def get_source(
    source_id: uuid.UUID, _: AppUser = Depends(admin_only), db: Session = Depends(get_db)
) -> dict:
    return source_out(_get(db, source_id))


@router.patch("/{source_id}")
def update_source(
    source_id: uuid.UUID,
    body: SourcePatch,
    user: AppUser = Depends(admin_only),
    db: Session = Depends(get_db),
) -> dict:
    s = _get(db, source_id)
    changes = body.model_dump(exclude_unset=True)
    if "url" in changes and changes["url"] is not None:
        changes["url"] = str(changes["url"])
        changes.setdefault("robots_checked", False)  # a new URL needs a new check
    for k, v in changes.items():
        if v is not None or k in ("region", "terms_note"):
            setattr(s, k, v)
    _audit(db, user, "source.update", s, {k: str(v) for k, v in changes.items()})
    db.commit()
    return source_out(s)


@router.post("/{source_id}/test")
def test_source(
    source_id: uuid.UUID,
    _: AppUser = Depends(admin_only),
    db: Session = Depends(get_db),
    http=Depends(get_http),
) -> dict:
    """Fetch now and preview what the collector would see. Stores nothing."""
    s = _get(db, source_id)
    allowed = robots_allows(http, s.url)
    result = {"robots_allowed": allowed, "documents": [], "error": None}
    if not allowed:
        result["error"] = "robots.txt disallows this URL for MediGuideBot"
        return result
    try:
        docs = fetch_source(http, s)
    except FetchError as exc:
        result["error"] = str(exc)
        return result
    result["documents"] = [
        {
            "url": d.url,
            "title": d.title,
            "published": d.published.isoformat() if d.published else None,
            "preview": d.body[:300],
        }
        for d in docs[:10]
    ]
    result["count"] = len(docs)
    return result
