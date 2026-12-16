import uuid
from datetime import date

from pydantic import BaseModel, Field, field_validator

from app.models.enums import (
    DosageForm,
    LegalStatus,
    Population,
    Route,
    Severity,
    StatementKind,
    TechnologyType,
)


def _has_english(v: dict) -> dict:
    if not isinstance(v, dict) or not v.get("en"):
        raise ValueError("text must include an English ('en') value")
    unknown = set(v) - {"en", "km"}
    if unknown:
        raise ValueError(f"unsupported language keys: {sorted(unknown)}")
    return v


class ProductIn(BaseModel):
    dosage_form: DosageForm
    strength: str = Field(min_length=1, max_length=100)
    route: Route


class IndicationIn(BaseModel):
    icd11_code: str
    text: dict | None = None
    reference_id: uuid.UUID
    verified_on: date


class StatementIn(BaseModel):
    kind: StatementKind
    population: Population | None = None
    severity: Severity | None = None
    text: dict
    reference_id: uuid.UUID
    verified_on: date

    _check_text = field_validator("text")(_has_english)


class MedicineIn(BaseModel):
    """A full proposed record. Every clinical item carries a source and a verified date."""

    generic_name: str = Field(min_length=2, max_length=200)
    drug_class: str | None = None
    mechanism_of_action: dict | None = None
    chemical_family: str | None = None
    technology_type: TechnologyType
    legal_status: LegalStatus
    who_essential: bool = False
    atc_codes: list[str] = Field(default_factory=list)
    products: list[ProductIn] = Field(default_factory=list)
    indications: list[IndicationIn] = Field(default_factory=list)
    statements: list[StatementIn] = Field(default_factory=list)
    change_note: str | None = Field(default=None, max_length=1000)

    @field_validator("generic_name")
    @classmethod
    def _lower(cls, v: str) -> str:
        return v.strip().lower()

    @field_validator("mechanism_of_action")
    @classmethod
    def _moa(cls, v: dict | None) -> dict | None:
        return None if v is None else _has_english(v)


class InteractionCheckIn(BaseModel):
    medicine_ids: list[uuid.UUID] = Field(min_length=2, max_length=20)


class ReviewDecisionIn(BaseModel):
    note: str | None = Field(default=None, max_length=2000)
