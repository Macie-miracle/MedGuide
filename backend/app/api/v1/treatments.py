import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.v1.health import DISCLAIMER
from app.api.v1.medicines import source_out, summary_out
from app.core.db import get_db
from app.models import (
    AtcCode,
    Disease,
    DiseaseDrugClass,
    DiseaseTreatment,
    Medicine,
    MedicineAtc,
    PatientGuide,
    Reference,
    ReferenceTopic,
    TreatmentMethod,
    patient_guide_disease,
)
from app.models.enums import (
    PatientType,
    RecordStatus,
    Science,
    TreatmentCategory,
    TreatmentGoal,
)
from app.services.i18n import get_lang, pick

router = APIRouter(tags=["diseases and treatments"])

GOAL_ORDER = [g.value for g in TreatmentGoal]


def _disease_summary(d: Disease, lang: str) -> dict:
    return {"id": str(d.id), "icd11_code": d.icd11_code, "name": pick(d.name, lang)}


@router.get("/diseases")
def list_diseases(
    q: str | None = Query(default=None, max_length=100),
    lang: str = Depends(get_lang),
    db: Session = Depends(get_db),
) -> list[dict]:
    stmt = select(Disease)
    if q:
        like = f"%{q}%"
        stmt = stmt.where(
            or_(
                Disease.name["en"].astext.ilike(like),
                Disease.name["km"].astext.ilike(like),
                Disease.icd11_code.ilike(f"{q}%"),
            )
        )
    rows = db.scalars(stmt).all()
    return sorted((_disease_summary(d, lang) for d in rows), key=lambda d: d["name"] or "")


@router.get("/diseases/{disease_id}")
def get_disease(
    disease_id: uuid.UUID, lang: str = Depends(get_lang), db: Session = Depends(get_db)
) -> dict:
    d = db.get(Disease, disease_id)
    if d is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Disease not found")
    refs: dict[uuid.UUID, Reference] = {}

    def cite(ref_id: uuid.UUID) -> str:
        refs.setdefault(ref_id, db.get(Reference, ref_id))
        return str(ref_id)

    by_goal: dict[str, list[dict]] = {}
    rows = db.execute(
        select(DiseaseTreatment, TreatmentMethod)
        .join(TreatmentMethod, TreatmentMethod.id == DiseaseTreatment.treatment_method_id)
        .where(DiseaseTreatment.disease_id == d.id)
    ).all()
    for dt, tm in rows:
        by_goal.setdefault(dt.goal.value, []).append(
            {
                "method": pick(tm.name, lang),
                "category": tm.category.value,
                "notes": pick(dt.notes, lang),
                "source_id": cite(dt.reference_id),
                "verified_on": dt.verified_on.isoformat(),
            }
        )

    classes = []
    for ddc in db.scalars(select(DiseaseDrugClass).where(DiseaseDrugClass.disease_id == d.id)):
        atc = db.get(AtcCode, ddc.atc_code)
        meds = db.scalars(
            select(Medicine)
            .where(
                Medicine.status == RecordStatus.published,
                Medicine.id.in_(
                    select(MedicineAtc.medicine_id).where(
                        MedicineAtc.atc_code.startswith(ddc.atc_code)
                    )
                ),
            )
            .order_by(Medicine.generic_name)
        ).all()
        classes.append(
            {
                "atc_code": atc.code,
                "name": pick(atc.name, lang),
                "line": ddc.line.value if ddc.line else None,
                "medicines": [summary_out(m, db, lang) for m in meds],
            }
        )

    guides = db.scalars(
        select(PatientGuide)
        .join(patient_guide_disease, patient_guide_disease.c.patient_guide_id == PatientGuide.id)
        .where(patient_guide_disease.c.disease_id == d.id)
        .order_by(PatientGuide.patient_type)
    ).all()

    return {
        **_disease_summary(d, lang),
        "overview": pick(d.overview, lang),
        "healing_stages": pick(d.healing_stages, lang),
        "recovery_factors": pick(d.recovery_factors, lang),
        "treatment_options": [
            {"goal": g, "options": by_goal[g]} for g in GOAL_ORDER if g in by_goal
        ],
        "medicine_classes": sorted(classes, key=lambda c: c["atc_code"]),
        "patient_guides": [
            {"id": str(g.id), "patient_type": g.patient_type.value, "title": pick(g.title, lang)}
            for g in guides
        ],
        "sources": [source_out(r) for r in refs.values()],
        "disclaimer": pick(DISCLAIMER, lang),
    }


@router.get("/treatment-methods")
def list_methods(
    category: TreatmentCategory | None = None,
    lang: str = Depends(get_lang),
    db: Session = Depends(get_db),
) -> list[dict]:
    stmt = select(TreatmentMethod)
    if category:
        stmt = stmt.where(TreatmentMethod.category == category)
    return [
        {
            "id": str(m.id),
            "category": m.category.value,
            "name": pick(m.name, lang),
            "description": pick(m.description, lang),
        }
        for m in db.scalars(stmt).all()
    ]


@router.get("/patient-guides")
def list_guides(
    type: PatientType | None = None,
    lang: str = Depends(get_lang),
    db: Session = Depends(get_db),
) -> list[dict]:
    stmt = select(PatientGuide).order_by(PatientGuide.patient_type)
    if type:
        stmt = stmt.where(PatientGuide.patient_type == type)
    out = []
    for g in db.scalars(stmt).all():
        ref = db.get(Reference, g.reference_id)
        out.append(
            {
                "id": str(g.id),
                "patient_type": g.patient_type.value,
                "title": pick(g.title, lang),
                "body": pick(g.body, lang),
                "source": source_out(ref),
                "verified_on": g.verified_on.isoformat(),
            }
        )
    return out


@router.get("/reference-topics")
def list_topics(
    science: Science | None = None,
    lang: str = Depends(get_lang),
    db: Session = Depends(get_db),
) -> list[dict]:
    stmt = select(ReferenceTopic).order_by(ReferenceTopic.science, ReferenceTopic.slug)
    if science:
        stmt = stmt.where(ReferenceTopic.science == science)
    return [
        {
            "slug": t.slug,
            "science": t.science.value,
            "title": pick(t.title, lang),
            "body": pick(t.body, lang),
        }
        for t in db.scalars(stmt).all()
    ]
