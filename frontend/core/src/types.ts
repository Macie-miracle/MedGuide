// Response and request shapes of the MediGuide API (backend/app/api/v1). Text fields come
// back already localised for the `lang` asked for, with English as the fallback.

export type Lang = "en" | "km";
export type Mode = "professional" | "public";
export type Role = "admin" | "pharmacist_reviewer" | "professional" | "public";

export type LegalStatus = "otc" | "pharmacy_only" | "rx" | "controlled";
export type TechnologyType = "small_molecule" | "biologic" | "vaccine" | "cell_gene";
export type Severity = "contraindicated" | "major" | "moderate" | "minor";
export type StatementKind =
  | "contraindication"
  | "side_effect"
  | "warning"
  | "storage"
  | "dosing_note";
export type Population =
  | "children"
  | "elderly"
  | "pregnancy"
  | "breastfeeding"
  | "renal"
  | "hepatic";
export type PatientType =
  | "children"
  | "elderly"
  | "pregnancy"
  | "renal"
  | "hepatic"
  | "chronic"
  | "emergency"
  | "icu"
  | "immunocompromised"
  | "mental_health"
  | "palliative"
  | "allergy_pgx";
export type TreatmentCategory =
  | "medicine"
  | "surgery"
  | "procedure"
  | "radiation"
  | "immuno_biologic"
  | "gene_cell"
  | "rehab"
  | "psychological"
  | "lifestyle"
  | "device"
  | "supportive"
  | "complementary";
export type TreatmentGoal = "prevent" | "cure" | "control" | "relieve" | "rehabilitate" | "palliate";
export type Science =
  | "pharmacology"
  | "pk_adme"
  | "pharmaceutics"
  | "clinical_pharmacy"
  | "pgx"
  | "toxicology_pv";
export type EventType =
  | "approval"
  | "new_indication"
  | "recall"
  | "safety_warning"
  | "shortage"
  | "price_change"
  | "launch"
  | "trial_result"
  | "patent_generic";
export type Confidence = "high" | "medium" | "low";
export type ClaimType = "regulatory_fact" | "marketing_claim";
export type SubscriptionTarget = "atc_group" | "brand" | "disease" | "manufacturer";
export type Channel = "push" | "email" | "in_app";
export type ConsentKind = "store_chat_history" | "health_data" | "marketing_email";
export type SourceKind =
  | "regulator"
  | "manufacturer"
  | "recall_feed"
  | "shortage_list"
  | "trial_registry";
export type FetchMethod = "api" | "rss" | "html";
export type SourceTrust = "official" | "secondary" | "marketing";
export type RunKind = "daily" | "recall_fast" | "trend_weekly" | "trend_monthly";
export type ReviewStatus = "open" | "approved" | "edited" | "rejected";

export interface TokenPair {
  access_token: string;
  refresh_token: string;
  token_type?: string;
}

export interface Meta {
  country: string;
  locales: Lang[];
  timezone: string;
  emergency_number: string;
  disclaimer: Record<Lang, string>;
}

export interface User {
  id: string;
  email: string;
  full_name: string | null;
  role: Role;
  professional_verified: boolean;
  locale: Lang;
  default_mode: Mode;
}

export interface SourceRef {
  id: string;
  kind: string;
  title: string;
  publisher: string | null;
  url: string | null;
  accessed_on: string | null;
}

export interface MedicineSummary {
  id: string;
  generic_name: string;
  drug_class: string | null;
  atc_codes: string[];
  technology_type: TechnologyType;
  legal_status: LegalStatus;
  who_essential: boolean;
  status: string;
  last_verified_on: string | null;
}

export interface Page<T> {
  total: number;
  page: number;
  size: number;
  items: T[];
  disclaimer?: string;
}

export interface AtcStep {
  code: string;
  level: number;
  name: string;
}

export interface Statement {
  text: string;
  severity: Severity | null;
  source_id: string;
  verified_on: string;
}

export interface PopulationStatement extends Statement {
  kind: StatementKind;
}

export interface MedicineInteraction {
  with: { id: string; generic_name: string };
  severity: Severity;
  effect: string;
  management?: string | null;
  source_id: string;
  verified_on: string;
}

export interface MedicineDetail extends MedicineSummary {
  mode: Mode;
  version: number;
  mechanism_of_action: string | null;
  chemical_family: string | null;
  atc: { code: string; path: AtcStep[] }[];
  brands: {
    name: string;
    manufacturer: string | null;
    country: string | null;
    registration_no: string | null;
    sponsored: boolean;
  }[];
  products: { dosage_form: string; strength: string; route: string }[];
  indications: {
    icd11_code: string;
    disease: string | null;
    text: string | null;
    source_id: string;
    verified_on: string;
  }[];
  statements: Partial<Record<StatementKind, Statement[]>>;
  special_populations: Partial<Record<Population, PopulationStatement[]>>;
  interactions: MedicineInteraction[];
  sources: SourceRef[];
  disclaimer: string;
  public_note?: string;
}

export interface MedicineVersion {
  version_no: number;
  created_at: string;
  changed_by: string | null;
  review_task_id: string | null;
  changed_fields: string[];
}

export interface InteractionCheck {
  checked: string[];
  pairs_checked: number;
  interactions: {
    medicines: string[];
    severity: Severity;
    effect: string;
    management: string | null;
    source: SourceRef | null;
    verified_on: string;
  }[];
  note: string;
  disclaimer: string;
}

export interface AtcGroup extends AtcStep {
  medicine_count: number;
}

export interface AtcNode extends AtcGroup {
  path: AtcStep[];
  children: AtcGroup[];
}

export interface AtcMedicines {
  atc: { code: string; name: string };
  total: number;
  items: MedicineSummary[];
}

export interface DiseaseSummary {
  id: string;
  icd11_code: string;
  name: string;
}

export interface TreatmentOption {
  method: string;
  category: TreatmentCategory;
  notes: string | null;
  source_id: string | null;
  verified_on: string | null;
}

export interface Disease extends DiseaseSummary {
  overview: string | null;
  healing_stages: string | null;
  recovery_factors: string | null;
  treatment_options: { goal: TreatmentGoal; options: TreatmentOption[] }[];
  medicine_classes: {
    atc_code: string;
    name: string;
    line: string | null;
    medicines: MedicineSummary[];
  }[];
  patient_guides: { id: string; patient_type: PatientType; title: string }[];
  sources: SourceRef[];
  disclaimer: string;
}

export interface TreatmentMethod {
  id: string;
  category: TreatmentCategory;
  name: string;
  description: string | null;
}

export interface PatientGuide {
  id: string;
  patient_type: PatientType;
  title: string;
  body: string;
  source: SourceRef | null;
  verified_on: string | null;
}

export interface ReferenceTopic {
  slug: string;
  science: Science;
  title: string;
  body: string;
}

export interface NewsItem {
  id: string;
  event_type: EventType;
  headline: string;
  summary: string;
  drug_name: string | null;
  brand_name: string | null;
  medicine_id: string | null;
  atc_code: string | null;
  icd11_codes: string[];
  region: string | null;
  event_date: string | null;
  sources: string[];
  is_urgent: boolean;
  is_sponsored: boolean;
  published_at: string | null;
  confidence?: Confidence;
  claim_type?: ClaimType;
}

export interface Digest {
  date: string;
  timezone: string;
  mode: Mode;
  disclaimer: string;
  urgent: NewsItem[];
  sections: { event_type: EventType; items: NewsItem[] }[];
  sponsored: NewsItem[];
  count: number;
}

export interface ActiveAlerts {
  disclaimer: string;
  emergency_number: string;
  items: NewsItem[];
}

export interface TrendCounts {
  total: number;
  urgent: number;
  by_atc_group: Record<string, number>;
  by_event_type: Record<string, number>;
  top_medicines: Record<string, number>;
}

export interface TrendReport {
  period: "week" | "month";
  period_start: string;
  narrative: string;
  /** Professional mode only. */
  metrics?: TrendCounts & { previous: TrendCounts; highlights: string[] };
}

export interface Subscription {
  id: string;
  target: SubscriptionTarget;
  target_value: string;
  label: string | null;
  channels: Channel[];
  urgent_only: boolean;
}

export interface SubscriptionInput {
  target: SubscriptionTarget;
  target_value: string;
  channels?: Channel[];
  urgent_only?: boolean;
}

export interface Notification {
  id: string;
  queued_at: string;
  read: boolean;
  item: NewsItem;
}

export interface NotificationFeed {
  unread: number;
  items: Notification[];
}

export type Consents = Record<ConsentKind, boolean>;

export interface Citation {
  n: number;
  title: string;
  entity_type: string;
  app_link: string | null;
  sources: { url: string | null; title: string; publisher: string | null }[];
  verified_on: string | null;
}

export type Refusal = "personal_dosing" | "diagnosis" | "off_topic" | "not_in_sources";

export interface AssistantAnswer {
  answer: string;
  citations: Citation[];
  refusal: Refusal | null;
  suggest_professional: boolean;
  emergency: { number: string } | null;
  mode: Mode;
  lang: Lang;
  disclaimer: string;
  session_id: string | null;
  stored: boolean;
}

export interface ChatTurn {
  role: "user" | "assistant";
  content: string;
}

export interface ChatSessionSummary {
  id: string;
  title: string | null;
  mode: Mode;
  created_at: string;
}

export interface ChatSession {
  id: string;
  title: string | null;
  mode: Mode;
  messages: {
    role: "user" | "assistant";
    content: string;
    citations: Citation[] | null;
    flags: Record<string, unknown> | null;
    at: string;
  }[];
}

export interface ReviewTask {
  id: string;
  entity_type: string;
  entity_id: string;
  reason: string;
  status: ReviewStatus;
  action: string;
  title: string;
  reasons: string[];
  changed_fields: string[];
  proposed_by: string | null;
  created_at: string;
  decided_by: string | null;
  decision_note: string | null;
}

export interface ReviewTaskDetail extends ReviewTask {
  diff: Record<string, { before: unknown; after: unknown }> | null;
  note: string | null;
  verifier_notes: string | null;
  current: Record<string, unknown> | null;
}

export interface NewsEdit {
  headline?: Partial<Record<Lang, string>>;
  summary_pro?: Partial<Record<Lang, string>>;
  summary_plain?: Partial<Record<Lang, string>>;
}

export interface Source {
  id: string;
  name: string;
  kind: SourceKind;
  method: FetchMethod;
  url: string;
  region: string | null;
  trust: SourceTrust;
  enabled: boolean;
  robots_checked: boolean;
  approved: boolean;
  terms_note: string | null;
  last_fetched_at: string | null;
  last_error: string | null;
}

export interface SourceInput {
  name: string;
  kind: SourceKind;
  method: FetchMethod;
  url: string;
  region?: string | null;
  trust: SourceTrust;
  terms_note?: string | null;
}

export type SourcePatch = Partial<
  Pick<Source, "name" | "url" | "region" | "trust" | "enabled" | "robots_checked" | "terms_note">
>;

export interface SourceTestResult {
  robots_allowed: boolean;
  documents: { url: string; title: string | null; published: string | null; preview: string }[];
  error: string | null;
}

export interface PipelineRun {
  id: string;
  kind: RunKind;
  status: string;
  started_at: string;
  finished_at: string | null;
  stats: Record<string, number | string> | null;
}

export interface ApiErrorBody {
  detail?: unknown;
}

// --- Pharmacy stock (step 7) ---------------------------------------------------------------
export type PharmacyRole = "owner" | "staff";
export type StockFlag = "expired" | "near_expiry" | "low_stock" | "recall";
export type BatchState = "ok" | "near_expiry" | "expired";
export type MovementReason = "receive" | "dispense" | "adjust" | "expire" | "recall_return";

export interface Pharmacy {
  id: string;
  name: string;
  licence_no: string | null;
  address: string | null;
  my_role: PharmacyRole | null;
}

export interface PharmacyMemberInfo {
  user_id: string;
  email: string;
  role: PharmacyRole;
}

export interface PharmacyDetail extends Pharmacy {
  members: PharmacyMemberInfo[];
}

export interface ProductLabel {
  product_id: string;
  medicine_id: string;
  generic_name: string | null;
  brand_name: string | null;
  dosage_form: string;
  strength: string;
  route: string;
}

export interface StockBatchInfo {
  id: string;
  batch_no: string;
  expiry_date: string;
  quantity: number;
  received_at: string | null;
  days_to_expiry: number;
  state: BatchState;
}

export interface StockRecall {
  news_item_id: string;
  headline: string | null;
  brand_name: string | null;
  source_url: string;
  published_at: string | null;
}

export interface StockRow extends ProductLabel {
  on_hand: number;
  expired_quantity: number;
  min_quantity: number;
  near_expiry_days: number;
  next_expiry: string | null;
  batches: StockBatchInfo[];
  flags: StockFlag[];
  recalls: StockRecall[];
}

export interface StockReport {
  pharmacy: Pharmacy;
  as_of: string;
  counts: Record<StockFlag, number>;
  items: StockRow[];
  disclaimer: string;
}

export interface DispenseResult {
  dispensed: number;
  from_batches: {
    batch_id: string;
    batch_no: string;
    expiry_date: string;
    quantity: number;
    left_in_batch: number;
  }[];
}

export interface WriteOffResult {
  units: number;
  items: (ProductLabel & { batch_id: string; batch_no: string; expiry_date: string; units: number })[];
}

export interface StockMovementInfo extends ProductLabel {
  id: string;
  at: string;
  reason: MovementReason;
  qty_delta: number;
  batch_id: string;
  batch_no: string;
  expiry_date: string;
  by: string | null;
}

export interface ReceiveInput {
  product_id: string;
  batch_no: string;
  expiry_date: string;
  quantity: number;
}
