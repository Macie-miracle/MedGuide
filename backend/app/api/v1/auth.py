import uuid

import jwt
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import audit
from app.core.db import get_db
from app.core.deps import UNAUTHORIZED, get_current_user, require_roles
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.models import AppUser
from app.models.enums import ActorType, Mode, Role
from app.schemas.auth import (
    LoginIn,
    MeUpdate,
    RefreshIn,
    RegisterIn,
    RoleUpdate,
    TokenPair,
    UserOut,
)

router = APIRouter()


def _pair(user: AppUser) -> TokenPair:
    return TokenPair(
        access_token=create_access_token(user.id, user.role.value),
        refresh_token=create_refresh_token(user.id, user.role.value),
    )


@router.post("/auth/register", response_model=TokenPair, status_code=201, tags=["auth"])
def register(body: RegisterIn, db: Session = Depends(get_db)) -> TokenPair:
    if db.scalar(select(AppUser).where(AppUser.email == body.email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered")
    # Self-registration is always Public; higher roles are granted by an admin.
    user = AppUser(
        email=body.email,
        password_hash=hash_password(body.password),
        full_name=body.full_name,
        locale=body.locale,
        role=Role.public,
        default_mode=Mode.public,
    )
    db.add(user)
    db.flush()
    audit.record(
        db,
        actor_type=ActorType.user,
        actor=str(user.id),
        action="user.register",
        entity_type="app_user",
        entity_id=user.id,
    )
    db.commit()
    return _pair(user)


@router.post("/auth/login", response_model=TokenPair, tags=["auth"])
def login(body: LoginIn, db: Session = Depends(get_db)) -> TokenPair:
    user = db.scalar(select(AppUser).where(AppUser.email == body.email))
    if (
        user is None
        or not user.is_active
        or not user.password_hash
        or not verify_password(body.password, user.password_hash)
    ):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")
    return _pair(user)


@router.post("/auth/refresh", response_model=TokenPair, tags=["auth"])
def refresh(body: RefreshIn, db: Session = Depends(get_db)) -> TokenPair:
    try:
        payload = decode_token(body.refresh_token, "refresh")
        user = db.get(AppUser, uuid.UUID(payload["sub"]))
    except (jwt.PyJWTError, KeyError, ValueError):
        raise UNAUTHORIZED from None
    if user is None or not user.is_active:
        raise UNAUTHORIZED
    # Role is re-read from the database, so a role change takes effect on next refresh.
    return _pair(user)


@router.get("/me", response_model=UserOut, tags=["me"])
def me(user: AppUser = Depends(get_current_user)) -> AppUser:
    return user


@router.patch("/me", response_model=UserOut, tags=["me"])
def update_me(
    body: MeUpdate, user: AppUser = Depends(get_current_user), db: Session = Depends(get_db)
) -> AppUser:
    if body.default_mode == Mode.professional and user.role == Role.public:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "Professional mode needs a verified professional account"
        )
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(user, field, value)
    db.commit()
    return user


@router.get("/users", response_model=list[UserOut], tags=["admin"])
def list_users(
    _: AppUser = Depends(require_roles(Role.admin)), db: Session = Depends(get_db)
) -> list[AppUser]:
    return list(db.scalars(select(AppUser).order_by(AppUser.created_at)))


@router.patch("/users/{user_id}/role", response_model=UserOut, tags=["admin"])
def set_role(
    user_id: uuid.UUID,
    body: RoleUpdate,
    admin: AppUser = Depends(require_roles(Role.admin)),
    db: Session = Depends(get_db),
) -> AppUser:
    user = db.get(AppUser, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    before = {"role": user.role.value, "professional_verified": user.professional_verified}
    user.role = body.role
    if body.professional_verified is not None:
        user.professional_verified = body.professional_verified
    if user.role == Role.public:
        user.default_mode = Mode.public
    audit.record(
        db,
        actor_type=ActorType.user,
        actor=str(admin.id),
        action="user.set_role",
        entity_type="app_user",
        entity_id=user.id,
        input_ref=before,
        output={"role": user.role.value, "professional_verified": user.professional_verified},
    )
    db.commit()
    return user
