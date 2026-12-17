from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from app.api.v1.medicines import atc_path, summary_out
from app.core.db import get_db
from app.models import AtcCode, Medicine, MedicineAtc
from app.models.enums import RecordStatus
from app.services.i18n import get_lang, pick

router = APIRouter(tags=["atc"])


def _published_count(db: Session, prefix: str) -> int:
    return db.scalar(
        select(func.count(func.distinct(MedicineAtc.medicine_id)))
        .join(Medicine, Medicine.id == MedicineAtc.medicine_id)
        .where(
            and_(
                MedicineAtc.atc_code.startswith(prefix),
                Medicine.status == RecordStatus.published,
            )
        )
    )


def _node(db: Session, n: AtcCode, lang: str) -> dict:
    return {
        "code": n.code,
        "level": n.level,
        "name": pick(n.name, lang),
        "medicine_count": _published_count(db, n.code),
    }


@router.get("/atc")
def atc_groups(lang: str = Depends(get_lang), db: Session = Depends(get_db)) -> list[dict]:
    """The 14 anatomical main groups (level 1)."""
    rows = db.scalars(select(AtcCode).where(AtcCode.level == 1).order_by(AtcCode.code)).all()
    return [_node(db, n, lang) for n in rows]


@router.get("/atc/{code}")
def atc_node(code: str, lang: str = Depends(get_lang), db: Session = Depends(get_db)) -> dict:
    node = db.get(AtcCode, code.upper())
    if node is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "ATC code not found")
    children = db.scalars(
        select(AtcCode).where(AtcCode.parent_code == node.code).order_by(AtcCode.code)
    ).all()
    return {
        **_node(db, node, lang),
        "path": atc_path(db, node.code, lang),
        "children": [_node(db, c, lang) for c in children],
    }


@router.get("/atc/{code}/medicines")
def atc_medicines(
    code: str,
    page: int = Query(default=1, ge=1),
    size: int = Query(default=50, ge=1, le=100),
    lang: str = Depends(get_lang),
    db: Session = Depends(get_db),
) -> dict:
    node = db.get(AtcCode, code.upper())
    if node is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "ATC code not found")
    ids = (
        select(MedicineAtc.medicine_id).where(MedicineAtc.atc_code.startswith(node.code)).distinct()
    )
    base = select(Medicine).where(Medicine.id.in_(ids), Medicine.status == RecordStatus.published)
    total = db.scalar(select(func.count()).select_from(base.subquery()))
    meds = db.scalars(
        base.order_by(Medicine.generic_name).offset((page - 1) * size).limit(size)
    ).all()
    return {
        "atc": {"code": node.code, "name": pick(node.name, lang)},
        "total": total,
        "items": [summary_out(m, db, lang) for m in meds],
    }
