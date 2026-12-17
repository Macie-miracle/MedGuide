from pydantic import BaseModel, Field, HttpUrl

from app.models.enums import FetchMethod, RunKind, SourceKind, SourceTrust


class SourceIn(BaseModel):
    name: str = Field(min_length=3, max_length=200)
    kind: SourceKind
    method: FetchMethod
    url: HttpUrl
    region: str | None = Field(default=None, max_length=8)
    trust: SourceTrust
    terms_note: str | None = None


class SourcePatch(BaseModel):
    name: str | None = Field(default=None, min_length=3, max_length=200)
    url: HttpUrl | None = None
    region: str | None = Field(default=None, max_length=8)
    trust: SourceTrust | None = None
    enabled: bool | None = None
    robots_checked: bool | None = None
    terms_note: str | None = None


class RunIn(BaseModel):
    kind: RunKind = RunKind.daily


class NewsEditIn(BaseModel):
    """Optional reviewer edits applied when approving a digest item."""

    headline: dict[str, str] | None = None
    summary_pro: dict[str, str] | None = None
    summary_plain: dict[str, str] | None = None
