"""Professional vs Public mode. Public mode is forced for anonymous and Public-role users."""

from fastapi import Depends, Query

from app.core.deps import get_current_user_optional
from app.models import AppUser
from app.models.enums import Mode, Role


def get_mode(
    mode: Mode | None = Query(default=None, description="professional or public"),
    user: AppUser | None = Depends(get_current_user_optional),
) -> Mode:
    if user is None or user.role == Role.public:
        return Mode.public
    return mode or user.default_mode
