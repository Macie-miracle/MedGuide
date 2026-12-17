"""Pipeline runs (admin): start a run by hand, list runs, read a run's audit trail."""

import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import require_roles
from app.models import AppUser, AuditEvent, PipelineRun
from app.models.enums import Role, RunKind, RunStatus
from app.schemas.pipeline import RunIn

router = APIRouter(prefix="/pipeline", tags=["pipeline"])
STALE_AFTER = timedelta(hours=2)


def run_out(r: PipelineRun) -> dict:
    return {
        "id": str(r.id),
        "kind": r.kind.value,
        "status": r.status.value,
        "started_at": r.started_at.isoformat() if r.started_at else None,
        "finished_at": r.finished_at.isoformat() if r.finished_at else None,
        "stats": r.stats,
    }


def execute_run(kind: RunKind, run_id: uuid.UUID, user: str) -> None:
    """Background task. Overridden in tests to inject the fake LLM and fixture sources."""
    from app.pipeline.runner import run_pipeline

    run_pipeline(kind, run_id=run_id, triggered_by=user)


def get_executor():
    return execute_run


@router.post("/runs", status_code=status.HTTP_202_ACCEPTED)
def start_run(
    body: RunIn,
    background: BackgroundTasks,
    user: AppUser = Depends(require_roles(Role.admin)),
    db: Session = Depends(get_db),
    executor=Depends(get_executor),
) -> dict:
    if body.kind not in (RunKind.daily, RunKind.recall_fast):
        raise HTTPException(422, "Only daily and recall_fast runs can be started here")
    busy = db.scalar(
        select(PipelineRun).where(
            PipelineRun.kind == body.kind,
            PipelineRun.status == RunStatus.running,
            PipelineRun.started_at > datetime.now(UTC) - STALE_AFTER,
        )
    )
    if busy:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Run {busy.id} is still running")
    run = PipelineRun(kind=body.kind, status=RunStatus.running)
    db.add(run)
    db.commit()
    background.add_task(executor, body.kind, run.id, f"user:{user.id}")
    return run_out(run)


@router.get("/runs")
def list_runs(
    kind: RunKind | None = None,
    limit: int = Query(default=20, le=100),
    _: AppUser = Depends(require_roles(Role.pharmacist_reviewer)),
    db: Session = Depends(get_db),
) -> list[dict]:
    stmt = select(PipelineRun).order_by(PipelineRun.started_at.desc()).limit(limit)
    if kind:
        stmt = stmt.where(PipelineRun.kind == kind)
    return [run_out(r) for r in db.scalars(stmt)]


@router.get("/runs/{run_id}")
def get_run(
    run_id: uuid.UUID,
    _: AppUser = Depends(require_roles(Role.pharmacist_reviewer)),
    db: Session = Depends(get_db),
) -> dict:
    r = db.get(PipelineRun, run_id)
    if r is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Run not found")
    events = db.scalars(
        select(AuditEvent).where(AuditEvent.run_id == run_id).order_by(AuditEvent.id).limit(1000)
    )
    return {
        **run_out(r),
        "audit": [
            {
                "at": e.at.isoformat(),
                "actor": f"{e.actor_type.value}:{e.actor}",
                "action": e.action,
                "entity_type": e.entity_type,
                "entity_id": str(e.entity_id) if e.entity_id else None,
                "model": e.model,
                "prompt_version": e.prompt_version,
                "output": e.output,
            }
            for e in events
        ],
    }
