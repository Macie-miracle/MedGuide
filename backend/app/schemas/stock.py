import uuid
from datetime import date
from typing import Literal

from pydantic import BaseModel, EmailStr, Field

from app.models.enums import PharmacyRole


class PharmacyIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    licence_no: str | None = Field(default=None, max_length=100)
    address: str | None = Field(default=None, max_length=500)


class PharmacyPatch(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    licence_no: str | None = Field(default=None, max_length=100)
    address: str | None = Field(default=None, max_length=500)


class MemberIn(BaseModel):
    email: EmailStr
    role: PharmacyRole = PharmacyRole.staff


class ReceiveIn(BaseModel):
    product_id: uuid.UUID
    batch_no: str = Field(min_length=1, max_length=64)
    expiry_date: date
    quantity: int = Field(gt=0, le=1_000_000)


class DispenseIn(BaseModel):
    product_id: uuid.UUID
    quantity: int = Field(gt=0, le=1_000_000)


class AdjustIn(BaseModel):
    """A count correction (+/-), an expiry write-off or a return for a recall (both -)."""

    qty_delta: int = Field(ge=-1_000_000, le=1_000_000)
    reason: Literal["adjust", "expire", "recall_return"] = "adjust"


class ThresholdIn(BaseModel):
    min_quantity: int = Field(ge=0, le=1_000_000)
    near_expiry_days: int = Field(default=90, ge=1, le=730)
