"""Agent definitions: versioned prompt, output JSON schema, tools and effort per agent."""

from dataclasses import dataclass, field
from pathlib import Path

from app.models.enums import ClaimType, EventType

PROMPT_DIR = Path(__file__).parent / "prompts"


def _nullable(schema: dict) -> dict:
    return {"anyOf": [schema, {"type": "null"}]}


def _obj(props: dict) -> dict:
    return {
        "type": "object",
        "properties": props,
        "required": list(props),
        "additionalProperties": False,
    }


STR = {"type": "string"}
BILINGUAL = _obj({"en": STR, "km": STR})


@dataclass(frozen=True)
class ToolDef:
    name: str
    description: str
    input_schema: dict

    def as_api(self) -> dict:
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": self.input_schema,
            "strict": True,
        }


@dataclass(frozen=True)
class AgentSpec:
    name: str
    version: str
    system: str
    schema: dict
    effort: str = "medium"
    tools: tuple[ToolDef, ...] = field(default_factory=tuple)


def _load_prompt(name: str) -> tuple[str, str]:
    """Prompt files start with a front-matter block holding `version:`."""
    text = (PROMPT_DIR / f"{name}.md").read_text(encoding="utf-8")
    _, header, body = text.split("---", 2)
    meta = dict(line.split(":", 1) for line in header.strip().splitlines())
    return meta["version"].strip(), body.strip()


EXTRACTOR_SCHEMA = _obj(
    {
        "relevant": {"type": "boolean"},
        "event_type": _nullable({"type": "string", "enum": [e.value for e in EventType]}),
        "drug_name": _nullable(STR),
        "brand_name": _nullable(STR),
        "manufacturer": _nullable(STR),
        "region": _nullable(STR),
        "event_date": _nullable(STR),
        "recall_class": _nullable({"type": "string", "enum": ["I", "II", "III"]}),
        "claim_type": {"type": "string", "enum": [c.value for c in ClaimType]},
        "key_facts": {"type": "array", "items": STR},
    }
)

VERIFIER_SCHEMA = _obj(
    {
        "supported": {"type": "boolean"},
        "unsupported_fields": {"type": "array", "items": STR},
        "duplicate_of": _nullable(STR),
        "corroborated_by_url": _nullable(STR),
        "notes": STR,
    }
)

CLASSIFIER_SCHEMA = _obj(
    {
        "medicine_id": _nullable(STR),
        "atc_code": _nullable(STR),
        "icd11_codes": {"type": "array", "items": STR},
        "is_urgent": {"type": "boolean"},
        "clinical_change": {"type": "boolean"},
        "rationale": STR,
    }
)

SUMMARIZER_SCHEMA = _obj(
    {"headline": BILINGUAL, "summary_pro": BILINGUAL, "summary_plain": BILINGUAL}
)

TREND_SCHEMA = _obj({"narrative": BILINGUAL, "highlights": {"type": "array", "items": STR}})

LOOKUP_MEDICINE = ToolDef(
    name="lookup_medicine",
    description=(
        "Search MediGuide's medicine catalogue by generic (INN) or brand name. Returns up to 5 "
        "matches with id, generic_name, brand_names, atc_codes and indication_icd11_codes. "
        "Call it once per name you need to resolve; an empty list means no match."
    ),
    input_schema=_obj({"name": STR}),
)

LOOKUP_ICD11 = ToolDef(
    name="lookup_icd11",
    description=(
        "Search ICD-11 conditions in MediGuide by words in the English title, for example "
        "'hypertension'. Returns up to 5 matches with code and title."
    ),
    input_schema=_obj({"query": STR}),
)


def _spec(name: str, schema: dict, effort: str, tools: tuple[ToolDef, ...] = ()) -> AgentSpec:
    version, system = _load_prompt(name)
    return AgentSpec(
        name=name, version=version, system=system, schema=schema, effort=effort, tools=tools
    )


EXTRACTOR = _spec("extractor", EXTRACTOR_SCHEMA, "medium")
VERIFIER = _spec("verifier", VERIFIER_SCHEMA, "high")
CLASSIFIER = _spec("classifier", CLASSIFIER_SCHEMA, "medium", (LOOKUP_MEDICINE, LOOKUP_ICD11))
SUMMARIZER = _spec("summarizer", SUMMARIZER_SCHEMA, "medium")
TREND_ANALYST = _spec("trend_analyst", TREND_SCHEMA, "medium")

# Deterministic agents carry a rules version so every audit row says which logic ran.
COLLECTOR_VERSION = "collector-rules-v1"
VERIFIER_RULES_VERSION = "verifier-rules-v1"
PUBLISHER_VERSION = "publisher-gate-v1"
