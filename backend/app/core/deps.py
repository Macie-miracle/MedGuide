import uuid
from collections.abc import Callable

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.security import decode_token
from app.models import AppUser
from app.models.enums import Role

bearer = HTTPBearer(auto_error=False)

UNAUTHORIZED = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Not authenticated",
    headers={"WWW-Authenticate": "Bearer"},
)


def get_current_user_optional(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> AppUser | None:
    """Public endpoints accept anonymous callers; a bad token is still rejected."""
    if creds is None:
        return None
    try:
        payload = decode_token(creds.credentials, "access")
        user = db.get(AppUser, uuid.UUID(payload["sub"]))
    except (jwt.PyJWTError, KeyError, ValueError):
        raise UNAUTHORIZED from None
    if user is None or not user.is_active:
        raise UNAUTHORIZED
    return user


def get_current_user(user: AppUser | None = Depends(get_current_user_optional)) -> AppUser:
    if user is None:
        raise UNAUTHORIZED
    return user


def require_roles(*roles: Role) -> Callable[[AppUser], AppUser]:
    """Dependency factory: `Depends(require_roles(Role.admin))`. Admin always passes."""

    allowed = set(roles) | {Role.admin}

    def checker(user: AppUser = Depends(get_current_user)) -> AppUser:
        if user.role not in allowed:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Insufficient role")
        return user

    return checker
