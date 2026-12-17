"""Run the pipeline once. Used by the scheduler, the admin API and the CLI:

python -m app.pipeline.runner --kind daily
python -m app.pipeline.runner --kind recall_fast
"""

import argparse
import json
import logging
import sys
from datetime import UTC, datetime

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.llm import LLM, get_llm
from app.core import audit
from app.core.db import SessionLocal
from app.models import AuditEvent, PipelineRun
from app.models.enums import ActorType, RunKind, RunStatus
from app.notify.delivery import deliver_pending
from app.pipeline.fetchers import make_http_client
from app.pipeline.graph import build_graph
from app.pipeline.nodes import RunContext

log = logging.getLogger("mediguide.pipeline")


def run_pipeline(
    kind: RunKind,
    *,
    db: Session | None = None,
    llm: LLM | None = None,
    http: httpx.Client | None = None,
    triggered_by: str = "scheduler",
    run_id=None,
    deliver: bool = True,
    push=None,
    email=None,
) -> PipelineRun:
    own_db = db is None
    db = db or SessionLocal()
    http = http or make_http_client()
    try:
        run = db.get(PipelineRun, run_id) if run_id else None
        if run is None:
            run = PipelineRun(kind=kind, status=RunStatus.running)
            db.add(run)
            db.flush()
        audit.record(
            db,
            actor_type=ActorType.system,
            actor=triggered_by,
            action="pipeline.start",
            entity_type="pipeline_run",
            entity_id=run.id,
            run_id=run.id,
            output={"kind": kind.value},
        )
        db.commit()
        log.info("pipeline %s run %s started by %s", kind.value, run.id, triggered_by)
        ctx = RunContext(db=db, llm=llm or get_llm(), http=http, run=run)
        try:
            build_graph(ctx).invoke({})
            run.status = (
                RunStatus.partial
                if ctx.stats["errors"] or ctx.stats["sources_failed"]
                else RunStatus.succeeded
            )
        except Exception as exc:  # a crash in the graph itself
            db.rollback()
            log.exception("pipeline run %s failed", run.id)
            ctx.stats["fatal"] = 1
            run.status = RunStatus.failed
            audit.record(
                db,
                actor_type=ActorType.system,
                actor="pipeline",
                action="pipeline.error",
                run_id=run.id,
                output={"error": f"{type(exc).__name__}: {exc}"[:500]},
            )
        if deliver and ctx.stats.get("notifications_queued"):
            # Send at once rather than waiting for the delivery job: this is what keeps an
            # urgent recall inside the 15-minute alert target.
            try:
                sent = deliver_pending(db, push, email)
                ctx.stats.update({f"delivery_{k}": v for k, v in sent.items()})
            except Exception:  # the delivery job retries anything left queued
                db.rollback()
                log.exception("immediate delivery after run %s failed", run.id)
        run.finished_at = datetime.now(UTC)
        run.stats = {**dict(ctx.stats), "triggered_by": triggered_by}
        audit.record(
            db,
            actor_type=ActorType.system,
            actor=triggered_by,
            action="pipeline.finish",
            entity_type="pipeline_run",
            entity_id=run.id,
            run_id=run.id,
            output={"status": run.status.value, "stats": run.stats},
        )
        db.commit()
        log.info("pipeline run %s finished: %s %s", run.id, run.status.value, run.stats)
        return run
    finally:
        if own_db:
            db.close()


def audit_log_lines(db: Session, run_id) -> list[str]:
    rows = db.scalars(
        select(AuditEvent).where(AuditEvent.run_id == run_id).order_by(AuditEvent.id)
    ).all()
    return [
        json.dumps(
            {
                "at": e.at.isoformat(),
                "actor": f"{e.actor_type.value}:{e.actor}",
                "action": e.action,
                "entity": f"{e.entity_type}:{e.entity_id}" if e.entity_type else None,
                "model": e.model,
                "prompt_version": e.prompt_version,
                "output": e.output,
            },
            ensure_ascii=False,
            default=str,
        )
        for e in rows
    ]


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Run the MediGuide agent pipeline once.")
    p.add_argument(
        "--kind", choices=[RunKind.daily.value, RunKind.recall_fast.value], default="daily"
    )
    p.add_argument("--fixtures", help="Serve source URLs from this folder (offline run)")
    p.add_argument("--print-audit", action="store_true", help="Print the run's audit trail")
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    http = None
    if args.fixtures:
        from app.pipeline.fixtures import fixture_transport

        http = make_http_client(fixture_transport(args.fixtures))
    run = run_pipeline(RunKind(args.kind), http=http, triggered_by="cli")
    if args.print_audit:
        with SessionLocal() as db:
            for line in audit_log_lines(db, run.id):
                print(line)
    return 0 if run.status != RunStatus.failed else 1


if __name__ == "__main__":
    sys.exit(main())
