"""Database rules from the design doc, checked against the migrated schema."""

import uuid
from datetime import date

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import DBAPIError, IntegrityError

from app.core.db import engine
from app.models import (
    AtcCode,
    AuditEvent,
    ClinicalStatement,
    Medicine,
    Reference,
)
from app.models.enums import (
    ActorType,
    LegalStatus,
    ReferenceKind,
    StatementKind,
    TechnologyType,
)

EXPECTED_TABLES = 40  # 38 from step 1 + chat_session, chat_message (step 5)


def test_all_tables_exist():
    names = set(inspect(engine).get_table_names()) - {"alembic_version"}
    assert len(names) == EXPECTED_TABLES, sorted(names)


def test_required_extensions_installed():
    with engine.connect() as c:
        ext = set(c.execute(text("SELECT extname FROM pg_extension")).scalars())
    assert {"vector", "citext", "pg_trgm"} <= ext


def _medicine(db) -> Medicine:
    m = Medicine(
        generic_name="metformin",
        technology_type=TechnologyType.small_molecule,
        legal_status=LegalStatus.rx,
        who_essential=True,
    )
    db.add(m)
    db.flush()
    return m


def test_clinical_statement_requires_source_and_verified_date(db):
    m = _medicine(db)
    db.add(
        ClinicalStatement(
            medicine_id=m.id,
            kind=StatementKind.contraindication,
            text={"en": "Severe renal impairment"},
            reference_id=None,
            verified_on=date(2026, 12, 1),
        )
    )
    with pytest.raises(IntegrityError):
        db.flush()
    db.rollback()


def test_clinical_statement_with_source_saves(db):
    m = _medicine(db)
    ref = Reference(
        kind=ReferenceKind.regulator_label,
        title="Metformin label",
        url="https://example.org/label",
        accessed_on=date(2026, 12, 1),
    )
    db.add(ref)
    db.flush()
    db.add(
        ClinicalStatement(
            medicine_id=m.id,
            kind=StatementKind.contraindication,
            text={"en": "Severe renal impairment"},
            reference_id=ref.id,
            verified_on=date(2026, 12, 1),
        )
    )
    db.commit()


def test_atc_level_must_be_1_to_5(db):
    db.add(AtcCode(code="A", level=6, name={"en": "bad"}))
    with pytest.raises(IntegrityError):
        db.flush()
    db.rollback()


def test_atc_hierarchy(db):
    for code, level, parent in [
        ("A", 1, None),
        ("A10", 2, "A"),
        ("A10B", 3, "A10"),
        ("A10BA", 4, "A10B"),
        ("A10BA02", 5, "A10BA"),
    ]:
        db.add(AtcCode(code=code, level=level, parent_code=parent, name={"en": code}))
        db.flush()
    db.commit()
    assert db.get(AtcCode, "A10BA02").parent_code == "A10BA"


def test_audit_event_is_append_only(db):
    db.add(AuditEvent(actor_type=ActorType.system, actor="test", action="probe"))
    db.commit()
    with pytest.raises(DBAPIError, match="append-only"):
        db.execute(text("UPDATE audit_event SET action = 'tampered'"))
    db.rollback()
    with pytest.raises(DBAPIError, match="append-only"):
        db.execute(text("DELETE FROM audit_event"))
    db.rollback()


def test_interaction_pair_must_be_ordered(db):
    from app.models import Interaction
    from app.models.enums import Severity

    a = _medicine(db)
    b = Medicine(
        generic_name="warfarin",
        technology_type=TechnologyType.small_molecule,
        legal_status=LegalStatus.rx,
    )
    db.add(b)
    ref = Reference(
        kind=ReferenceKind.regulator_label,
        title="t",
        url="https://example.org",
        accessed_on=date(2026, 12, 1),
    )
    db.add(ref)
    db.flush()
    lo, hi = sorted([a.id, b.id])
    db.add(
        Interaction(
            medicine_a_id=hi,
            medicine_b_id=lo,
            severity=Severity.major,
            effect={"en": "x"},
            reference_id=ref.id,
            verified_on=date(2026, 12, 1),
        )
    )
    with pytest.raises(IntegrityError):
        db.flush()
    db.rollback()


def test_vector_column_accepts_1024_dims(db):
    from app.models import EmbeddingChunk

    db.add(
        EmbeddingChunk(
            entity_type="medicine",
            entity_id=uuid.uuid4(),
            lang="en",
            content="x",
            embedding=[0.0] * 1024,
        )
    )
    db.commit()
