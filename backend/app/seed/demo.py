"""Load a demo dataset for the web and mobile apps. Development only.

python -m app.seed.demo

It publishes the starter catalogue without review, approves the synthetic sources, runs one
offline daily pipeline (fixture pages and the deterministic fake LLM), builds the assistant
index and creates one demo account per role. It refuses to run when MEDIGUIDE_ENV is
"production". Demo passwords are printed once; never use these accounts outside a laptop.
"""

import sys

from sqlalchemy import select

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.core.security import hash_password
from app.models import AppUser
from app.models.enums import Mode, Role, RunKind

DEMO_PASSWORD = "demo-password-123"
DEMO_USERS = [
    ("admin@demo.mediguide", Role.admin, Mode.professional, True),
    ("reviewer@demo.mediguide", Role.pharmacist_reviewer, Mode.professional, True),
    ("pro@demo.mediguide", Role.professional, Mode.professional, True),
    ("public@demo.mediguide", Role.public, Mode.public, False),
]


def main() -> int:
    if get_settings().env == "production":
        print("refusing to load demo data in production", file=sys.stderr)
        return 2

    from app.agents.fake import FakeLLM
    from app.assistant.index import reindex
    from app.pipeline.fetchers import make_http_client
    from app.pipeline.fixtures import fixture_transport
    from app.pipeline.runner import run_pipeline
    from app.seed import load as seed
    from app.seed import sources as seed_sources

    with SessionLocal() as db:
        print("catalogue:", seed.run(db, publish=True))
        db.commit()
        seed_sources.run(db, approve=True)
        for email, role, mode, verified in DEMO_USERS:
            if db.scalar(select(AppUser).where(AppUser.email == email)) is None:
                db.add(
                    AppUser(
                        email=email,
                        password_hash=hash_password(DEMO_PASSWORD),
                        role=role,
                        default_mode=mode,
                        professional_verified=verified,
                    )
                )
        db.commit()

    with make_http_client(fixture_transport()) as http:
        run = run_pipeline(RunKind.daily, llm=FakeLLM(), http=http, triggered_by="demo")
    print("pipeline run:", run.status.value)

    with SessionLocal() as db:
        print("assistant index:", dict(reindex(db)))
        db.commit()

    print(f"demo accounts (password {DEMO_PASSWORD!r}):")
    for email, role, *_ in DEMO_USERS:
        print(f"  {role.value:<20} {email}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
