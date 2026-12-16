import uuid

from sqlalchemy.orm import Session

from app.models import AuditEvent
from app.models.enums import ActorType


def record(
    db: Session,
    *,
    actor_type: ActorType,
    actor: str,
    action: str,
    entity_type: str | None = None,
    entity_id: uuid.UUID | None = None,
    run_id: uuid.UUID | None = None,
    model: str | None = None,
    prompt_version: str | None = None,
    input_ref: dict | None = None,
    output: dict | None = None,
) -> None:
    """Add an audit row to the current transaction (committed with the change it describes)."""
    db.add(
        AuditEvent(
            actor_type=actor_type,
            actor=actor,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            run_id=run_id,
            model=model,
            prompt_version=prompt_version,
            input_ref=input_ref,
            output=output,
        )
    )
