"""Load the starter data set.

    python -m app.seed.load            # medicines load as drafts, each with an open review task
    python -m app.seed.load --publish  # development only: publish without review

The loader is idempotent: it skips anything that already exists.
"""

import argparse
import uuid
from datetime import date
from urllib.parse import quote_plus

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import audit
from app.core.db import SessionLocal
from app.models import (
    AtcCode,
    Brand,
    Disease,
    DiseaseDrugClass,
    DiseaseTreatment,
    Icd11Entity,
    Interaction,
    Manufacturer,
    Medicine,
    PatientGuide,
    Reference,
    ReferenceTopic,
    ReviewTask,
    TreatmentMethod,
    patient_guide_disease,
)
from app.models.enums import (
    ActorType,
    PatientType,
    ReferenceKind,
    ReviewReason,
    Science,
    Severity,
    TherapyLine,
    TreatmentCategory,
    TreatmentGoal,
)
from app.seed import atc as atc_data
from app.seed import diseases as dz
from app.seed.medicines import INTERACTIONS, MEDICINES
from app.services import medicine as medicine_service

SEED_DATE = date(2026, 12, 16)


def en(text: str | None) -> dict | None:
    return {"en": text} if text else None


def _get_or_create_ref(db: Session, *, kind: str, title: str, url: str, publisher: str | None):
    ref = db.scalar(select(Reference).where(Reference.url == url, Reference.title == title))
    if ref is None:
        ref = Reference(
            kind=ReferenceKind(kind),
            title=title,
            url=url,
            publisher=publisher,
            accessed_on=SEED_DATE,
        )
        db.add(ref)
        db.flush()
    return ref


def label_ref(db: Session, name: str) -> Reference:
    return _get_or_create_ref(
        db,
        kind="regulator_label",
        title=f"US FDA prescribing information: {name} (DailyMed)",
        url=f"https://dailymed.nlm.nih.gov/dailymed/search.cfm?query={quote_plus(name)}",
        publisher="US National Library of Medicine",
    )


def load_atc(db: Session) -> int:
    n = 0
    for code in sorted(atc_data.ATC_NAMES, key=len):
        if db.get(AtcCode, code) is None:
            db.add(
                AtcCode(
                    code=code,
                    level=atc_data.level(code),
                    parent_code=atc_data.parent(code),
                    name={"en": atc_data.ATC_NAMES[code]},
                )
            )
            n += 1
        db.flush()
    return n


def load_icd(db: Session) -> int:
    n = 0
    for code, title in dz.ICD11.items():
        if db.get(Icd11Entity, code) is None:
            db.add(Icd11Entity(code=code, title={"en": title}))
            n += 1
    db.flush()
    return n


def load_medicines(db: Session, publish: bool) -> int:
    n = 0
    for m in MEDICINES:
        if db.scalar(select(Medicine).where(Medicine.generic_name == m["generic_name"])):
            continue
        ref = label_ref(db, m["generic_name"])
        record = {
            "generic_name": m["generic_name"],
            "drug_class": m["drug_class"],
            "mechanism_of_action": en(m["mechanism_of_action"]),
            "chemical_family": m["chemical_family"],
            "technology_type": m["technology_type"],
            "legal_status": m["legal_status"],
            "who_essential": m["who_essential"],
            "atc_codes": sorted(m["atc_codes"]),
            "products": m["products"],
            "indications": [
                {
                    "icd11_code": code,
                    "text": en(text),
                    "reference_id": str(ref.id),
                    "verified_on": SEED_DATE.isoformat(),
                }
                for code, text in m["indications"]
            ],
            "statements": [
                {
                    "kind": kind,
                    "population": pop,
                    "severity": sev,
                    "text": {"en": text},
                    "reference_id": str(ref.id),
                    "verified_on": SEED_DATE.isoformat(),
                }
                for kind, pop, sev, text in m["statements"]
            ],
        }
        medicine_service.validate_references(db, record)
        med_id = uuid.uuid4()
        medicine_service.apply_record(
            db,
            medicine_id=med_id,
            data=record,
            actor_id=None,
            review_task_id=None,
            publish=publish,
        )
        for brand_name, maker in m["brands"]:
            mf = db.scalar(select(Manufacturer).where(Manufacturer.name == maker))
            if mf is None:
                mf = Manufacturer(name=maker)
                db.add(mf)
                db.flush()
            db.add(Brand(medicine_id=med_id, manufacturer_id=mf.id, brand_name=brand_name))
        if not publish:
            med = db.get(Medicine, med_id)
            db.add(
                ReviewTask(
                    entity_type=medicine_service.ENTITY,
                    entity_id=med_id,
                    reason=ReviewReason.clinical_change,
                    proposed_change={
                        "action": "publish",
                        "record": medicine_service.snapshot(db, med),
                        "diff": {},
                        "note": "Starter data: check every statement against the cited "
                        "label before publishing.",
                        "proposed_by": "seed",
                    },
                )
            )
        n += 1
    db.flush()
    return n


def load_interactions(db: Session) -> int:
    n = 0
    by_name = {m.generic_name: m for m in db.scalars(select(Medicine))}
    for a_name, b_name, sev, effect, management in INTERACTIONS:
        a, b = by_name[a_name], by_name[b_name]
        lo, hi = sorted([a, b], key=lambda m: m.id)
        exists = db.scalar(
            select(Interaction).where(
                Interaction.medicine_a_id == lo.id, Interaction.medicine_b_id == hi.id
            )
        )
        if exists:
            continue
        db.add(
            Interaction(
                medicine_a_id=lo.id,
                medicine_b_id=hi.id,
                severity=Severity(sev),
                effect=en(effect),
                management=en(management),
                reference_id=label_ref(db, a_name).id,
                verified_on=SEED_DATE,
            )
        )
        n += 1
    db.flush()
    return n


def load_treatments(db: Session) -> dict:
    refs = {
        key: _get_or_create_ref(
            db, kind=r["kind"], title=r["title"], url=r["url"], publisher=r["publisher"]
        )
        for key, r in dz.REFERENCES.items()
    }
    methods = {}
    for cat, name, desc in dz.TREATMENT_METHODS:
        tm = db.scalar(
            select(TreatmentMethod).where(TreatmentMethod.category == TreatmentCategory(cat))
        )
        if tm is None:
            tm = TreatmentMethod(
                category=TreatmentCategory(cat), name=en(name), description=en(desc)
            )
            db.add(tm)
            db.flush()
        methods[cat] = tm

    diseases = {}
    for code, d in dz.DISEASES.items():
        dis = db.scalar(select(Disease).where(Disease.icd11_code == code))
        if dis is None:
            dis = Disease(
                icd11_code=code,
                name={"en": dz.ICD11[code]},
                overview=en(d["overview"]),
                healing_stages=en(d["healing_stages"]),
                recovery_factors=en(d["recovery_factors"]),
            )
            db.add(dis)
            db.flush()
            for goal, cat, note in d["treatments"]:
                db.add(
                    DiseaseTreatment(
                        disease_id=dis.id,
                        treatment_method_id=methods[cat].id,
                        goal=TreatmentGoal(goal),
                        notes=en(note),
                        reference_id=refs[d["ref"]].id,
                        verified_on=SEED_DATE,
                    )
                )
            for atc_code, line in d["classes"]:
                db.add(
                    DiseaseDrugClass(disease_id=dis.id, atc_code=atc_code, line=TherapyLine(line))
                )
        diseases[code] = dis
    db.flush()

    for ptype, (title, body, codes) in dz.PATIENT_GUIDES.items():
        if db.scalar(select(PatientGuide).where(PatientGuide.patient_type == PatientType(ptype))):
            continue
        g = PatientGuide(
            patient_type=PatientType(ptype),
            title=en(title),
            body=en(body),
            reference_id=refs["who_formulary"].id,
            verified_on=SEED_DATE,
        )
        db.add(g)
        db.flush()
        for code in codes:
            db.execute(
                patient_guide_disease.insert().values(
                    patient_guide_id=g.id, disease_id=diseases[code].id
                )
            )

    for science, slug, title, body in dz.REFERENCE_TOPICS:
        if db.scalar(select(ReferenceTopic).where(ReferenceTopic.slug == slug)) is None:
            db.add(
                ReferenceTopic(
                    science=Science(science),
                    slug=slug,
                    title=en(title),
                    body=en(body),
                    reference_id=refs["who_formulary"].id,
                )
            )
    db.flush()
    return {"diseases": len(diseases), "methods": len(methods)}


def run(db: Session, publish: bool = False) -> dict:
    stats = {
        "atc_codes": load_atc(db),
        "icd11": load_icd(db),
        "medicines": load_medicines(db, publish),
        "interactions": load_interactions(db),
        **load_treatments(db),
        "published": publish,
    }
    audit.record(db, actor_type=ActorType.system, actor="seed", action="seed.load", output=stats)
    return stats


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--publish", action="store_true", help="development only: publish without review"
    )
    args = parser.parse_args()
    with SessionLocal() as db:
        stats = run(db, publish=args.publish)
        db.commit()
    print(stats)


if __name__ == "__main__":
    main()
