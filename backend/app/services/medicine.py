"""Medicine records: snapshots, proposals and applying approved changes.

Live records are never edited directly. A change is stored as a review task with the full
proposed record; when a pharmacist-reviewer approves it, it is applied, the version number goes
up, a `medicine_version` row keeps the snapshot and diff, and the audit log records who did it.
"""

import uuid
from datetime import UTC, date, datetime

from fastapi import HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core import audit
from app.models import (
    AtcCode,
    ClinicalStatement,
    Icd11Entity,
    Indication,
    Medicine,
    MedicineAtc,
    MedicineVersion,
    Product,
    Reference,
    ReviewTask,
    StockBatch,
)
from app.models.enums import (
    ActorType,
    DosageForm,
    LegalStatus,
    Population,
    RecordStatus,
    ReviewReason,
    ReviewStatus,
    Route,
    Severity,
    StatementKind,
    TechnologyType,
)
from app.schemas.medicine import MedicineIn

ENTITY = "medicine"


def _iso(d: date | None) -> str | None:
    return d.isoformat() if d else None


def snapshot(db: Session, med: Medicine) -> dict:
    """The full versioned record, in the same shape as MedicineIn (plus ids)."""
    atc = sorted(db.scalars(select(MedicineAtc.atc_code).where(MedicineAtc.medicine_id == med.id)))
    products = db.scalars(select(Product).where(Product.medicine_id == med.id)).all()
    indications = db.scalars(select(Indication).where(Indication.medicine_id == med.id)).all()
    statements = db.scalars(
        select(ClinicalStatement).where(ClinicalStatement.medicine_id == med.id)
    ).all()
    return {
        "generic_name": med.generic_name,
        "drug_class": med.drug_class,
        "mechanism_of_action": med.mechanism_of_action,
        "chemical_family": med.chemical_family,
        "technology_type": med.technology_type.value,
        "legal_status": med.legal_status.value,
        "who_essential": med.who_essential,
        "atc_codes": atc,
        "products": sorted(
            (
                {"dosage_form": p.dosage_form.value, "strength": p.strength, "route": p.route.value}
                for p in products
            ),
            key=lambda p: (p["dosage_form"], p["strength"], p["route"]),
        ),
        "indications": sorted(
            (
                {
                    "icd11_code": i.icd11_code,
                    "text": i.text,
                    "reference_id": str(i.reference_id),
                    "verified_on": _iso(i.verified_on),
                }
                for i in indications
            ),
            key=lambda i: i["icd11_code"],
        ),
        "statements": sorted(
            (
                {
                    "kind": s.kind.value,
                    "population": s.population.value if s.population else None,
                    "severity": s.severity.value if s.severity else None,
                    "text": s.text,
                    "reference_id": str(s.reference_id),
                    "verified_on": _iso(s.verified_on),
                }
                for s in statements
            ),
            key=lambda s: (s["kind"], s["population"] or "", s["text"].get("en", "")),
        ),
    }


def _normalise(payload: MedicineIn) -> dict:
    data = payload.model_dump(mode="json", exclude={"change_note"})
    data["atc_codes"] = sorted(set(data["atc_codes"]))
    data["products"] = sorted(
        data["products"], key=lambda p: (p["dosage_form"], p["strength"], p["route"])
    )
    data["indications"] = sorted(data["indications"], key=lambda i: i["icd11_code"])
    data["statements"] = sorted(
        data["statements"],
        key=lambda s: (s["kind"], s["population"] or "", s["text"].get("en", "")),
    )
    return data


def diff(before: dict | None, after: dict) -> dict:
    before = before or {}
    return {
        k: {"before": before.get(k), "after": after[k]} for k in after if before.get(k) != after[k]
    }


def validate_references(db: Session, data: dict) -> None:
    """Reject proposals that point at unknown ATC codes, ICD-11 codes or sources."""
    errors: list[str] = []
    for code in data["atc_codes"]:
        atc = db.get(AtcCode, code)
        if atc is None or atc.level != 5:
            errors.append(f"unknown level-5 ATC code: {code}")
    for ind in data["indications"]:
        if db.get(Icd11Entity, ind["icd11_code"]) is None:
            errors.append(f"unknown ICD-11 code: {ind['icd11_code']}")
    ref_ids = {i["reference_id"] for i in data["indications"]} | {
        s["reference_id"] for s in data["statements"]
    }
    for rid in ref_ids:
        if db.get(Reference, uuid.UUID(rid)) is None:
            errors.append(f"unknown reference: {rid}")
    if errors:
        raise HTTPException(422, errors)


def propose(
    db: Session, *, actor_id: uuid.UUID, payload: MedicineIn, medicine_id: uuid.UUID | None
) -> ReviewTask:
    data = _normalise(payload)
    validate_references(db, data)
    if medicine_id is not None:
        med = db.get(Medicine, medicine_id)
        if med is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Medicine not found")
        current = snapshot(db, med)
        changes = diff(current, data)
        if not changes:
            raise HTTPException(422, "No changes proposed")
    else:
        clash = db.scalar(select(Medicine).where(Medicine.generic_name == data["generic_name"]))
        if clash is not None:
            raise HTTPException(status.HTTP_409_CONFLICT, "Medicine already exists")
        changes = diff(None, data)
    task = ReviewTask(
        entity_type=ENTITY,
        entity_id=medicine_id or uuid.uuid4(),  # new records get their id now
        reason=ReviewReason.clinical_change,
        proposed_change={
            "action": "update" if medicine_id else "create",
            "record": data,
            "diff": changes,
            "note": payload.change_note,
            "proposed_by": str(actor_id),
        },
    )
    db.add(task)
    db.flush()
    audit.record(
        db,
        actor_type=ActorType.user,
        actor=str(actor_id),
        action=f"medicine.propose_{task.proposed_change['action']}",
        entity_type=ENTITY,
        entity_id=task.entity_id,
        output={"review_task_id": str(task.id), "changed_fields": sorted(changes)},
    )
    return task


def _product_row(p: dict) -> dict:
    return {
        "dosage_form": DosageForm(p["dosage_form"]),
        "strength": p["strength"],
        "route": Route(p["route"]),
    }


def _indication_row(i: dict) -> dict:
    return {
        "icd11_code": i["icd11_code"],
        "text": i["text"],
        "reference_id": uuid.UUID(str(i["reference_id"])),
        "verified_on": date.fromisoformat(str(i["verified_on"])),
    }


def _statement_row(s: dict) -> dict:
    return {
        "kind": StatementKind(s["kind"]),
        "population": Population(s["population"]) if s["population"] else None,
        "severity": Severity(s["severity"]) if s["severity"] else None,
        "text": s["text"],
        "reference_id": uuid.UUID(str(s["reference_id"])),
        "verified_on": date.fromisoformat(str(s["verified_on"])),
    }


def _sync_products(db: Session, med: Medicine, wanted: list[dict]) -> None:
    existing = db.scalars(select(Product).where(Product.medicine_id == med.id)).all()
    key = lambda d: (d["dosage_form"], d["strength"], d["route"])  # noqa: E731
    wanted_keys = {key(p) for p in wanted}
    have = {(p.dosage_form.value, p.strength, p.route.value): p for p in existing}
    for k, product in have.items():
        if k not in wanted_keys:
            in_stock = db.scalar(select(StockBatch.id).where(StockBatch.product_id == product.id))
            if in_stock is not None:
                raise HTTPException(
                    status.HTTP_409_CONFLICT,
                    f"Product {k} is held in pharmacy stock and cannot be removed",
                )
            db.delete(product)
    for p in wanted:
        if key(p) not in have:
            db.add(Product(medicine_id=med.id, **_product_row(p)))


def apply_record(
    db: Session,
    *,
    medicine_id: uuid.UUID,
    data: dict,
    actor_id: uuid.UUID | None,
    review_task_id: uuid.UUID | None,
    publish: bool = True,
) -> MedicineVersion:
    """Write `data` to the live tables and record a new version."""
    med = db.get(Medicine, medicine_id)
    before = snapshot(db, med) if med is not None else None
    if med is None:
        med = Medicine(id=medicine_id, current_version=0)
        db.add(med)
    med.generic_name = data["generic_name"]
    med.drug_class = data["drug_class"]
    med.mechanism_of_action = data["mechanism_of_action"]
    med.chemical_family = data["chemical_family"]
    med.technology_type = TechnologyType(data["technology_type"])
    med.legal_status = LegalStatus(data["legal_status"])
    med.who_essential = data["who_essential"]
    med.status = RecordStatus.published if publish else RecordStatus.draft
    db.flush()

    db.execute(delete(MedicineAtc).where(MedicineAtc.medicine_id == med.id))
    db.add_all(MedicineAtc(medicine_id=med.id, atc_code=c) for c in data["atc_codes"])
    _sync_products(db, med, data["products"])
    db.execute(delete(Indication).where(Indication.medicine_id == med.id))
    db.add_all(Indication(medicine_id=med.id, **_indication_row(i)) for i in data["indications"])
    db.execute(delete(ClinicalStatement).where(ClinicalStatement.medicine_id == med.id))
    db.add_all(
        ClinicalStatement(medicine_id=med.id, **_statement_row(s)) for s in data["statements"]
    )
    db.flush()

    verified = [
        date.fromisoformat(str(x["verified_on"])) for x in data["statements"] + data["indications"]
    ]
    med.last_verified_on = min(verified) if verified else None
    med.current_version += 1
    after = snapshot(db, med)
    version = MedicineVersion(
        medicine_id=med.id,
        version_no=med.current_version,
        snapshot=after,
        diff=diff(before, after),
        changed_by=actor_id,
        review_task_id=review_task_id,
    )
    db.add(version)
    db.flush()
    return version


def decide(
    db: Session, *, task: ReviewTask, reviewer_id: uuid.UUID, approve: bool, note: str | None
) -> MedicineVersion | None:
    if task.entity_type != ENTITY:
        raise HTTPException(422, "Not a medicine review task")
    if task.status != ReviewStatus.open:
        raise HTTPException(status.HTTP_409_CONFLICT, "Task already decided")
    proposer = (task.proposed_change or {}).get("proposed_by")
    if approve and proposer == str(reviewer_id):
        # Four-eyes rule: nobody approves their own clinical change.
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You cannot approve your own proposal")
    version = None
    if approve:
        record = task.proposed_change["record"]
        validate_references(db, record)
        version = apply_record(
            db,
            medicine_id=task.entity_id,
            data=record,
            actor_id=reviewer_id,
            review_task_id=task.id,
        )
    task.status = ReviewStatus.approved if approve else ReviewStatus.rejected
    task.decided_by = reviewer_id
    task.decided_at = datetime.now(UTC)
    task.decision_note = note
    audit.record(
        db,
        actor_type=ActorType.user,
        actor=str(reviewer_id),
        action="review.approve" if approve else "review.reject",
        entity_type=ENTITY,
        entity_id=task.entity_id,
        input_ref={"review_task_id": str(task.id)},
        output={"version_no": version.version_no} if version else {"note": note},
    )
    return version
