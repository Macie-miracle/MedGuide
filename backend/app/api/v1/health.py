from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_db

router = APIRouter(tags=["health"])

# Khmer text is a draft translation: have a native-speaking pharmacist review it before launch.
DISCLAIMER = {
    "en": "Information only, not medical advice. "
    "Ask a doctor or pharmacist about your own treatment.",
    "km": "ព័ត៌មានសម្រាប់ជាឯកសារយោងប៉ុណ្ណោះ មិនមែនជាដំបូន្មានវេជ្ជសាស្ត្រទេ។ "
    "សូមពិគ្រោះជាមួយគ្រូពេទ្យ ឬឱសថការី អំពីការព្យាបាលរបស់អ្នក។",
}


@router.get("/health")
def health() -> dict:
    return {"status": "ok"}


@router.get("/ready")
def ready(db: Session = Depends(get_db)) -> dict:
    try:
        db.execute(text("SELECT 1"))
    except Exception as exc:  # pragma: no cover - only when DB is down
        raise HTTPException(503, "database unavailable") from exc
    return {"status": "ready"}


@router.get("/meta")
def meta() -> dict:
    """Regional settings and the disclaimer every client must show."""
    s = get_settings()
    return {
        "country": s.country_code,
        "locales": s.supported_locales,
        "timezone": s.timezone,
        "emergency_number": s.emergency_number,
        "disclaimer": DISCLAIMER,
    }
