import type { Lang } from "./types";

// Display labels for API enum values. Khmer is a first draft (see i18n.ts).
type Labels = Record<string, { en: string; km: string }>;

export const LEGAL_STATUS: Labels = {
  otc: { en: "Over the counter", km: "លក់ដោយគ្មានវេជ្ជបញ្ជា" },
  pharmacy_only: { en: "Pharmacy only", km: "លក់តែនៅឱសថស្ថាន" },
  rx: { en: "Prescription only", km: "ត្រូវការវេជ្ជបញ្ជា" },
  controlled: { en: "Controlled", km: "ឱសថត្រួតពិនិត្យ" },
};

export const TECHNOLOGY: Labels = {
  small_molecule: { en: "Small molecule", km: "ម៉ូលេគុលតូច" },
  biologic: { en: "Biologic", km: "ជីវសាស្ត្រ" },
  vaccine: { en: "Vaccine", km: "វ៉ាក់សាំង" },
  cell_gene: { en: "Cell or gene therapy", km: "ការព្យាបាលកោសិកា ឬហ្សែន" },
};

export const SEVERITY: Labels = {
  contraindicated: { en: "Contraindicated", km: "ហាមប្រើ" },
  major: { en: "Major", km: "ធ្ងន់ធ្ងរ" },
  moderate: { en: "Moderate", km: "មធ្យម" },
  minor: { en: "Minor", km: "តិចតួច" },
};

export const STATEMENT_KIND: Labels = {
  contraindication: { en: "Contraindications", km: "ករណីហាមប្រើ" },
  side_effect: { en: "Side effects", km: "ផលរំខាន" },
  warning: { en: "Warnings", km: "ការព្រមាន" },
  storage: { en: "Storage", km: "ការរក្សាទុក" },
  dosing_note: { en: "Dosing notes", km: "កំណត់ចំណាំកម្រិតថ្នាំ" },
};

export const POPULATION: Labels = {
  children: { en: "Children", km: "កុមារ" },
  elderly: { en: "Older people", km: "មនុស្សចាស់" },
  pregnancy: { en: "Pregnancy", km: "ស្ត្រីមានផ្ទៃពោះ" },
  breastfeeding: { en: "Breastfeeding", km: "ការបំបៅដោះកូន" },
  renal: { en: "Kidney impairment", km: "ខ្សោយតម្រងនោម" },
  hepatic: { en: "Liver impairment", km: "ខ្សោយថ្លើម" },
};

export const PATIENT_TYPE: Labels = {
  ...POPULATION,
  chronic: { en: "Chronic disease", km: "ជំងឺរ៉ាំរ៉ៃ" },
  emergency: { en: "Emergency", km: "សង្គ្រោះបន្ទាន់" },
  icu: { en: "Intensive care", km: "សង្គ្រោះពិសេស" },
  immunocompromised: { en: "Weak immune system", km: "ប្រព័ន្ធភាពស៊ាំខ្សោយ" },
  mental_health: { en: "Mental health", km: "សុខភាពផ្លូវចិត្ត" },
  palliative: { en: "Palliative care", km: "ការថែទាំបន្ធូរបន្ថយ" },
  allergy_pgx: { en: "Allergy and pharmacogenomics", km: "អាឡែហ្ស៊ី និងឱសថហ្សែនវិទ្យា" },
};

export const TREATMENT_GOAL: Labels = {
  prevent: { en: "Prevent", km: "បង្ការ" },
  cure: { en: "Cure", km: "ព្យាបាលឱ្យជា" },
  control: { en: "Control", km: "គ្រប់គ្រង" },
  relieve: { en: "Relieve", km: "បន្ធូរបន្ថយ" },
  rehabilitate: { en: "Rehabilitate", km: "ស្តារនីតិសម្បទា" },
  palliate: { en: "Palliate", km: "ថែទាំបន្ធូរបន្ថយ" },
};

export const TREATMENT_CATEGORY: Labels = {
  medicine: { en: "Medicines", km: "ឱសថ" },
  surgery: { en: "Surgery", km: "វះកាត់" },
  procedure: { en: "Procedures", km: "នីតិវិធី" },
  radiation: { en: "Radiation", km: "វិទ្យុសកម្ម" },
  immuno_biologic: { en: "Immuno and biologic therapy", km: "ការព្យាបាលភាពស៊ាំ និងជីវសាស្ត្រ" },
  gene_cell: { en: "Gene and cell therapy", km: "ការព្យាបាលហ្សែន និងកោសិកា" },
  rehab: { en: "Rehabilitation", km: "ស្តារនីតិសម្បទា" },
  psychological: { en: "Psychological", km: "ចិត្តសាស្ត្រ" },
  lifestyle: { en: "Lifestyle", km: "របៀបរស់នៅ" },
  device: { en: "Medical devices", km: "ឧបករណ៍វេជ្ជសាស្ត្រ" },
  supportive: { en: "Supportive care", km: "ការថែទាំគាំទ្រ" },
  complementary: { en: "Complementary", km: "ការព្យាបាលបំពេញបន្ថែម" },
};

export const SCIENCE: Labels = {
  pharmacology: { en: "Pharmacology", km: "ឱសថវិទ្យា" },
  pk_adme: { en: "Pharmacokinetics (ADME)", km: "ឱសថចលនវិទ្យា (ADME)" },
  pharmaceutics: { en: "Pharmaceutics", km: "ឱសថបច្ចេកទេស" },
  clinical_pharmacy: { en: "Clinical pharmacy", km: "ឱសថសាស្ត្រគ្លីនិក" },
  pgx: { en: "Pharmacogenomics", km: "ឱសថហ្សែនវិទ្យា" },
  toxicology_pv: { en: "Toxicology and pharmacovigilance", km: "ពុលវិទ្យា និងការឃ្លាំមើលឱសថ" },
};

export const EVENT_TYPE: Labels = {
  approval: { en: "New approval", km: "ការអនុញ្ញាតថ្មី" },
  new_indication: { en: "New indication", km: "ការចង្អុលបង្ហាញថ្មី" },
  recall: { en: "Recall", km: "ការប្រមូលត្រឡប់" },
  safety_warning: { en: "Safety warning", km: "ការព្រមានសុវត្ថិភាព" },
  shortage: { en: "Shortage", km: "កង្វះខាត" },
  price_change: { en: "Price change", km: "ការប្តូរតម្លៃ" },
  launch: { en: "Launch", km: "ការដាក់លក់" },
  trial_result: { en: "Trial result", km: "លទ្ធផលសាកល្បង" },
  patent_generic: { en: "Patent or generic entry", km: "ប៉ាតង់ ឬឱសថជំនួស" },
};

export const CONFIDENCE: Labels = {
  high: { en: "High", km: "ខ្ពស់" },
  medium: { en: "Medium", km: "មធ្យម" },
  low: { en: "Low", km: "ទាប" },
};

export const SUBSCRIPTION_TARGET: Labels = {
  atc_group: { en: "ATC group", km: "ក្រុម ATC" },
  brand: { en: "Brand", km: "ម៉ាកយីហោ" },
  disease: { en: "Disease (ICD-11)", km: "ជំងឺ (ICD-11)" },
  manufacturer: { en: "Manufacturer", km: "ក្រុមហ៊ុនផលិត" },
};

export const CHANNEL: Labels = {
  push: { en: "Push", km: "Push" },
  email: { en: "Email", km: "អ៊ីមែល" },
  in_app: { en: "In app", km: "ក្នុងកម្មវិធី" },
};

export const ROLE: Labels = {
  admin: { en: "Admin", km: "អ្នកគ្រប់គ្រង" },
  pharmacist_reviewer: { en: "Pharmacist reviewer", km: "ឱសថការីត្រួតពិនិត្យ" },
  professional: { en: "Professional", km: "អ្នកជំនាញ" },
  public: { en: "Public", km: "សាធារណៈ" },
};

export const REVIEW_REASON: Labels = {
  low_confidence: { en: "Low confidence", km: "ទំនុកចិត្តទាប" },
  clinical_change: { en: "Clinical data change", km: "ការផ្លាស់ប្តូរទិន្នន័យគ្លីនិក" },
  sponsored: { en: "Sponsored content", km: "មាតិកាឧបត្ថម្ភ" },
  post_publish: { en: "Check after publishing", km: "ពិនិត្យក្រោយការបោះពុម្ព" },
};

/** Label for an enum value; falls back to a readable form of the raw value. */
export function label(table: Labels, value: string | null | undefined, lang: Lang): string {
  if (!value) return "";
  const entry = table[value];
  if (entry) return entry[lang] || entry.en;
  const words = value.replace(/_/g, " ");
  return words.charAt(0).toUpperCase() + words.slice(1);
}
