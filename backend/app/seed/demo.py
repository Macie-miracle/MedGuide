"""Load a demo dataset for the web and mobile apps. Development only.

python -m app.seed.demo

It publishes the starter catalogue without review, approves the synthetic sources, runs one
offline daily pipeline (fixture pages and the deterministic fake LLM), builds the assistant
index, creates one demo account per role and a demo pharmacy with stock (owner: the
professional account, staff: the reviewer). It refuses to run when MEDIGUIDE_ENV is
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


DEMO_STOCK = [  # generic name, batch, days to expiry, quantity
    ("metformin", "MF-2401", 25, 40),
    ("metformin", "MF-2409", 300, 120),
    ("amlodipine", "AM-118", 200, 12),
    ("amoxicillin", "AX-551", -5, 30),
    ("amoxicillin", "AX-602", 420, 60),
    ("paracetamol", "PC-900", 500, 300),
]


def demo_pharmacy(db) -> str:
    """Stock that shows every flag: near expiry, expired, low stock and a recall."""
    from datetime import timedelta

    from app.models import Medicine, Pharmacy, PharmacyMember, Product, StockThreshold
    from app.models.enums import PharmacyRole
    from app.services import stock

    if db.scalar(select(Pharmacy).where(Pharmacy.name == "MediGuide Demo Pharmacy")):
        return "already loaded"
    owner = db.scalar(select(AppUser).where(AppUser.email == "pro@demo.mediguide"))
    staff = db.scalar(select(AppUser).where(AppUser.email == "reviewer@demo.mediguide"))
    ph = Pharmacy(name="MediGuide Demo Pharmacy", address="Phnom Penh (demo)")
    db.add(ph)
    db.flush()
    db.add(PharmacyMember(pharmacy_id=ph.id, user_id=owner.id, role=PharmacyRole.owner))
    db.add(PharmacyMember(pharmacy_id=ph.id, user_id=staff.id, role=PharmacyRole.staff))
    today = stock.today()
    for name, batch_no, days, qty in DEMO_STOCK:
        product = db.scalar(
            select(Product)
            .join(Medicine, Medicine.id == Product.medicine_id)
            .where(Medicine.generic_name == name)
            .order_by(Product.strength)
        )
        if product is None:
            continue
        expiry = today + timedelta(days=days)
        if days < 0:  # receive() refuses expired stock, so back-date this one
            b = stock.receive(
                db,
                ph.id,
                owner,
                product_id=product.id,
                batch_no=batch_no,
                expiry_date=today,
                quantity=qty,
            )
            b.expiry_date = expiry
        else:
            stock.receive(
                db,
                ph.id,
                owner,
                product_id=product.id,
                batch_no=batch_no,
                expiry_date=expiry,
                quantity=qty,
            )
        if name == "amlodipine":
            db.merge(StockThreshold(pharmacy_id=ph.id, product_id=product.id, min_quantity=30))
    return f"{len(DEMO_STOCK)} batches"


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

    with SessionLocal() as db:
        print("demo pharmacy:", demo_pharmacy(db))
        db.commit()

    print(f"demo accounts (password {DEMO_PASSWORD!r}):")
    for email, role, *_ in DEMO_USERS:
        print(f"  {role.value:<20} {email}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
