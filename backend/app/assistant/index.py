"""Build the assistant's knowledge index from published MediGuide content.

    python -m app.assistant.index

Only published medicines and digest items are indexed. Each chunk keeps a citation (the
MediGuide page and the original sources) and an audience: "professional" chunks (dosing
notes, interaction management, professional summaries) are never retrieved in Public mode.
Re-running only re-embeds chunks whose text changed.
"""

import hashlib
import logging
import sys
import uuid
from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.assistant.embeddings import Embedder, get_embedder
from app.core.config import get_settings
from app.models import (
    Brand,
    ClinicalStatement,
    Disease,
    DiseaseTreatment,
    EmbeddingChunk,
    Icd11Entity,
    Indication,
    Interaction,
    Medicine,
    MedicineAtc,
    NewsItem,
    PatientGuide,
    Product,
    Reference,
    ReferenceTopic,
    TreatmentMethod,
)
from app.models.enums import NewsStatus, RecordStatus, StatementKind

log = logging.getLogger("mediguide.assistant")
LANGS = ("en", "km")


@dataclass
class ChunkSpec:
    entity_type: str
    entity_id: uuid.UUID
    lang: str
    key: str
    title: str
    content: str
    citation: dict
    audience: str = "all"
    sources: list = field(default_factory=list)

    @property
    def hash(self) -> str:
        return hashlib.sha256(f"{self.audience}\n{self.title}\n{self.content}".encode()).hexdigest()


def _t(value: dict | None, lang: str) -> str | None:
    """Text in `lang`. English may fall back to any language; Khmer chunks need Khmer."""
    if not value:
        return None
    if lang == "en":
        return value.get("en") or next(iter(value.values()), None)
    return value.get(lang)


def _ref(db: Session, ref_id, cache: dict) -> dict | None:
    if ref_id is None:
        return None
    if ref_id not in cache:
        r = db.get(Reference, ref_id)
        cache[ref_id] = {"title": r.title, "url": r.url, "publisher": r.publisher} if r else None
    return cache[ref_id]


def _cite(link: str, refs: list, verified: list[date | None]) -> dict:
    uniq = list({r["url"]: r for r in refs if r}.values())
    days = [d for d in verified if d]
    return {
        "app_link": link,
        "sources": uniq,
        "verified_on": max(days).isoformat() if days else None,
    }


def medicine_chunks(db: Session, m: Medicine, refs: dict) -> list[ChunkSpec]:
    out = []
    atc = sorted(db.scalars(select(MedicineAtc.atc_code).where(MedicineAtc.medicine_id == m.id)))
    brands = sorted(db.scalars(select(Brand.brand_name).where(Brand.medicine_id == m.id)))
    products = db.scalars(select(Product).where(Product.medicine_id == m.id)).all()
    inds = db.scalars(select(Indication).where(Indication.medicine_id == m.id)).all()
    stmts = db.scalars(select(ClinicalStatement).where(ClinicalStatement.medicine_id == m.id)).all()
    inters = db.scalars(
        select(Interaction).where(
            (Interaction.medicine_a_id == m.id) | (Interaction.medicine_b_id == m.id)
        )
    ).all()
    link = f"/medicines/{m.id}"
    name = m.generic_name
    for lang in LANGS:
        moa = _t(m.mechanism_of_action, lang)
        if lang != "en" and not moa:
            continue  # no Khmer content for this medicine yet
        forms = ", ".join(f"{p.dosage_form.value} {p.strength} ({p.route.value})" for p in products)
        overview = (
            f"{name}. Class: {m.drug_class or '-'}. ATC: {', '.join(atc) or '-'}. "
            f"Legal status: {m.legal_status.value}. WHO essential medicine: "
            f"{'yes' if m.who_essential else 'no'}. Brands: {', '.join(brands) or '-'}. "
            f"Forms: {forms or '-'}. Mechanism: {moa or '-'}"
        )
        out.append(
            ChunkSpec(
                "medicine",
                m.id,
                lang,
                "overview",
                name,
                overview,
                _cite(link, [], [m.last_verified_on]),
            )
        )
        if inds:
            lines = []
            for i in inds:
                icd = db.get(Icd11Entity, i.icd11_code)
                label = _t(i.text, lang) or (_t(icd.title, lang) if icd else i.icd11_code)
                lines.append(f"- {label} (ICD-11 {i.icd11_code})")
            out.append(
                ChunkSpec(
                    "medicine",
                    m.id,
                    lang,
                    "indications",
                    f"{name}: uses",
                    f"{name} is used for:\n" + "\n".join(lines),
                    _cite(
                        link,
                        [_ref(db, i.reference_id, refs) for i in inds],
                        [i.verified_on for i in inds],
                    ),
                )
            )
        groups: dict[str, list[ClinicalStatement]] = {}
        for s in stmts:
            key = (
                "dosing"
                if s.kind == StatementKind.dosing_note
                else ("populations" if s.population else s.kind.value)
            )
            groups.setdefault(key, []).append(s)
        for key, items in groups.items():
            lines = []
            for s in items:
                text = _t(s.text, lang)
                if not text:
                    continue
                tag = ", ".join(
                    x
                    for x in (
                        s.kind.value.replace("_", " "),
                        s.population.value if s.population else None,
                        s.severity.value if s.severity else None,
                    )
                    if x
                )
                lines.append(f"- [{tag}] {text}")
            if not lines:
                continue
            out.append(
                ChunkSpec(
                    "medicine",
                    m.id,
                    lang,
                    key,
                    f"{name}: {key.replace('_', ' ')}",
                    f"{name} - {key.replace('_', ' ')}:\n" + "\n".join(lines),
                    _cite(
                        link,
                        [_ref(db, s.reference_id, refs) for s in items],
                        [s.verified_on for s in items],
                    ),
                    audience="professional" if key == "dosing" else "all",
                )
            )
        if inters:
            plain, pro = [], []
            for x in inters:
                other = db.get(
                    Medicine, x.medicine_b_id if x.medicine_a_id == m.id else x.medicine_a_id
                )
                effect = _t(x.effect, lang) or ""
                plain.append(f"- with {other.generic_name}: {x.severity.value}. {effect}")
                mgmt = _t(x.management, lang)
                if mgmt:
                    pro.append(f"- with {other.generic_name}: {mgmt}")
            cite = _cite(
                link,
                [_ref(db, x.reference_id, refs) for x in inters],
                [x.verified_on for x in inters],
            )
            out.append(
                ChunkSpec(
                    "medicine",
                    m.id,
                    lang,
                    "interactions",
                    f"{name}: interactions",
                    f"{name} interactions:\n" + "\n".join(plain),
                    cite,
                )
            )
            if pro:
                out.append(
                    ChunkSpec(
                        "medicine",
                        m.id,
                        lang,
                        "interaction_management",
                        f"{name}: managing interactions",
                        f"{name} interaction management:\n" + "\n".join(pro),
                        cite,
                        audience="professional",
                    )
                )
    return out


def disease_chunks(db: Session, d: Disease, refs: dict) -> list[ChunkSpec]:
    out = []
    link = f"/diseases/{d.id}"
    rows = db.execute(
        select(DiseaseTreatment, TreatmentMethod)
        .join(TreatmentMethod, TreatmentMethod.id == DiseaseTreatment.treatment_method_id)
        .where(DiseaseTreatment.disease_id == d.id)
    ).all()
    for lang in LANGS:
        name = _t(d.name, lang)
        if not name:
            continue
        body = "\n".join(
            x
            for x in (
                _t(d.overview, lang),
                _t(d.healing_stages, lang),
                _t(d.recovery_factors, lang),
            )
            if x
        )
        out.append(
            ChunkSpec(
                "disease",
                d.id,
                lang,
                "overview",
                name,
                f"{name} (ICD-11 {d.icd11_code}). {body}",
                _cite(link, [], []),
            )
        )
        if rows:
            lines = [
                f"- {dt.goal.value}: {_t(tm.name, lang) or ''}"
                + (f" - {_t(dt.notes, lang)}" if _t(dt.notes, lang) else "")
                for dt, tm in rows
            ]
            out.append(
                ChunkSpec(
                    "disease",
                    d.id,
                    lang,
                    "treatment",
                    f"{name}: treatment options",
                    f"Treatment options for {name}:\n" + "\n".join(lines),
                    _cite(
                        link,
                        [_ref(db, dt.reference_id, refs) for dt, _ in rows],
                        [dt.verified_on for dt, _ in rows],
                    ),
                )
            )
    return out


def simple_chunks(db: Session, refs: dict) -> list[ChunkSpec]:
    out = []
    for g in db.scalars(select(PatientGuide)):
        for lang in LANGS:
            title, body = _t(g.title, lang), _t(g.body, lang)
            if title and body:
                out.append(
                    ChunkSpec(
                        "patient_guide",
                        g.id,
                        lang,
                        "main",
                        title,
                        f"{title}\n{body}",
                        _cite(
                            f"/patient-guides/{g.id}",
                            [_ref(db, g.reference_id, refs)],
                            [g.verified_on],
                        ),
                    )
                )
    for t in db.scalars(select(ReferenceTopic)):
        for lang in LANGS:
            title, body = _t(t.title, lang), _t(t.body, lang)
            if title and body:
                out.append(
                    ChunkSpec(
                        "reference_topic",
                        t.id,
                        lang,
                        "main",
                        title,
                        f"{title}\n{body}",
                        _cite(f"/reference-topics/{t.slug}", [_ref(db, t.reference_id, refs)], []),
                    )
                )
    for tm in db.scalars(select(TreatmentMethod)):
        for lang in LANGS:
            name, desc = _t(tm.name, lang), _t(tm.description, lang)
            if name and desc:
                out.append(
                    ChunkSpec(
                        "treatment_method",
                        tm.id,
                        lang,
                        "main",
                        name,
                        f"{name} ({tm.category.value}). {desc}",
                        _cite(f"/treatment-methods/{tm.id}", [], []),
                    )
                )
    return out


def news_chunks(db: Session) -> list[ChunkSpec]:
    since = datetime.now(UTC) - timedelta(days=get_settings().news_index_days)
    out = []
    for n in db.scalars(
        select(NewsItem).where(
            NewsItem.status == NewsStatus.published, NewsItem.published_at >= since
        )
    ):
        sources = [{"title": "Source", "url": u} for u in (n.source_url, n.second_source_url) if u]
        cite = {
            "app_link": f"/digest/{n.id}",
            "sources": sources,
            "verified_on": n.published_at.date().isoformat(),
        }
        label = "sponsored, " if n.is_sponsored else ""
        when = n.event_date.isoformat() if n.event_date else "date not stated"
        for lang in LANGS:
            head = _t(n.headline, lang)
            if not head:
                continue
            for key, summary, audience in (
                ("plain", n.summary_plain, "all"),
                ("pro", n.summary_pro, "professional"),
            ):
                text = _t(summary, lang)
                if text:
                    out.append(
                        ChunkSpec(
                            "news_item",
                            n.id,
                            lang,
                            key,
                            head,
                            f"Medicine news ({label}{n.event_type.value.replace('_', ' ')}, "
                            f"{when}): {head}. {text}",
                            cite,
                            audience=audience,
                        )
                    )
    return out


def build_specs(db: Session) -> list[ChunkSpec]:
    refs: dict = {}
    specs: list[ChunkSpec] = []
    for m in db.scalars(select(Medicine).where(Medicine.status == RecordStatus.published)):
        specs += medicine_chunks(db, m, refs)
    for d in db.scalars(select(Disease)):
        specs += disease_chunks(db, d, refs)
    specs += simple_chunks(db, refs)
    specs += news_chunks(db)
    return specs


def reindex(db: Session, embedder: Embedder | None = None) -> Counter:
    embedder = embedder or get_embedder()
    specs = build_specs(db)
    existing = {
        (c.entity_type, c.entity_id, c.lang, c.chunk_key): c
        for c in db.scalars(select(EmbeddingChunk))
    }
    todo, stats = [], Counter()
    wanted = set()
    for s in specs:
        k = (s.entity_type, s.entity_id, s.lang, s.key)
        wanted.add(k)
        row = existing.get(k)
        if row and row.content_hash == s.hash and row.embedding_model == embedder.name:
            stats["unchanged"] += 1
            continue
        todo.append((s, row))
    vectors = embedder.embed([f"{s.title}\n{s.content}" for s, _ in todo], "document")
    for (s, row), vec in zip(todo, vectors, strict=True):
        if row is None:
            row = EmbeddingChunk(
                entity_type=s.entity_type, entity_id=s.entity_id, lang=s.lang, chunk_key=s.key
            )
            db.add(row)
            stats["added"] += 1
        else:
            stats["updated"] += 1
        row.title, row.content, row.citation = s.title, s.content, s.citation
        row.audience, row.content_hash = s.audience, s.hash
        row.embedding, row.embedding_model = vec, embedder.name
    for k, row in existing.items():
        if k not in wanted:  # unpublished, retracted or too old
            db.delete(row)
            stats["removed"] += 1
    db.commit()
    log.info("assistant index: %s", dict(stats))
    return stats


if __name__ == "__main__":
    from app.core.db import SessionLocal

    logging.basicConfig(level=logging.INFO)
    with SessionLocal() as session:
        print(dict(reindex(session)))
    sys.exit(0)
