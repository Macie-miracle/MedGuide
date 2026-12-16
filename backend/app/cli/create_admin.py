"""Create the first admin: python -m app.cli.create_admin --email you@example.org

The password is read from the MEDIGUIDE_ADMIN_PASSWORD environment variable or prompted.
"""

import argparse
import getpass
import os

from email_validator import EmailNotValidError, validate_email
from sqlalchemy import select

from app.core import audit
from app.core.db import SessionLocal
from app.core.security import hash_password
from app.models import AppUser
from app.models.enums import ActorType, Mode, Role


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--email", required=True)
    args = parser.parse_args()
    try:
        email = validate_email(args.email, check_deliverability=False).normalized
    except EmailNotValidError as exc:
        raise SystemExit(f"Invalid email: {exc}") from None
    password = os.environ.get("MEDIGUIDE_ADMIN_PASSWORD") or getpass.getpass("Password: ")
    if len(password) < 12:
        raise SystemExit("Admin password must be at least 12 characters")
    with SessionLocal() as db:
        if db.scalar(select(AppUser).where(AppUser.email == email)):
            raise SystemExit("User already exists")
        user = AppUser(
            email=email,
            password_hash=hash_password(password),
            role=Role.admin,
            professional_verified=True,
            default_mode=Mode.professional,
        )
        db.add(user)
        db.flush()
        audit.record(
            db,
            actor_type=ActorType.system,
            actor="cli",
            action="user.create_admin",
            entity_type="app_user",
            entity_id=user.id,
        )
        db.commit()
        print(f"Admin created: {user.id}")


if __name__ == "__main__":
    main()
