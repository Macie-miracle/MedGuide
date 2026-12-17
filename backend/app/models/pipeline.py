"""Area 3: sources, agent runs, digest items, review queue, trends, audit log."""

import uuid
from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPk, pg_enum
from app.models.enums import (
    ActorType,
    ClaimType,
    Confidence,
    EventType,
    FetchMethod,
    NewsStatus,
    ReviewReason,
    ReviewStatus,
    RunKind,
    RunStatus,
    SourceKind,
    SourceTrust,
    TrendPeriod,
)


class Source(Base, UUIDPk, Timestamps):
    __tablename__ = "source"

    name: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    kind: Mapped[SourceKind] = mapped_column(pg_enum(SourceKind), nullable=False)
    method: Mapped[FetchMethod] = mapped_column(pg_enum(FetchMethod), nullable=False)
    url: Mapped[str] = mapped_column(Text, nullable=False)
    region: Mapped[str | None] = mapped_column(String(8))
    trust: Mapped[SourceTrust] = mapped_column(pg_enum(SourceTrust), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    robots_checked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    terms_note: Mapped[str | None] = mapped_column(Text)
    last_fetched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)

    @property
    def approved(self) -> bool:
        """Only enabled sources whose robots.txt and terms an admin has checked are fetched."""
        return self.enabled and self.robots_checked


class PipelineRun(Base, UUIDPk, Timestamps):
    __tablename__ = "pipeline_run"

    kind: Mapped[RunKind] = mapped_column(pg_enum(RunKind), nullable=False)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[RunStatus] = mapped_column(
        pg_enum(RunStatus), nullable=False, default=RunStatus.running
    )
    stats: Mapped[dict | None] = mapped_column(JSONB)


class RawItem(Base, UUIDPk, Timestamps):
    __tablename__ = "raw_item"

    source_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("source.id"), index=True)
    run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("pipeline_run.id"), index=True)
    url: Mapped[str] = mapped_column(Text, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    title: Mapped[str | None] = mapped_column(Text)
    body: Mapped[str | None] = mapped_column(Text)
    published_hint: Mapped[date | None] = mapped_column(Date)
    s3_key: Mapped[str | None] = mapped_column(Text)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class NewsItem(Base, UUIDPk, Timestamps):
    __tablename__ = "news_item"

    raw_item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("raw_item.id"), unique=True)
    medicine_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("medicine.id"), index=True)
    manufacturer_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("manufacturer.id"), index=True
    )
    event_type: Mapped[EventType] = mapped_column(pg_enum(EventType), nullable=False)
    headline: Mapped[dict | None] = mapped_column(JSONB)
    drug_name: Mapped[str | None] = mapped_column(Text)
    brand_name: Mapped[str | None] = mapped_column(Text)
    atc_code: Mapped[str | None] = mapped_column(ForeignKey("atc_code.code"), index=True)
    region: Mapped[str | None] = mapped_column(String(8))
    event_date: Mapped[date | None] = mapped_column(Date)
    source_url: Mapped[str] = mapped_column(Text, nullable=False)
    confidence: Mapped[Confidence] = mapped_column(pg_enum(Confidence), nullable=False)
    claim_type: Mapped[ClaimType] = mapped_column(pg_enum(ClaimType), nullable=False)
    second_source_url: Mapped[str | None] = mapped_column(Text)
    summary_pro: Mapped[dict | None] = mapped_column(JSONB)
    summary_plain: Mapped[dict | None] = mapped_column(JSONB)
    is_urgent: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_sponsored: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    status: Mapped[NewsStatus] = mapped_column(
        pg_enum(NewsStatus), nullable=False, default=NewsStatus.new, index=True
    )
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)


class NewsItemIcd(Base):
    __tablename__ = "news_item_icd"

    news_item_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("news_item.id", ondelete="CASCADE"), primary_key=True
    )
    icd11_code: Mapped[str] = mapped_column(ForeignKey("icd11_entity.code"), primary_key=True)


class ReviewTask(Base, UUIDPk, Timestamps):
    __tablename__ = "review_task"

    entity_type: Mapped[str] = mapped_column(Text, nullable=False)
    entity_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    reason: Mapped[ReviewReason] = mapped_column(pg_enum(ReviewReason), nullable=False)
    proposed_change: Mapped[dict | None] = mapped_column(JSONB)
    assigned_to: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("app_user.id"))
    status: Mapped[ReviewStatus] = mapped_column(
        pg_enum(ReviewStatus), nullable=False, default=ReviewStatus.open, index=True
    )
    decision_note: Mapped[str | None] = mapped_column(Text)
    decided_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("app_user.id"))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class TrendReport(Base, UUIDPk, Timestamps):
    __tablename__ = "trend_report"
    __table_args__ = (UniqueConstraint("period", "period_start"),)

    period: Mapped[TrendPeriod] = mapped_column(pg_enum(TrendPeriod), nullable=False)
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    metrics: Mapped[dict] = mapped_column(JSONB, nullable=False)
    narrative: Mapped[dict | None] = mapped_column(JSONB)


class AuditEvent(Base):
    """Append-only. The app's DB role gets INSERT/SELECT only (see migration 0001)."""

    __tablename__ = "audit_event"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    actor_type: Mapped[ActorType] = mapped_column(pg_enum(ActorType), nullable=False)
    actor: Mapped[str] = mapped_column(Text, nullable=False)
    run_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("pipeline_run.id"), index=True)
    action: Mapped[str] = mapped_column(Text, nullable=False)
    entity_type: Mapped[str | None] = mapped_column(Text)
    entity_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    model: Mapped[str | None] = mapped_column(Text)
    prompt_version: Mapped[str | None] = mapped_column(Text)
    input_ref: Mapped[dict | None] = mapped_column(JSONB)
    output: Mapped[dict | None] = mapped_column(JSONB)
    at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )
