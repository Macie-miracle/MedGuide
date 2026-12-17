"""Area 4: users, subscriptions, notifications, consent, pharmacy stock."""

import uuid
from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    false,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, CITEXT
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPk, pg_enum
from app.models.enums import (
    Channel,
    ConsentKind,
    Mode,
    MovementReason,
    NotificationStatus,
    PharmacyRole,
    Platform,
    Role,
    SubscriptionTarget,
)


class AppUser(Base, UUIDPk, Timestamps):
    __tablename__ = "app_user"

    email: Mapped[str] = mapped_column(CITEXT, nullable=False, unique=True)
    password_hash: Mapped[str | None] = mapped_column(Text)  # null for OAuth-only accounts
    full_name: Mapped[str | None] = mapped_column(Text)
    role: Mapped[Role] = mapped_column(pg_enum(Role), nullable=False, default=Role.public)
    professional_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    locale: Mapped[str] = mapped_column(String(2), nullable=False, default="en")
    default_mode: Mapped[Mode] = mapped_column(pg_enum(Mode), nullable=False, default=Mode.public)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class Subscription(Base, UUIDPk, Timestamps):
    __tablename__ = "subscription"
    __table_args__ = (UniqueConstraint("user_id", "target", "target_value"),)

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("app_user.id", ondelete="CASCADE"), index=True
    )
    target: Mapped[SubscriptionTarget] = mapped_column(pg_enum(SubscriptionTarget), nullable=False)
    target_value: Mapped[str] = mapped_column(Text, nullable=False)
    channels: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False, default=list)
    urgent_only: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class DeviceToken(Base, UUIDPk, Timestamps):
    __tablename__ = "device_token"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("app_user.id", ondelete="CASCADE"), index=True
    )
    token: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    platform: Mapped[Platform] = mapped_column(pg_enum(Platform), nullable=False)


class Notification(Base, UUIDPk, Timestamps):
    __tablename__ = "notification"
    # One notification per user, item and channel, so re-running fan-out is safe.
    __table_args__ = (UniqueConstraint("user_id", "news_item_id", "channel"),)

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("app_user.id", ondelete="CASCADE"), index=True
    )
    news_item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("news_item.id"), index=True)
    channel: Mapped[Channel] = mapped_column(pg_enum(Channel), nullable=False)
    queued_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[NotificationStatus] = mapped_column(
        pg_enum(NotificationStatus), nullable=False, default=NotificationStatus.queued, index=True
    )
    is_urgent: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Consent(Base, UUIDPk, Timestamps):
    __tablename__ = "consent"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("app_user.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[ConsentKind] = mapped_column(pg_enum(ConsentKind), nullable=False)
    granted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Pharmacy(Base, UUIDPk, Timestamps):
    __tablename__ = "pharmacy"

    name: Mapped[str] = mapped_column(Text, nullable=False)
    licence_no: Mapped[str | None] = mapped_column(Text, unique=True)
    address: Mapped[str | None] = mapped_column(Text)


class PharmacyMember(Base, Timestamps):
    __tablename__ = "pharmacy_member"

    pharmacy_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("pharmacy.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("app_user.id", ondelete="CASCADE"), primary_key=True
    )
    role: Mapped[PharmacyRole] = mapped_column(pg_enum(PharmacyRole), nullable=False)


class StockBatch(Base, UUIDPk, Timestamps):
    __tablename__ = "stock_batch"
    __table_args__ = (
        UniqueConstraint("pharmacy_id", "product_id", "batch_no"),
        CheckConstraint("quantity >= 0", name="quantity_non_negative"),
    )

    pharmacy_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("pharmacy.id"), index=True)
    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("product.id"), index=True)
    batch_no: Mapped[str] = mapped_column(Text, nullable=False)
    expiry_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class StockMovement(Base, UUIDPk, Timestamps):
    __tablename__ = "stock_movement"

    batch_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("stock_batch.id"), index=True)
    qty_delta: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[MovementReason] = mapped_column(pg_enum(MovementReason), nullable=False)
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("app_user.id"))


class StockThreshold(Base, Timestamps):
    __tablename__ = "stock_threshold"

    pharmacy_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("pharmacy.id", ondelete="CASCADE"), primary_key=True
    )
    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("product.id"), primary_key=True)
    min_quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    near_expiry_days: Mapped[int] = mapped_column(Integer, nullable=False, default=90)
