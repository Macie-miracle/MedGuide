"""Deterministic stand-in for Claude, for tests and the offline sample run.

It follows the same interface and output schemas as `ClaudeLLM` and calls the same tools, but
its "reasoning" is keyword rules. Outputs are plainly worse than the real model and Khmer text
is left empty (the API falls back to English). Never enable it in production.
"""

import re

from sqlalchemy import select

from app.agents.llm import LLMResult
from app.agents.specs import AgentSpec
from app.agents.tools import ToolHandler

MODEL = "fake-llm-v1"

EVENT_KEYWORDS = [
    ("recall", "recall"),
    ("shortage", "shortage"),
    ("new indication", "new_indication"),
    ("boxed warning", "safety_warning"),
    ("safety communication", "safety_warning"),
    ("safety warning", "safety_warning"),
    ("approv", "approval"),
    ("price", "price_change"),
    ("launch", "launch"),
    ("trial", "trial_result"),
    ("generic", "patent_generic"),
]
REGIONS = [
    ("fda", "US"),
    ("european medicines agency", "EU"),
    ("ema ", "EU"),
    ("mhra", "GB"),
    ("cambodia", "KH"),
    ("ddf", "KH"),
]
MARKETING_WORDS = ("best-in-class", "breakthrough", "number one", "#1", "revolutionary")
MONTHS = "January February March April May June July August September October November December"
MONTH_NO = {m: i + 1 for i, m in enumerate(MONTHS.split())}


def _vocab() -> dict[str, str]:
    """name (generic or brand, lower case) -> generic name, from the catalogue."""
    from app.core.db import SessionLocal
    from app.models import Brand, Medicine

    with SessionLocal() as db:
        names = {m.lower(): m.lower() for m in db.scalars(select(Medicine.generic_name))}
        rows = db.execute(
            select(Brand.brand_name, Medicine.generic_name).join(
                Medicine, Medicine.id == Brand.medicine_id
            )
        )
        for brand, generic in rows:
            names[brand.lower()] = generic.lower()
    return names


def _find_date(text: str) -> str | None:
    m = re.search(r"\b(20\d\d)-(\d\d)-(\d\d)\b", text)
    if m:
        return m.group(0)
    m = re.search(r"\b(20\d\d)(\d\d)(\d\d)\b", text)
    if m:
        return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
    m = re.search(rf"\b({MONTHS.replace(' ', '|')}) (\d{{1,2}}), (20\d\d)\b", text)
    if m:
        return f"{m.group(3)}-{MONTH_NO[m.group(1)]:02d}-{int(m.group(2)):02d}"
    return None


class FakeLLM:
    def __init__(self, vocab: dict[str, str] | None = None) -> None:
        self._vocab = vocab

    @property
    def vocab(self) -> dict[str, str]:
        if self._vocab is None:
            self._vocab = _vocab()
        return self._vocab

    def run(self, spec: AgentSpec, payload: dict, tools: ToolHandler | None = None) -> LLMResult:
        handler = getattr(self, f"_{spec.name}")
        calls: list[dict] = []

        def call(name: str, args: dict) -> dict:
            calls.append({"name": name, "input": args})
            return tools(name, args) if tools else {"matches": []}

        return LLMResult(output=handler(payload, call), model=MODEL, tool_calls=calls)

    # --- agents -------------------------------------------------------------------------
    def _extractor(self, p: dict, call) -> dict:
        doc = p["source_document"]
        low = doc.lower()
        event = next((e for k, e in EVENT_KEYWORDS if k in low), None)
        drug = brand = None
        for name in sorted(self.vocab, key=len, reverse=True):
            if re.search(rf"\b{re.escape(name)}\b", low):
                drug = self.vocab[name]
                if name != drug:
                    brand = name.title()
                break
        relevant = bool(event and drug)
        region = next((r for k, r in REGIONS if k in low), None)
        cls = re.search(r"class (iii|ii|i)\b", low)
        marketing = any(w in low for w in MARKETING_WORDS) or p["source"]["trust"] == "marketing"
        sentences = [
            s.strip()
            for s in re.split(r"(?<=[.!?])\s+|\n", doc)
            if s.strip() and not s.startswith(("Title:", "URL:"))
        ]
        facts = [s[:200] for s in sentences if drug and drug in s.lower()][:4]
        return {
            "relevant": relevant,
            "event_type": event if relevant else None,
            "drug_name": drug if relevant else None,
            "brand_name": brand if relevant else None,
            "manufacturer": None,
            "region": region if relevant else None,
            "event_date": _find_date(doc) if relevant else None,
            "recall_class": cls.group(1).upper() if (relevant and cls) else None,
            "claim_type": "marketing_claim" if marketing else "regulatory_fact",
            "key_facts": facts,
        }

    def _verifier(self, p: dict, call) -> dict:
        ex, low = p["extraction"], p["source_document"].lower()
        missing = []
        if ex.get("drug_name") and ex["drug_name"] not in low and not ex.get("brand_name"):
            missing.append("drug_name")
        date = ex.get("event_date")
        if date and date not in low and _find_date(p["source_document"]) != date:
            missing.append("event_date")
        dup = corroborated = None
        for c in p.get("candidates", []):
            if c.get("event_date") and c["event_date"] == date:
                dup = c["id"]
                corroborated = c["url"]
                break
        return {
            "supported": not missing,
            "unsupported_fields": missing,
            "duplicate_of": dup,
            "corroborated_by_url": corroborated,
            "notes": "Rule-based check (fake LLM): drug name and date found in the source text."
            if not missing
            else f"Not found in source text: {', '.join(missing)}.",
        }

    def _classifier(self, p: dict, call) -> dict:
        ev = p["event"]
        found = call("lookup_medicine", {"name": ev.get("drug_name") or ""})["matches"]
        med = found[0] if found else None
        atc = max(med["atc_codes"], key=len) if med and med["atc_codes"] else None
        facts = " ".join(p.get("key_facts", [])).lower()
        urgent = ev.get("recall_class") == "I" or any(
            w in facts for w in ("death", "serious", "contamina", "life-threatening")
        )
        return {
            "medicine_id": med["id"] if med else None,
            "atc_code": atc,
            "icd11_codes": med["indication_icd11_codes"][:3] if med else [],
            "is_urgent": urgent,
            "clinical_change": ev["event_type"] in ("new_indication", "safety_warning"),
            "rationale": "Matched by catalogue name lookup (fake LLM).",
        }

    def _summarizer(self, p: dict, call) -> dict:
        ev = p["event"]
        drug = (ev.get("brand_name") or ev.get("drug_name") or "a medicine").strip()
        what = ev["event_type"].replace("_", " ")
        src = ev.get("source_name", "the source")
        facts = " ".join(p.get("key_facts", [])[:2])
        return {
            "headline": {"en": f"{what.capitalize()}: {drug}", "km": ""},
            "summary_pro": {"en": f"According to {src}: {facts}".strip(), "km": ""},
            "summary_plain": {
                "en": f"There is a {what} notice about {drug}. Do not stop taking your medicine "
                "without advice. Ask your pharmacist or doctor.",
                "km": "",
            },
        }

    def _trend_analyst(self, p: dict, call) -> dict:
        now, before = p["this_period"], p["previous_period"]
        total, prev = now.get("total", 0), before.get("total", 0)
        top = sorted(now.get("by_event_type", {}).items(), key=lambda kv: -kv[1])[:3]
        lines = [f"{k}: {v}" for k, v in top]
        text = f"{total} medicine events this period (previous period: {prev})."
        if total < 5:
            text += " Counts are too small to show a trend."
        return {"narrative": {"en": text, "km": ""}, "highlights": lines}

    # --- assistant ----------------------------------------------------------------------
    def _assistant(self, p: dict, call, public: bool) -> dict:
        q = p["question"].lower()
        if public and re.search(r"how (much|many).*(should|can) i (take|give)|my dose", q):
            return {
                "answer": "I can't tell you your dose. Ask your pharmacist [1].",
                "cited": [1],
                "refusal": "personal_dosing",
                "suggest_professional": True,
            }
        if re.search(r"do i have|what do i have|diagnose", q):
            return {
                "answer": "I can't diagnose. Please see a doctor.",
                "cited": [],
                "refusal": "diagnosis",
                "suggest_professional": True,
            }
        words = {w for w in re.findall(r"[a-z]{4,}", q)}
        best = max(
            p["sources"],
            key=lambda s: len(words & set(re.findall(r"[a-z]{4,}", s["text"].lower()))),
        )
        first = re.split(r"(?<=[.:])\s", best["text"], maxsplit=1)[0]
        return {
            "answer": f"{first} [{best['n']}]",
            "cited": [best["n"]],
            "refusal": None,
            "suggest_professional": public,
        }

    def _assistant_public(self, p: dict, call) -> dict:
        return self._assistant(p, call, public=True)

    def _assistant_professional(self, p: dict, call) -> dict:
        return self._assistant(p, call, public=False)
