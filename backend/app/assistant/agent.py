"""Answer one question: guardrails, retrieval, Claude, citation checks."""

import re
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy.orm import Session

from app.agents.llm import LLM, get_llm
from app.agents.specs import STR, AgentSpec, _nullable, _obj
from app.assistant import guardrails
from app.assistant.embeddings import Embedder
from app.assistant.retrieve import Hit, retrieve
from app.core.config import get_settings
from app.models.enums import Mode

PROMPTS = Path(__file__).parent / "prompts"
REFUSALS = ["personal_dosing", "diagnosis", "off_topic", "not_in_sources"]
ANSWER_SCHEMA = _obj(
    {
        "answer": STR,
        "cited": {"type": "array", "items": {"type": "integer"}},
        "refusal": _nullable({"type": "string", "enum": REFUSALS}),
        "suggest_professional": {"type": "boolean"},
    }
)
CITE = re.compile(r"\[(\d+)\]")

FALLBACK = {
    "not_in_sources": {
        "en": "I couldn't find this in MediGuide's sources. Please ask a pharmacist or doctor.",
        "km": "ខ្ញុំរកមិនឃើញព័ត៌មាននេះនៅក្នុងប្រភពរបស់ MediGuide ទេ។ សូមសួរឱសថការី ឬគ្រូពេទ្យ។",
    },
    "personal_dosing": {
        "en": "I can't tell you how much to take. The right dose depends on you, so please "
        "follow your doctor's or pharmacist's advice and the medicine's leaflet.",
        "km": "ខ្ញុំមិនអាចប្រាប់កម្រិតថ្នាំដែលអ្នកគួរលេបបានទេ។ សូមធ្វើតាមដំបូន្មានគ្រូពេទ្យ ឬឱសថការី និងសន្លឹកណែនាំថ្នាំ។",
    },
}


def _spec(mode: Mode) -> AgentSpec:
    name = "assistant_public" if mode == Mode.public else "assistant_professional"
    _, header, body = (PROMPTS / f"{name}.md").read_text(encoding="utf-8").split("---", 2)
    version = header.split("version:", 1)[1].strip()
    return AgentSpec(
        name=name, version=version, system=body.strip(), schema=ANSWER_SCHEMA, effort="medium"
    )


SPECS = {m: _spec(m) for m in Mode}


@dataclass
class Answer:
    text: str
    citations: list[dict] = field(default_factory=list)
    refusal: str | None = None
    suggest_professional: bool = False
    emergency: bool = False
    model: str | None = None
    prompt_version: str | None = None
    chunk_ids: list[str] = field(default_factory=list)


def _citation(n: int, hit: Hit) -> dict:
    c = hit.chunk.citation or {}
    return {
        "n": n,
        "title": hit.chunk.title,
        "entity_type": hit.chunk.entity_type,
        "app_link": c.get("app_link"),
        "sources": c.get("sources", []),
        "verified_on": c.get("verified_on"),
    }


def answer(
    db: Session,
    question: str,
    *,
    mode: Mode,
    lang: str,
    history: list[dict] | None = None,
    llm: LLM | None = None,
    embedder: Embedder | None = None,
) -> Answer:
    s = get_settings()
    if guardrails.is_emergency(question):
        return Answer(
            guardrails.emergency_reply(question, lang), emergency=True, suggest_professional=True
        )
    hits = retrieve(db, question, mode, lang, k=s.assistant_top_k, embedder=embedder)
    if not hits:
        return Answer(
            FALLBACK["not_in_sources"][lang], refusal="not_in_sources", suggest_professional=True
        )
    spec = SPECS[mode]
    turns = (history or [])[-2 * s.assistant_history_turns :]
    payload = {
        "language": lang,
        "conversation": [{"role": t["role"], "content": t["content"][:2000]} for t in turns],
        "sources": [
            {
                "n": i + 1,
                "title": h.chunk.title,
                "text": h.chunk.content,
                "verified_on": (h.chunk.citation or {}).get("verified_on"),
            }
            for i, h in enumerate(hits)
        ],
        "question": question,
    }
    res = (llm or get_llm()).run(spec, payload)
    out = res.output
    text = out.get("answer", "").strip()
    valid = {n for n in out.get("cited", []) if 1 <= n <= len(hits)}
    valid |= {int(n) for n in CITE.findall(text) if 1 <= int(n) <= len(hits)}
    text = CITE.sub(lambda m: m.group(0) if 1 <= int(m.group(1)) <= len(hits) else "", text)
    refusal = out.get("refusal")
    if not valid and refusal is None:
        # An answer that cites nothing is not grounded in MediGuide's data: don't show it.
        text, refusal = FALLBACK["not_in_sources"][lang], "not_in_sources"
    if mode == Mode.public and guardrails.unsafe_public_answer(text):
        text, refusal, valid = FALLBACK["personal_dosing"][lang], "personal_dosing", set()
    # Renumber so the answer's citations run 1..n in the order the client will list them.
    order = sorted(valid)
    renum = {old: new + 1 for new, old in enumerate(order)}
    text = CITE.sub(
        lambda m: f"[{renum[int(m.group(1))]}]" if int(m.group(1)) in renum else "", text
    )
    return Answer(
        text=re.sub(r"\s{2,}", " ", text).strip(),
        citations=[_citation(renum[n], hits[n - 1]) for n in order],
        refusal=refusal,
        suggest_professional=bool(out.get("suggest_professional")) or refusal is not None,
        model=res.model,
        prompt_version=spec.version,
        chunk_ids=[str(hits[n - 1].chunk.id) for n in order],
    )
