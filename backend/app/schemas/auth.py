import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.models.enums import Mode, Role


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)
    full_name: str | None = Field(default=None, max_length=200)
    locale: Literal["en", "km"] = "en"


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class RefreshIn(BaseModel):
    refresh_token: str


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: EmailStr
    full_name: str | None
    role: Role
    professional_verified: bool
    locale: str
    default_mode: Mode


class MeUpdate(BaseModel):
    full_name: str | None = Field(default=None, max_length=200)
    locale: Literal["en", "km"] | None = None
    default_mode: Mode | None = None


class RoleUpdate(BaseModel):
    role: Role
    professional_verified: bool | None = None
