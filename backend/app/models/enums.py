"""PostgreSQL enum types used across the schema (see design doc, Database ERD)."""

from enum import StrEnum


# --- Catalog ---------------------------------------------------------------
class TechnologyType(StrEnum):
    small_molecule = "small_molecule"
    biologic = "biologic"
    vaccine = "vaccine"
    cell_gene = "cell_gene"


class LegalStatus(StrEnum):
    otc = "otc"
    pharmacy_only = "pharmacy_only"
    rx = "rx"
    controlled = "controlled"


class RecordStatus(StrEnum):
    draft = "draft"
    published = "published"
    retired = "retired"


class DosageForm(StrEnum):
    tablet = "tablet"
    capsule = "capsule"
    oral_liquid = "oral_liquid"
    injection = "injection"
    infusion = "infusion"
    inhaler = "inhaler"
    cream = "cream"
    ointment = "ointment"
    gel = "gel"
    eye_drops = "eye_drops"
    ear_drops = "ear_drops"
    nasal_spray = "nasal_spray"
    suppository = "suppository"
    patch = "patch"
    powder = "powder"
    other = "other"


class Route(StrEnum):
    oral = "oral"
    iv = "iv"
    im = "im"
    sc = "sc"
    topical = "topical"
    inhalation = "inhalation"
    ophthalmic = "ophthalmic"
    otic = "otic"
    nasal = "nasal"
    rectal = "rectal"
    vaginal = "vaginal"
    transdermal = "transdermal"
    sublingual = "sublingual"
    other = "other"


class StatementKind(StrEnum):
    contraindication = "contraindication"
    side_effect = "side_effect"
    warning = "warning"
    storage = "storage"
    dosing_note = "dosing_note"


class Population(StrEnum):
    children = "children"
    elderly = "elderly"
    pregnancy = "pregnancy"
    breastfeeding = "breastfeeding"
    renal = "renal"
    hepatic = "hepatic"


class Severity(StrEnum):
    minor = "minor"
    moderate = "moderate"
    major = "major"
    contraindicated = "contraindicated"


class ReferenceKind(StrEnum):
    regulator_label = "regulator_label"
    guideline = "guideline"
    who = "who"
    journal = "journal"
    manufacturer = "manufacturer"


# --- Treatments ------------------------------------------------------------
class TreatmentCategory(StrEnum):
    medicine = "medicine"
    surgery = "surgery"
    procedure = "procedure"
    radiation = "radiation"
    immuno_biologic = "immuno_biologic"
    gene_cell = "gene_cell"
    rehab = "rehab"
    psychological = "psychological"
    lifestyle = "lifestyle"
    device = "device"
    supportive = "supportive"
    complementary = "complementary"


class TreatmentGoal(StrEnum):
    prevent = "prevent"
    cure = "cure"
    control = "control"
    relieve = "relieve"
    rehabilitate = "rehabilitate"
    palliate = "palliate"


class TherapyLine(StrEnum):
    first = "first"
    second = "second"
    adjunct = "adjunct"


class PatientType(StrEnum):
    children = "children"
    elderly = "elderly"
    pregnancy = "pregnancy"
    renal = "renal"
    hepatic = "hepatic"
    chronic = "chronic"
    emergency = "emergency"
    icu = "icu"
    immunocompromised = "immunocompromised"
    mental_health = "mental_health"
    palliative = "palliative"
    allergy_pgx = "allergy_pgx"


class Science(StrEnum):
    pharmacology = "pharmacology"
    pk_adme = "pk_adme"
    pharmaceutics = "pharmaceutics"
    clinical_pharmacy = "clinical_pharmacy"
    pgx = "pgx"
    toxicology_pv = "toxicology_pv"


# --- Sources, agents, digest, review ---------------------------------------
class SourceKind(StrEnum):
    regulator = "regulator"
    manufacturer = "manufacturer"
    recall_feed = "recall_feed"
    shortage_list = "shortage_list"
    trial_registry = "trial_registry"


class FetchMethod(StrEnum):
    api = "api"
    rss = "rss"
    html = "html"


class SourceTrust(StrEnum):
    official = "official"
    secondary = "secondary"
    marketing = "marketing"


class RunKind(StrEnum):
    daily = "daily"
    recall_fast = "recall_fast"
    trend_weekly = "trend_weekly"
    trend_monthly = "trend_monthly"


class RunStatus(StrEnum):
    running = "running"
    succeeded = "succeeded"
    failed = "failed"
    partial = "partial"


class EventType(StrEnum):
    approval = "approval"
    new_indication = "new_indication"
    recall = "recall"
    safety_warning = "safety_warning"
    shortage = "shortage"
    price_change = "price_change"
    launch = "launch"
    trial_result = "trial_result"
    patent_generic = "patent_generic"


class Confidence(StrEnum):
    high = "high"
    medium = "medium"
    low = "low"


class ClaimType(StrEnum):
    regulatory_fact = "regulatory_fact"
    marketing_claim = "marketing_claim"


class NewsStatus(StrEnum):
    new = "new"
    in_review = "in_review"
    published = "published"
    rejected = "rejected"


class ReviewReason(StrEnum):
    low_confidence = "low_confidence"
    clinical_change = "clinical_change"
    sponsored = "sponsored"
    post_publish = "post_publish"


class ReviewStatus(StrEnum):
    open = "open"
    approved = "approved"
    edited = "edited"
    rejected = "rejected"


class TrendPeriod(StrEnum):
    week = "week"
    month = "month"


class ActorType(StrEnum):
    user = "user"
    agent = "agent"
    system = "system"


# --- Users, subscriptions, stock -------------------------------------------
class Role(StrEnum):
    admin = "admin"
    pharmacist_reviewer = "pharmacist_reviewer"
    professional = "professional"
    public = "public"


class Mode(StrEnum):
    professional = "professional"
    public = "public"


class SubscriptionTarget(StrEnum):
    atc_group = "atc_group"
    brand = "brand"
    disease = "disease"
    manufacturer = "manufacturer"


class Platform(StrEnum):
    ios = "ios"
    android = "android"
    web = "web"


class Channel(StrEnum):
    push = "push"
    email = "email"
    in_app = "in_app"


class NotificationStatus(StrEnum):
    queued = "queued"
    sent = "sent"
    failed = "failed"


class ConsentKind(StrEnum):
    store_chat_history = "store_chat_history"
    health_data = "health_data"
    marketing_email = "marketing_email"


class PharmacyRole(StrEnum):
    owner = "owner"
    staff = "staff"


class MovementReason(StrEnum):
    receive = "receive"
    dispense = "dispense"
    adjust = "adjust"
    expire = "expire"
    recall_return = "recall_return"
