"""Area 2: diseases and treatments."""

import uuid
from datetime import date

from sqlalchemy import Column, Date, ForeignKey, String, Table, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPk, pg_enum
from app.models.enums import PatientType, Science, TherapyLine, TreatmentCategory, TreatmentGoal


class Disease(Base, UUIDPk, Timestamps):
    __tablename__ = "disease"

    icd11_code: Mapped[str] = mapped_column(ForeignKey("icd11_entity.code"), unique=True)
    name: Mapped[dict] = mapped_column(JSONB, nullable=False)
    overview: Mapped[dict | None] = mapped_column(JSONB)
    healing_stages: Mapped[dict | None] = mapped_column(JSONB)
    recovery_factors: Mapped[dict | None] = mapped_column(JSONB)


class TreatmentMethod(Base, UUIDPk, Timestamps):
    __tablename__ = "treatment_method"

    category: Mapped[TreatmentCategory] = mapped_column(pg_enum(TreatmentCategory), nullable=False)
    name: Mapped[dict] = mapped_column(JSONB, nullable=False)
    description: Mapped[dict | None] = mapped_column(JSONB)


class DiseaseTreatment(Base, Timestamps):
    __tablename__ = "disease_treatment"

    disease_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("disease.id", ondelete="CASCADE"), primary_key=True
    )
    treatment_method_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("treatment_method.id"), primary_key=True
    )
    goal: Mapped[TreatmentGoal] = mapped_column(pg_enum(TreatmentGoal), primary_key=True)
    notes: Mapped[dict | None] = mapped_column(JSONB)
    reference_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("reference.id"), nullable=False)
    verified_on: Mapped[date] = mapped_column(Date, nullable=False)


class DiseaseDrugClass(Base):
    __tablename__ = "disease_drug_class"

    disease_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("disease.id", ondelete="CASCADE"), primary_key=True
    )
    atc_code: Mapped[str] = mapped_column(ForeignKey("atc_code.code"), primary_key=True)
    line: Mapped[TherapyLine | None] = mapped_column(pg_enum(TherapyLine))


patient_guide_disease = Table(
    "patient_guide_disease",
    Base.metadata,
    Column(
        "patient_guide_id", ForeignKey("patient_guide.id", ondelete="CASCADE"), primary_key=True
    ),
    Column("disease_id", ForeignKey("disease.id", ondelete="CASCADE"), primary_key=True),
)


class PatientGuide(Base, UUIDPk, Timestamps):
    __tablename__ = "patient_guide"

    patient_type: Mapped[PatientType] = mapped_column(pg_enum(PatientType), nullable=False)
    title: Mapped[dict] = mapped_column(JSONB, nullable=False)
    body: Mapped[dict] = mapped_column(JSONB, nullable=False)
    reference_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("reference.id"), nullable=False)
    verified_on: Mapped[date] = mapped_column(Date, nullable=False)


class ReferenceTopic(Base, UUIDPk, Timestamps):
    __tablename__ = "reference_topic"

    science: Mapped[Science] = mapped_column(pg_enum(Science), nullable=False)
    slug: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    title: Mapped[dict] = mapped_column(JSONB, nullable=False)
    body: Mapped[dict] = mapped_column(JSONB, nullable=False)
    reference_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("reference.id"))
    summary: Mapped[str | None] = mapped_column(Text)
