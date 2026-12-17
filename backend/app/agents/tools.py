"""Tool implementations the agents can call. Read-only queries against the catalogue."""

import json
from collections.abc import Callable

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models import Brand, Icd11Entity, Indication, Medicine, MedicineAtc

ToolHandler = Callable[[str, dict], dict]


def lookup_medicine(db: Session, name: str) -> dict:
    q = (name or "").strip().lower()
    if not q:
        return {"matches": []}
    brand_ids = select(Brand.medicine_id).where(func.lower(Brand.brand_name) == q)
    stmt = (
        select(Medicine)
        .where(
            or_(
                func.lower(Medicine.generic_name) == q,
                Medicine.id.in_(brand_ids),
                func.similarity(Medicine.generic_name, q) > 0.45,
            )
        )
        .order_by(func.similarity(Medicine.generic_name, q).desc())
        .limit(5)
    )
    matches = []
    for m in db.scalars(stmt):
        atc = db.scalars(select(MedicineAtc.atc_code).where(MedicineAtc.medicine_id == m.id))
        icd = db.scalars(
            select(Indication.icd11_code).where(Indication.medicine_id == m.id).distinct()
        )
        brands = db.scalars(select(Brand.brand_name).where(Brand.medicine_id == m.id))
        matches.append(
            {
                "id": str(m.id),
                "generic_name": m.generic_name,
                "brand_names": sorted(brands),
                "atc_codes": sorted(atc),
                "indication_icd11_codes": sorted(icd),
            }
        )
    return {"matches": matches}


def lookup_icd11(db: Session, query: str) -> dict:
    q = (query or "").strip()
    if not q:
        return {"matches": []}
    stmt = (
        select(Icd11Entity)
        .where(Icd11Entity.title["en"].astext.ilike(f"%{q}%"))
        .order_by(Icd11Entity.code)
        .limit(5)
    )
    return {"matches": [{"code": e.code, "title": e.title.get("en")} for e in db.scalars(stmt)]}


def make_handler(db: Session) -> ToolHandler:
    def handle(name: str, args: dict) -> dict:
        if name == "lookup_medicine":
            return lookup_medicine(db, args.get("name", ""))
        if name == "lookup_icd11":
            return lookup_icd11(db, args.get("query", ""))
        return {"error": f"unknown tool {name}"}

    return handle


def dumps(result: dict) -> str:
    return json.dumps(result, ensure_ascii=False)
