"""Starter ICD-11 entities, diseases, treatment methods, patient-type guides and reference
topics. Draft content for development; a pharmacist-reviewer must check it before launch.
ICD-11 codes are MMS codes and should be confirmed in the WHO ICD-11 browser.
"""

# ICD-11 MMS code -> English title
ICD11 = {
    "5A00": "Hypothyroidism",
    "5A02.0": "Graves disease",
    "5A10": "Type 1 diabetes mellitus",
    "5A11": "Type 2 diabetes mellitus",
    "5C80.0": "Hypercholesterolaemia",
    "3A00": "Iron deficiency anaemia",
    "BA00": "Essential hypertension",
    "BA40": "Angina pectoris",
    "BC81.3": "Atrial fibrillation",
    "BD10": "Congestive heart failure",
    "BD71": "Deep vein thrombosis",
    "BB00": "Pulmonary thromboembolism",
    "DA22": "Gastro-oesophageal reflux disease",
    "DA63": "Duodenal ulcer",
    "1F28": "Dermatophytosis",
    "1F23.1": "Vulvovaginal candidosis",
    "1F00": "Herpes simplex infections",
    "1F40": "Malaria due to Plasmodium falciparum",
    "1F41": "Malaria due to Plasmodium vivax",
    "1G04": "Scabies",
    "1B10": "Tuberculosis of the respiratory system",
    "CA08.0": "Allergic rhinitis",
    "CA22": "Chronic obstructive pulmonary disease",
    "CA23": "Asthma",
    "CA40": "Pneumonia",
    "GC08": "Urinary tract infection, site not specified",
    "GA90": "Benign prostatic hyperplasia",
    "HA01.1": "Male erectile dysfunction",
    "EA80": "Atopic eczema",
    "EA90": "Psoriasis",
    "ED80": "Acne",
    "FA20": "Rheumatoid arthritis",
    "FA25": "Gout",
    "2A20.0": "Chronic myeloid leukaemia",
    "2C6Z": "Malignant neoplasms of breast, unspecified",
    "6A20": "Schizophrenia",
    "6A70": "Single episode depressive disorder",
    "6B00": "Generalised anxiety disorder",
    "8A00.0": "Parkinson disease",
    "8A60": "Epilepsy or seizures",
    "8A80": "Migraine",
    "9C61": "Glaucoma",
}

# Shared references (key -> fields). "label:<name>" references are created per medicine.
REFERENCES = {
    "who_eml": {
        "kind": "who",
        "title": "WHO Model List of Essential Medicines, 23rd list (2023)",
        "publisher": "World Health Organization",
        "url": "https://www.who.int/publications/i/item/WHO-MHP-HPS-EML-2023.02",
    },
    "who_htn": {
        "kind": "guideline",
        "title": "Guideline for the pharmacological treatment of hypertension in adults (2021)",
        "publisher": "World Health Organization",
        "url": "https://www.who.int/publications/i/item/9789240033986",
    },
    "who_malaria": {
        "kind": "guideline",
        "title": "WHO guidelines for malaria",
        "publisher": "World Health Organization",
        "url": "https://www.who.int/publications/i/item/guidelines-for-malaria",
    },
    "who_formulary": {
        "kind": "who",
        "title": "WHO Model Formulary 2008",
        "publisher": "World Health Organization",
        "url": "https://www.who.int/publications/i/item/9789241547659",
    },
    "icd11": {
        "kind": "who",
        "title": "ICD-11 for Mortality and Morbidity Statistics",
        "publisher": "World Health Organization",
        "url": "https://icd.who.int/browse/latest-release/mms/en",
    },
}

TREATMENT_METHODS = [
    ("medicine", "Medicines", "Drug therapy chosen for the condition and the person."),
    ("surgery", "Surgery", "Operative treatment to remove, repair or replace tissue."),
    ("procedure", "Procedures", "Non-surgical interventions such as catheter procedures."),
    ("radiation", "Radiation therapy", "Ionising radiation to destroy diseased cells."),
    (
        "immuno_biologic",
        "Immunotherapy and biologics",
        "Antibodies, proteins and other "
        "biological products that act on the immune system or a disease target.",
    ),
    (
        "gene_cell",
        "Gene and cell therapy",
        "Modified cells or genetic material, such as CAR-T cells.",
    ),
    (
        "rehab",
        "Rehabilitation",
        "Physiotherapy, occupational and speech therapy to restore function.",
    ),
    (
        "psychological",
        "Psychological therapy",
        "Talking therapies such as cognitive behavioural therapy.",
    ),
    (
        "lifestyle",
        "Lifestyle changes",
        "Diet, physical activity, sleep, stopping smoking and limiting alcohol.",
    ),
    ("device", "Medical devices", "Devices such as inhaler spacers, glucose meters, pacemakers."),
    ("supportive", "Supportive care", "Fluids, nutrition, symptom control and nursing care."),
    (
        "complementary",
        "Complementary approaches",
        "Approaches used alongside standard care; check evidence and interactions.",
    ),
]

# disease ICD code -> details
DISEASES = {
    "5A11": {
        "overview": "A long-term condition where the body does not use insulin well, so blood "
        "glucose stays high. Over time it can damage the heart, kidneys, eyes and nerves.",
        "healing_stages": "Diagnosis and education; reaching glucose targets; long-term "
        "control with regular checks for complications.",
        "recovery_factors": "Healthy diet, regular activity, weight loss where needed, taking "
        "medicines as prescribed, foot and eye checks.",
        "treatments": [
            ("control", "lifestyle", "Diet, activity and weight management are first steps."),
            ("control", "medicine", "Metformin is usually first; others are added if needed."),
            ("prevent", "device", "Glucose meters support self-monitoring."),
        ],
        "classes": [("A10BA", "first"), ("A10BB", "second"), ("A10AE", "second")],
        "ref": "who_eml",
    },
    "BA00": {
        "overview": "Persistently raised blood pressure with no single identifiable cause. It "
        "raises the risk of stroke, heart attack and kidney disease.",
        "healing_stages": "Confirm with repeated readings; start lifestyle change and "
        "medicines; review until target is reached, then regularly.",
        "recovery_factors": "Less salt, regular activity, healthy weight, limited alcohol, no "
        "smoking, regular blood pressure checks.",
        "treatments": [
            ("control", "lifestyle", "Salt reduction and activity lower blood pressure."),
            (
                "control",
                "medicine",
                "WHO suggests a thiazide-like diuretic, ACE inhibitor or "
                "ARB, or a long-acting dihydropyridine calcium channel blocker as first line.",
            ),
        ],
        "classes": [
            ("C08CA", "first"),
            ("C09AA", "first"),
            ("C09CA", "first"),
            ("C07AB", "second"),
        ],
        "ref": "who_htn",
    },
    "CA23": {
        "overview": "Long-term inflammation of the airways causing wheeze, breathlessness, "
        "chest tightness and cough that vary over time.",
        "healing_stages": "Relieve attacks; prevent attacks with controller medicine; step "
        "treatment up or down by control.",
        "recovery_factors": "Correct inhaler technique, avoiding triggers and smoke, a written "
        "action plan.",
        "treatments": [
            ("relieve", "medicine", "Inhaled bronchodilator for symptoms."),
            ("control", "medicine", "Inhaled corticosteroid to reduce inflammation."),
            ("control", "device", "A spacer improves inhaler delivery, especially in children."),
        ],
        "classes": [("R03AC", "first"), ("R03BA", "first"), ("R03DC", "adjunct")],
        "ref": "who_eml",
    },
    "1F40": {
        "overview": "A parasitic infection spread by mosquitoes. Plasmodium falciparum can "
        "become severe quickly and is a medical emergency.",
        "healing_stages": "Rapid diagnostic test or microscopy; start treatment the same day; "
        "watch for danger signs; complete the full course.",
        "recovery_factors": "Early treatment, full course, fluids and rest, insecticide-treated "
        "bed nets to prevent reinfection.",
        "treatments": [
            (
                "cure",
                "medicine",
                "Artemisinin-based combination therapy for uncomplicated falciparum malaria.",
            ),
            ("prevent", "lifestyle", "Insecticide-treated bed nets and repellents."),
            (
                "relieve",
                "supportive",
                "Fever control and fluids; severe malaria needs hospital care.",
            ),
        ],
        "classes": [("P01BF", "first")],
        "ref": "who_malaria",
    },
    "FA25": {
        "overview": "Inflammatory arthritis caused by urate crystals in a joint, often the big "
        "toe, with sudden severe pain.",
        "healing_stages": "Treat the attack; once settled, consider urate-lowering therapy to "
        "prevent further attacks.",
        "recovery_factors": "Fewer sugary drinks and less alcohol, healthy weight, hydration.",
        "treatments": [
            ("relieve", "medicine", "NSAID, colchicine or a corticosteroid for an attack."),
            ("prevent", "medicine", "Allopurinol lowers uric acid to prevent attacks."),
            ("prevent", "lifestyle", "Reduce alcohol and sugary drinks."),
        ],
        "classes": [("M01AE", "first"), ("M04AC", "first"), ("M04AA", "first")],
        "ref": "who_formulary",
    },
    "6A70": {
        "overview": "A period of low mood or loss of interest for at least two weeks, with "
        "changes in sleep, appetite, energy or concentration.",
        "healing_stages": "Assessment including safety; treatment; response usually within "
        "weeks; continue to prevent relapse.",
        "recovery_factors": "Support from family and friends, activity, sleep routine, "
        "psychological therapy, continuing medicine as advised.",
        "treatments": [
            ("cure", "psychological", "Psychological therapy such as CBT."),
            ("control", "medicine", "Antidepressants for moderate to severe depression."),
            ("relieve", "lifestyle", "Physical activity and a regular routine."),
        ],
        "classes": [("N06AB", "first"), ("N06AA", "second")],
        "ref": "who_formulary",
    },
    "FA20": {
        "overview": "An autoimmune disease causing joint inflammation, pain and stiffness that "
        "can damage joints if untreated.",
        "healing_stages": "Early diagnosis; start disease-modifying therapy; adjust until "
        "remission or low disease activity.",
        "recovery_factors": "Early treatment, exercise, physiotherapy, not smoking.",
        "treatments": [
            ("control", "medicine", "Methotrexate is the usual first disease-modifying drug."),
            ("control", "immuno_biologic", "Biologics such as TNF inhibitors if needed."),
            ("rehabilitate", "rehab", "Physiotherapy and occupational therapy."),
        ],
        "classes": [("L04AX", "first"), ("L04AB", "second"), ("M01AE", "adjunct")],
        "ref": "who_eml",
    },
    "2C6Z": {
        "overview": "Cancer arising in breast tissue. Treatment depends on stage and tumour "
        "type, such as hormone receptor or HER2 status.",
        "healing_stages": "Diagnosis and staging; surgery and other treatment; follow-up "
        "and survivorship care.",
        "recovery_factors": "Completing treatment, physical activity, emotional support.",
        "treatments": [
            ("cure", "surgery", "Surgery to remove the tumour."),
            ("cure", "radiation", "Radiotherapy after breast-conserving surgery."),
            ("cure", "medicine", "Hormone therapy for receptor-positive disease."),
            ("cure", "immuno_biologic", "Anti-HER2 antibodies for HER2-positive disease."),
            ("palliate", "supportive", "Symptom control and palliative care in advanced disease."),
        ],
        "classes": [("L02BA", "first"), ("L01FD", "first")],
        "ref": "who_eml",
    },
}

# patient_type -> (title, body, linked disease ICD codes)
PATIENT_GUIDES = {
    "children": (
        "Medicines in children",
        "Doses are based on weight or age. Use an oral syringe for liquids. Some "
        "medicines are not used in children, such as aspirin under 16 and doxycycline "
        "under 8. Check the formulation before giving.",
        ["CA23"],
    ),
    "elderly": (
        "Medicines in older adults",
        "Kidney and liver function fall with age, and many people take several "
        "medicines. Start low, go slow, review regularly, and watch for falls, "
        "confusion and low blood pressure.",
        ["BA00"],
    ),
    "pregnancy": (
        "Pregnancy and breastfeeding",
        "Some medicines can harm the baby, such as ACE inhibitors, valproate, "
        "warfarin and statins. Folic acid is advised before and in early pregnancy. "
        "Check every medicine, including herbal products.",
        [],
    ),
    "renal": (
        "Kidney impairment",
        "Many medicines are cleared by the kidneys. Check eGFR, adjust doses (for "
        "example metformin, enoxaparin, aciclovir) and avoid NSAIDs where possible.",
        ["5A11"],
    ),
    "hepatic": (
        "Liver impairment",
        "Liver disease changes how medicines are processed. Paracetamol needs lower "
        "doses; some medicines are avoided. Watch for confusion and bleeding.",
        [],
    ),
    "chronic": (
        "Long-term conditions",
        "Regular reviews, a current medicine list and simple routines help people "
        "take medicines as intended.",
        ["5A11", "BA00", "CA23"],
    ),
    "emergency": (
        "Emergency care",
        "In an emergency, call the local emergency number. Antidotes such as "
        "naloxone and acetylcysteine are used by trained staff.",
        [],
    ),
    "icu": (
        "Critical care",
        "Doses change with organ failure, fluids and dialysis. Interactions and "
        "line compatibility need pharmacist review.",
        [],
    ),
    "immunocompromised": (
        "Weakened immune system",
        "Infections can be severe. Avoid live vaccines during "
        "immunosuppressive treatment and screen for TB before TNF "
        "inhibitors.",
        ["FA20"],
    ),
    "mental_health": (
        "Mental health",
        "Some medicines take weeks to work. Watch for suicidal thoughts early "
        "on and for interactions that cause serotonin syndrome.",
        ["6A70"],
    ),
    "palliative": (
        "Palliative care",
        "The goal is comfort. Opioids, laxatives and anti-sickness medicines are "
        "used to control symptoms.",
        ["2C6Z"],
    ),
    "allergy_pgx": (
        "Allergy and pharmacogenomics",
        "Record allergies clearly. Some genes change risk: HLA-B*15:02 with "
        "carbamazepine, HLA-B*58:01 with allopurinol, CYP2C19 with clopidogrel, "
        "G6PD with primaquine.",
        [],
    ),
}

REFERENCE_TOPICS = [
    (
        "pharmacology",
        "what-is-pharmacology",
        "Pharmacology",
        "How medicines act on the body (pharmacodynamics) and how the body handles them "
        "(pharmacokinetics).",
    ),
    (
        "pk_adme",
        "adme",
        "Pharmacokinetics: ADME",
        "Absorption, distribution, metabolism and excretion determine how much medicine reaches "
        "its target and for how long.",
    ),
    (
        "pharmaceutics",
        "dosage-forms",
        "Pharmaceutics and dosage forms",
        "How formulation, such as tablets, modified release or injections, changes the way a "
        "medicine is released and absorbed.",
    ),
    (
        "clinical_pharmacy",
        "medication-review",
        "Clinical pharmacy and medication review",
        "Structured review of all medicines to check need, effect, safety and adherence.",
    ),
    (
        "pgx",
        "pharmacogenomics",
        "Pharmacogenomics",
        "How genetic differences change drug response, for example CYP2C19 and clopidogrel.",
    ),
    (
        "toxicology_pv",
        "pharmacovigilance",
        "Toxicology and pharmacovigilance",
        "Detecting, assessing and preventing adverse effects, including reporting suspected "
        "reactions to the national regulator.",
    ),
]
