import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import and_, exists, func, or_, select
from sqlalchemy.orm import Session

from app.api.v1.health import DISCLAIMER
from app.core.db import get_db
from app.core.deps import get_current_user_optional, require_roles
from app.models import (
    AppUser,
    AtcCode,
    Brand,
    ClinicalStatement,
    Icd11Entity,
    Indication,
    Interaction,
    Manufacturer,
    Medicine,
    MedicineAtc,
    MedicineVersion,
    Product,
    Reference,
)
from app.models.enums import (
    DosageForm,
    LegalStatus,
    Mode,
    RecordStatus,
    Role,
    Route,
    StatementKind,
    TechnologyType,
)
from app.schemas.medicine import InteractionCheckIn, MedicineIn
from app.services import medicine as medicine_service
from app.services.i18n import get_lang, pick
from app.services.mode import get_mode

router = APIRouter(tags=["medicines"])

REVIEWERS = (Role.pharmacist_reviewer, Role.admin)
PUBLIC_NOTE = {
    "en": "For dosing and whether this medicine is right for you, ask a doctor or pharmacist.",
}


def can_see_drafts(user: AppUser | None) -> bool:
    return user is not None and user.role in REVIEWERS


def visible_medicine(db: Session, medicine_id: uuid.UUID, user: AppUser | None) -> Medicine:
    med = db.get(Medicine, medicine_id)
    if med is None or (med.status != RecordStatus.published and not can_see_drafts(user)):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Medicine not found")
    return med


def atc_path(db: Session, code: str, lang: str) -> list[dict]:
    path = []
    node = db.get(AtcCode, code)
    while node is not None:
        path.append({"code": node.code, "level": node.level, "name": pick(node.name, lang)})
        node = db.get(AtcCode, node.parent_code) if node.parent_code else None
    return list(reversed(path))


def source_out(ref: Reference) -> dict:
    return {
        "id": str(ref.id),
        "kind": ref.kind.value,
        "title": ref.title,
        "publisher": ref.publisher,
        "url": ref.url,
        "accessed_on": ref.accessed_on.isoformat(),
    }


def summary_out(med: Medicine, db: Session, lang: str) -> dict:
    codes = db.scalars(select(MedicineAtc.atc_code).where(MedicineAtc.medicine_id == med.id)).all()
    return {
        "id": str(med.id),
        "generic_name": med.generic_name,
        "drug_class": med.drug_class,
        "atc_codes": sorted(codes),
        "technology_type": med.technology_type.value,
        "legal_status": med.legal_status.value,
        "who_essential": med.who_essential,
        "status": med.status.value,
        "last_verified_on": med.last_verified_on.isoformat() if med.last_verified_on else None,
    }


@router.get("/medicines")
def list_medicines(
    q: str | None = Query(default=None, min_length=1, max_length=100),
    atc: str | None = Query(default=None, max_length=7, description="ATC prefix, e.g. C or A10B"),
    drug_class: str | None = Query(default=None, alias="class"),
    form: DosageForm | None = None,
    route: Route | None = None,
    legal_status: LegalStatus | None = None,
    technology_type: TechnologyType | None = None,
    disease: str | None = Query(default=None, description="ICD-11 code"),
    letter: str | None = Query(default=None, min_length=1, max_length=1),
    include_drafts: bool = False,
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=100),
    lang: str = Depends(get_lang),
    user: AppUser | None = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
) -> dict:
    conds = []
    if not (include_drafts and can_see_drafts(user)):
        conds.append(Medicine.status == RecordStatus.published)
    if q:
        like = f"%{q.lower()}%"
        conds.append(
            or_(
                Medicine.generic_name.ilike(like),
                exists().where(
                    and_(Brand.medicine_id == Medicine.id, Brand.brand_name.ilike(like))
                ),
            )
        )
    if atc:
        conds.append(
            exists().where(
                and_(
                    MedicineAtc.medicine_id == Medicine.id,
                    MedicineAtc.atc_code.startswith(atc.upper()),
                )
            )
        )
    if drug_class:
        conds.append(Medicine.drug_class.ilike(f"%{drug_class}%"))
    if form or route:
        pc = [Product.medicine_id == Medicine.id]
        if form:
            pc.append(Product.dosage_form == form)
        if route:
            pc.append(Product.route == route)
        conds.append(exists().where(and_(*pc)))
    if legal_status:
        conds.append(Medicine.legal_status == legal_status)
    if technology_type:
        conds.append(Medicine.technology_type == technology_type)
    if disease:
        conds.append(
            exists().where(
                and_(Indication.medicine_id == Medicine.id, Indication.icd11_code == disease)
            )
        )
    if letter:
        conds.append(Medicine.generic_name.ilike(f"{letter.lower()}%"))

    total = db.scalar(select(func.count()).select_from(Medicine).where(*conds))
    rows = db.scalars(
        select(Medicine)
        .where(*conds)
        .order_by(Medicine.generic_name)
        .offset((page - 1) * size)
        .limit(size)
    ).all()
    return {
        "total": total,
        "page": page,
        "size": size,
        "items": [summary_out(m, db, lang) for m in rows],
        "disclaimer": pick(DISCLAIMER, lang),
    }


@router.get("/medicines/{medicine_id}")
def get_medicine(
    medicine_id: uuid.UUID,
    lang: str = Depends(get_lang),
    mode: Mode = Depends(get_mode),
    user: AppUser | None = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
) -> dict:
    med = visible_medicine(db, medicine_id, user)
    refs: dict[uuid.UUID, Reference] = {}

    def cite(ref_id: uuid.UUID) -> str:
        if ref_id not in refs:
            refs[ref_id] = db.get(Reference, ref_id)
        return str(ref_id)

    codes = db.scalars(select(MedicineAtc.atc_code).where(MedicineAtc.medicine_id == med.id)).all()
    brands = db.execute(
        select(Brand, Manufacturer)
        .join(Manufacturer, Manufacturer.id == Brand.manufacturer_id)
        .where(Brand.medicine_id == med.id)
        .order_by(Brand.brand_name)
    ).all()
    products = db.scalars(
        select(Product).where(Product.medicine_id == med.id).order_by(Product.dosage_form)
    ).all()
    indications = db.execute(
        select(Indication, Icd11Entity)
        .join(Icd11Entity, Icd11Entity.code == Indication.icd11_code)
        .where(Indication.medicine_id == med.id)
    ).all()
    stmts = db.scalars(
        select(ClinicalStatement).where(ClinicalStatement.medicine_id == med.id)
    ).all()
    if mode == Mode.public:
        stmts = [s for s in stmts if s.kind != StatementKind.dosing_note]

    grouped: dict[str, list[dict]] = {}
    populations: dict[str, list[dict]] = {}
    for s in sorted(stmts, key=lambda s: (s.kind.value, pick(s.text, "en") or "")):
        item = {
            "text": pick(s.text, lang),
            "severity": s.severity.value if s.severity else None,
            "source_id": cite(s.reference_id),
            "verified_on": s.verified_on.isoformat(),
        }
        if s.population:
            populations.setdefault(s.population.value, []).append({"kind": s.kind.value, **item})
        else:
            grouped.setdefault(s.kind.value, []).append(item)

    inter_rows = db.scalars(
        select(Interaction).where(
            or_(Interaction.medicine_a_id == med.id, Interaction.medicine_b_id == med.id)
        )
    ).all()
    interactions = []
    for it in inter_rows:
        other_id = it.medicine_b_id if it.medicine_a_id == med.id else it.medicine_a_id
        other = db.get(Medicine, other_id)
        if other.status != RecordStatus.published and not can_see_drafts(user):
            continue
        entry = {
            "with": {"id": str(other.id), "generic_name": other.generic_name},
            "severity": it.severity.value,
            "effect": pick(it.effect, lang),
            "source_id": cite(it.reference_id),
            "verified_on": it.verified_on.isoformat(),
        }
        if mode == Mode.professional:
            entry["management"] = pick(it.management, lang)
        interactions.append(entry)

    body = {
        **summary_out(med, db, lang),
        "mode": mode.value,
        "version": med.current_version,
        "mechanism_of_action": pick(med.mechanism_of_action, lang),
        "chemical_family": med.chemical_family,
        "atc": [{"code": c, "path": atc_path(db, c, lang)} for c in sorted(codes)],
        "brands": [
            {
                "name": b.brand_name,
                "manufacturer": m.name,
                "country": b.country,
                "registration_no": b.registration_no,
                # Sponsored or brand-supplied content is always labelled.
                "sponsored": b.is_sponsored,
            }
            for b, m in brands
        ],
        "products": [
            {"dosage_form": p.dosage_form.value, "strength": p.strength, "route": p.route.value}
            for p in products
        ],
        "indications": [
            {
                "icd11_code": i.icd11_code,
                "disease": pick(e.title, lang),
                "text": pick(i.text, lang),
                "source_id": cite(i.reference_id),
                "verified_on": i.verified_on.isoformat(),
            }
            for i, e in indications
        ],
        "statements": grouped,
        "special_populations": populations,
        "interactions": sorted(interactions, key=lambda x: x["with"]["generic_name"]),
        "disclaimer": pick(DISCLAIMER, lang),
    }
    body["sources"] = [source_out(r) for r in refs.values()]
    if mode == Mode.public:
        body["public_note"] = pick(PUBLIC_NOTE, lang)
    return body


@router.get("/medicines/{medicine_id}/versions")
def list_versions(
    medicine_id: uuid.UUID,
    user: AppUser = Depends(require_roles(Role.professional, Role.pharmacist_reviewer)),
    db: Session = Depends(get_db),
) -> list[dict]:
    visible_medicine(db, medicine_id, user)
    rows = db.scalars(
        select(MedicineVersion)
        .where(MedicineVersion.medicine_id == medicine_id)
        .order_by(MedicineVersion.version_no.desc())
    ).all()
    return [
        {
            "version_no": v.version_no,
            "created_at": v.created_at.isoformat(),
            "changed_by": str(v.changed_by) if v.changed_by else None,
            "review_task_id": str(v.review_task_id) if v.review_task_id else None,
            "changed_fields": sorted((v.diff or {}).keys()),
        }
        for v in rows
    ]


@router.get("/medicines/{medicine_id}/versions/{version_no}")
def get_version(
    medicine_id: uuid.UUID,
    version_no: int,
    user: AppUser = Depends(require_roles(Role.professional, Role.pharmacist_reviewer)),
    db: Session = Depends(get_db),
) -> dict:
    visible_medicine(db, medicine_id, user)
    v = db.scalar(
        select(MedicineVersion).where(
            MedicineVersion.medicine_id == medicine_id, MedicineVersion.version_no == version_no
        )
    )
    if v is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Version not found")
    return {"version_no": v.version_no, "snapshot": v.snapshot, "diff": v.diff}


@router.post("/medicines", status_code=status.HTTP_202_ACCEPTED)
def propose_new_medicine(
    body: MedicineIn,
    user: AppUser = Depends(require_roles(Role.pharmacist_reviewer)),
    db: Session = Depends(get_db),
) -> dict:
    task = medicine_service.propose(db, actor_id=user.id, payload=body, medicine_id=None)
    db.commit()
    return {"review_task_id": str(task.id), "medicine_id": str(task.entity_id), "status": "open"}


@router.put("/medicines/{medicine_id}", status_code=status.HTTP_202_ACCEPTED)
def propose_medicine_change(
    medicine_id: uuid.UUID,
    body: MedicineIn,
    user: AppUser = Depends(require_roles(Role.pharmacist_reviewer)),
    db: Session = Depends(get_db),
) -> dict:
    task = medicine_service.propose(db, actor_id=user.id, payload=body, medicine_id=medicine_id)
    db.commit()
    return {
        "review_task_id": str(task.id),
        "changed_fields": sorted(task.proposed_change["diff"]),
        "status": "open",
    }


@router.post("/interactions/check", tags=["interactions"])
def check_interactions(
    body: InteractionCheckIn,
    lang: str = Depends(get_lang),
    user: AppUser = Depends(require_roles(Role.professional, Role.pharmacist_reviewer)),
    db: Session = Depends(get_db),
) -> dict:
    ids = list(dict.fromkeys(body.medicine_ids))
    meds = {m.id: m for m in db.scalars(select(Medicine).where(Medicine.id.in_(ids)))}
    missing = [str(i) for i in ids if i not in meds]
    if missing:
        raise HTTPException(status.HTTP_404_NOT_FOUND, {"unknown_medicines": missing})
    rows = db.scalars(
        select(Interaction).where(
            Interaction.medicine_a_id.in_(ids), Interaction.medicine_b_id.in_(ids)
        )
    ).all()
    order = ["contraindicated", "major", "moderate", "minor"]
    found = sorted(
        (
            {
                "medicines": sorted(
                    [meds[r.medicine_a_id].generic_name, meds[r.medicine_b_id].generic_name]
                ),
                "severity": r.severity.value,
                "effect": pick(r.effect, lang),
                "management": pick(r.management, lang),
                "source": source_out(db.get(Reference, r.reference_id)),
                "verified_on": r.verified_on.isoformat(),
            }
            for r in rows
        ),
        key=lambda x: order.index(x["severity"]),
    )
    return {
        "checked": sorted(m.generic_name for m in meds.values()),
        "pairs_checked": len(ids) * (len(ids) - 1) // 2,
        "interactions": found,
        "note": "No listed interaction does not mean a combination is safe.",
        "disclaimer": pick(DISCLAIMER, lang),
    }
