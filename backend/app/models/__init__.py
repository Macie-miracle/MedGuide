"""Import every model so Base.metadata knows all tables (used by Alembic and tests)."""

from app.models.assistant import ChatMessage, ChatSession
from app.models.base import Base
from app.models.catalog import (
    AtcCode,
    Brand,
    ClinicalStatement,
    EmbeddingChunk,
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
from app.models.pipeline import (
    AuditEvent,
    NewsItem,
    NewsItemIcd,
    PipelineRun,
    RawItem,
    ReviewTask,
    Source,
    TrendReport,
)
from app.models.treatment import (
    Disease,
    DiseaseDrugClass,
    DiseaseTreatment,
    PatientGuide,
    ReferenceTopic,
    TreatmentMethod,
    patient_guide_disease,
)
from app.models.users import (
    AppUser,
    Consent,
    DeviceToken,
    Notification,
    Pharmacy,
    PharmacyMember,
    StockBatch,
    StockMovement,
    StockThreshold,
    Subscription,
)

__all__ = [name for name in dir() if not name.startswith("_")]
