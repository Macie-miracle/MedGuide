from pydantic import BaseModel, Field, field_validator

from app.models.enums import Channel, Platform, SubscriptionTarget


class SubscriptionIn(BaseModel):
    target: SubscriptionTarget
    target_value: str = Field(min_length=1, max_length=200)
    channels: list[Channel] = Field(default_factory=lambda: [Channel.in_app, Channel.push])
    urgent_only: bool = False

    @field_validator("channels")
    @classmethod
    def at_least_one(cls, v: list[Channel]) -> list[Channel]:
        if not v:
            raise ValueError("Choose at least one channel")
        return list(dict.fromkeys(v))


class SubscriptionPatch(BaseModel):
    channels: list[Channel] | None = None
    urgent_only: bool | None = None

    @field_validator("channels")
    @classmethod
    def at_least_one(cls, v: list[Channel] | None) -> list[Channel] | None:
        if v is not None and not v:
            raise ValueError("Choose at least one channel")
        return list(dict.fromkeys(v)) if v else v


class DeviceIn(BaseModel):
    token: str = Field(min_length=10, max_length=4096)
    platform: Platform
