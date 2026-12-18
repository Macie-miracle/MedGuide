"""Area 1: medicine catalog."""

import uuid
from datetime import date

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, Timestamps, UUIDPk, pg_enum
from app.models.enums import (
    DosageForm,
    LegalStatus,
    Population,
    RecordStatus,
    ReferenceKind,
    Route,
    Severity,
    StatementKind,
    TechnologyType,
)

EMBEDDING_DIMS = 1024


class AtcCode(Base, Timestamps):
    __tablename__ = "atc_code"
    __table_args__ = (CheckConstraint("level BETWEEN 1 AND 5", name="level_range"),)

    code: Mapped[str] = mapped_column(String(7), primary_key=True)
    level: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    parent_code: Mapped[str | None] = mapped_column(ForeignKey("atc_code.code"), index=True)
    name: Mapped[dict] = mapped_column(JSONB, nullable=False)


class Icd11Entity(Base, Timestamps):
    __tablename__ = "icd11_entity"

    code: Mapped[str] = mapped_column(String(32), primary_key=True)
    uri: Mapped[str | None] = mapped_column(Text)
    title: Mapped[dict] = mapped_column(JSONB, nullable=False)
    parent_code: Mapped[str | None] = mapped_column(String(32))


class Reference(Base, UUIDPk, Timestamps):
    __tablename__ = "reference"

    kind: Mapped[ReferenceKind] = mapped_column(pg_enum(ReferenceKind), nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    publisher: Mapped[str | None] = mapped_column(Text)
    url: Mapped[str] = mapped_column(Text, nullable=False)
    published_on: Mapped[date | None] = mapped_column(Date)
    accessed_on: Mapped[date] = mapped_column(Date, nullable=False)


class Manufacturer(Base, UUIDPk, Timestamps):
    __tablename__ = "manufacturer"

    name: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    country: Mapped[str | None] = mapped_column(String(2))
    website: Mapped[str | None] = mapped_column(Text)


class Medicine(Base, UUIDPk, Timestamps):
    __tablename__ = "medicine"
    __table_args__ = (
        Index(
            "ix_medicine_generic_name_trgm",
            "generic_name",
            postgresql_using="gin",
            postgresql_ops={"generic_name": "gin_trgm_ops"},
        ),
    )

    generic_name: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    drug_class: Mapped[str | None] = mapped_column(Text)
    mechanism_of_action: Mapped[dict | None] = mapped_column(JSONB)
    chemical_family: Mapped[str | None] = mapped_column(Text)
    technology_type: Mapped[TechnologyType] = mapped_column(pg_enum(TechnologyType), nullable=False)
    legal_status: Mapped[LegalStatus] = mapped_column(pg_enum(LegalStatus), nullable=False)
    who_essential: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    status: Mapped[RecordStatus] = mapped_column(
        pg_enum(RecordStatus), nullable=False, default=RecordStatus.draft
    )
    current_version: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_verified_on: Mapped[date | None] = mapped_column(Date)

    atc_links: Mapped[list["MedicineAtc"]] = relationship(back_populates="medicine")
    brands: Mapped[list["Brand"]] = relationship(back_populates="medicine")
    statements: Mapped[list["ClinicalStatement"]] = relationship(back_populates="medicine")


class MedicineAtc(Base):
    __tablename__ = "medicine_atc"

    medicine_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("medicine.id", ondelete="CASCADE"), primary_key=True
    )
    atc_code: Mapped[str] = mapped_column(ForeignKey("atc_code.code"), primary_key=True)

    medicine: Mapped[Medicine] = relationship(back_populates="atc_links")


class Brand(Base, UUIDPk, Timestamps):
    __tablename__ = "brand"
    __table_args__ = (
        UniqueConstraint("brand_name", "manufacturer_id", "country"),
        Index(
            "ix_brand_brand_name_trgm",
            "brand_name",
            postgresql_using="gin",
            postgresql_ops={"brand_name": "gin_trgm_ops"},
        ),
    )

    medicine_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("medicine.id"), index=True)
    manufacturer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("manufacturer.id"), index=True)
    brand_name: Mapped[str] = mapped_column(Text, nullable=False)
    country: Mapped[str | None] = mapped_column(String(2))
    registration_no: Mapped[str | None] = mapped_column(Text)
    is_sponsored: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    medicine: Mapped[Medicine] = relationship(back_populates="brands")


class Product(Base, UUIDPk, Timestamps):
    __tablename__ = "product"

    medicine_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("medicine.id"), index=True)
    brand_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("brand.id"), index=True)
    dosage_form: Mapped[DosageForm] = mapped_column(pg_enum(DosageForm), nullable=False)
    strength: Mapped[str] = mapped_column(Text, nullable=False)
    route: Mapped[Route] = mapped_column(pg_enum(Route), nullable=False)


class Indication(Base, UUIDPk, Timestamps):
    __tablename__ = "indication"

    medicine_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("medicine.id"), index=True)
    icd11_code: Mapped[str] = mapped_column(ForeignKey("icd11_entity.code"), index=True)
    text: Mapped[dict | None] = mapped_column(JSONB)
    reference_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("reference.id"), nullable=False)
    verified_on: Mapped[date] = mapped_column(Date, nullable=False)


class ClinicalStatement(Base, UUIDPk, Timestamps):
    """Any clinical fact about a medicine. Source and verified date are mandatory."""

    __tablename__ = "clinical_statement"

    medicine_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("medicine.id"), index=True)
    kind: Mapped[StatementKind] = mapped_column(pg_enum(StatementKind), nullable=False)
    population: Mapped[Population | None] = mapped_column(pg_enum(Population))
    severity: Mapped[Severity | None] = mapped_column(pg_enum(Severity))
    text: Mapped[dict] = mapped_column(JSONB, nullable=False)
    reference_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("reference.id"), nullable=False)
    verified_on: Mapped[date] = mapped_column(Date, nullable=False)

    medicine: Mapped[Medicine] = relationship(back_populates="statements")


class Interaction(Base, UUIDPk, Timestamps):
    __tablename__ = "interaction"
    __table_args__ = (
        CheckConstraint("medicine_a_id < medicine_b_id", name="ordered_pair"),
        UniqueConstraint("medicine_a_id", "medicine_b_id"),
    )

    medicine_a_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("medicine.id"), index=True)
    medicine_b_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("medicine.id"), index=True)
    severity: Mapped[Severity] = mapped_column(pg_enum(Severity), nullable=False)
    effect: Mapped[dict] = mapped_column(JSONB, nullable=False)
    management: Mapped[dict | None] = mapped_column(JSONB)
    reference_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("reference.id"), nullable=False)
    verified_on: Mapped[date] = mapped_column(Date, nullable=False)


class MedicineVersion(Base, UUIDPk, Timestamps):
    __tablename__ = "medicine_version"
    __table_args__ = (UniqueConstraint("medicine_id", "version_no"),)

    medicine_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("medicine.id"), index=True)
    version_no: Mapped[int] = mapped_column(Integer, nullable=False)
    snapshot: Mapped[dict] = mapped_column(JSONB, nullable=False)
    diff: Mapped[dict | None] = mapped_column(JSONB)
    changed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("app_user.id"))
    review_task_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("review_task.id"))


class EmbeddingChunk(Base, UUIDPk, Timestamps):
    __tablename__ = "embedding_chunk"
    __table_args__ = (
        Index(
            "ix_embedding_chunk_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
        UniqueConstraint("entity_type", "entity_id", "lang", "chunk_key"),
    )

    entity_type: Mapped[str] = mapped_column(Text, nullable=False)
    entity_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    lang: Mapped[str] = mapped_column(String(2), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIMS), nullable=False)
    # Step 5: what the assistant needs to cite a chunk and to keep Public mode safe.
    chunk_key: Mapped[str] = mapped_column(Text, nullable=False, server_default="main")
    title: Mapped[str | None] = mapped_column(Text)
    citation: Mapped[dict | None] = mapped_column(JSONB)
    audience: Mapped[str] = mapped_column(String(16), nullable=False, server_default="all")
    content_hash: Mapped[str | None] = mapped_column(String(64))
    embedding_model: Mapped[str | None] = mapped_column(Text)
